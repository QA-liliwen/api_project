# -*- coding: utf-8 -*-
"""日志巡检编排引擎：DB 防重入锁 → 遍历 enabled_scopes → 分段落库 → 汇总状态。"""
from datetime import timedelta
import logging
import threading
import time

from django.db import close_old_connections
from django.utils import timezone

from api_app.models import DB_LogBugCandidate, DB_LogInspectionRun

from .analyzers import get_analyzer
from .analyzers.analyzer_base import build_sample_curl
from .log_defaults import get_business_analysis_params, get_business_enabled_scopes, resolve_subject
from .log_sanitize import sanitize_log_text
from .log_sls_client import SLSClient, build_scope_clause

logger = logging.getLogger(__name__)

# 运行中记录超过该时长未更新则视为卡死，允许自动释放防重入锁
STALE_RUNNING_MINUTES = 30


class InspectionAlreadyRunningError(RuntimeError):
    """同一业务已有正在执行的巡检批次。"""

    def __init__(self, run_id, message=None):
        self.run_id = run_id
        super().__init__(message or f"该业务已有正在运行中的巡检任务（run_id={run_id}），请稍后再试")


def _cleanup_stale_running(business):
    """将超时卡死的 running 记录标记为 failed，防止永久锁死。"""
    cutoff = timezone.now() - timedelta(minutes=STALE_RUNNING_MINUTES)
    stale_qs = DB_LogInspectionRun.objects.filter(
        business=business,
        status="running",
        started_at__lt=cutoff,
    )
    if stale_qs.exists():
        stale_qs.update(
            status="failed",
            error_message=f"巡检任务超过 {STALE_RUNNING_MINUTES} 分钟未完成，已自动超时释放",
            finished_at=timezone.now(),
        )


def _check_reentrant_lock(business, exclude_run_id=None):
    """防重入检查：同一业务若仍有未超时的 running 记录则抛异常。"""
    _cleanup_stale_running(business)
    qs = DB_LogInspectionRun.objects.filter(business=business, status="running")
    if exclude_run_id is not None:
        qs = qs.exclude(id=exclude_run_id)
    running = qs.order_by("-id").first()
    if running:
        raise InspectionAlreadyRunningError(running.id)


def _init_section_statuses(scopes):
    return {
        scope: {"status": "pending", "count": 0, "elapsed_s": 0.0, "error": None}
        for scope in scopes
    }


def _create_run_record(
    business,
    trigger_type="manual",
    triggered_by="",
    window_days=None,
    window_hours=None,
    scopes=None,
    subject="all",
):
    params = get_business_analysis_params(business)
    window_end = timezone.now().replace(microsecond=0)
    if window_hours is not None:
        hours = float(window_hours)
        if hours <= 0:
            raise ValueError("window_hours 必须大于 0")
        window_start = window_end - timedelta(hours=hours)
    else:
        days = int(window_days if window_days is not None else params.get("window_days") or 7)
        if days <= 0:
            raise ValueError("window_days 必须大于 0")
        window_start = window_end - timedelta(days=days)

    run_scopes = list(scopes) if scopes else get_business_enabled_scopes(business)
    subj_info = resolve_subject(subject)
    return DB_LogInspectionRun.objects.create(
        business=business,
        trigger_type=trigger_type,
        triggered_by=str(triggered_by or "")[:50],
        status="running",
        window_start=window_start,
        window_end=window_end,
        section_statuses=_init_section_statuses(run_scopes),
        timing={},
        overview_data={"subject": subj_info},
        error_message="",
    )


def _summarize_run_status(section_statuses):
    if not section_statuses:
        return "success"
    statuses = [v.get("status") for v in section_statuses.values()]
    active = [s for s in statuses if s != "skipped"]
    if not active:
        return "success"
    if all(s == "ok" for s in active):
        return "success"
    if all(s == "error" for s in active):
        return "failed"
    return "partial"


def _enrich_candidates_with_curl(client, candidates, window_start, window_end):
    """按候选的 traceId 批量拉取原始 SLS 日志，自动为每条候选补全脱敏 sample_curl（失败不影响主流程）。"""
    if not candidates or not hasattr(client, "fetch_raw_logs_by_traces"):
        return
    trace_ids = []
    for c in candidates:
        ev = c.get("log_evidence")
        if isinstance(ev, dict) and ev.get("trace_id") and not ev.get("sample_curl"):
            trace_ids.append(ev["trace_id"])
    if not trace_ids:
        return
    try:
        raw_map = client.fetch_raw_logs_by_traces(window_start, window_end, trace_ids)
    except Exception as exc:
        logger.warning("批量补全 cURL 失败，跳过：%s", exc)
        return
    if not isinstance(raw_map, dict) or not raw_map:
        return
    for c in candidates:
        ev = c.get("log_evidence")
        if not isinstance(ev, dict) or ev.get("sample_curl"):
            continue
        tid = str(ev.get("trace_id") or "").strip()
        raw_log = raw_map.get(tid)
        if not raw_log:
            continue
        curl_text = build_sample_curl(raw_log, fallback_url=ev.get("api_url") or "")
        if curl_text:
            ev["sample_curl"] = curl_text


def _send_wecom_notification(run, platform_base_url=""):
    from .log_wecom_service import notify_run_finished

    ok, msg = notify_run_finished(run, base_url=platform_base_url)
    ov = dict(run.overview_data or {})
    ov["wecom_notify"] = {"ok": ok, "message": msg}
    close_old_connections()
    run.overview_data = ov
    run.save(update_fields=["overview_data"])


def _send_dingtalk_notification(run, platform_base_url=""):
    from .log_dingtalk_service import notify_run_finished

    ok, msg = notify_run_finished(run, base_url=platform_base_url)
    ov = dict(run.overview_data or {})
    ov["dingtalk_notify"] = {"ok": ok, "message": msg}
    close_old_connections()
    run.overview_data = ov
    run.save(update_fields=["overview_data"])


def _send_notifications(run, notify_wecom=False, notify_dingtalk=None, platform_base_url=""):
    should_dingtalk = notify_wecom if notify_dingtalk is None else bool(notify_dingtalk)
    if notify_wecom:
        _send_wecom_notification(run, platform_base_url=platform_base_url)
    if should_dingtalk:
        _send_dingtalk_notification(run, platform_base_url=platform_base_url)


def execute_run(
    run,
    sls_client=None,
    notify_wecom=False,
    notify_dingtalk=None,
    scopes=None,
    platform_base_url="",
):
    """执行已创建的 DB_LogInspectionRun，按选定 scopes 逐段执行并分段落库。"""
    close_old_connections()
    began = time.monotonic()
    business = run.business
    params = get_business_analysis_params(business)
    if scopes:
        run_scopes = list(scopes)
    elif run.section_statuses:
        run_scopes = list(run.section_statuses.keys())
    else:
        run_scopes = get_business_enabled_scopes(business)
    section_statuses = dict(run.section_statuses or _init_section_statuses(run_scopes))
    timing = dict(run.timing or {})
    overview_data = dict(run.overview_data or {})

    try:
        subj_info = (overview_data.get("subject") if isinstance(overview_data.get("subject"), dict) else None)
        override_envs = subj_info.get("envs") if subj_info and subj_info.get("envs") else None
        scope_clause = build_scope_clause(business, subject_envs=override_envs)
        client = sls_client if sls_client is not None else SLSClient.from_business(business)
    except Exception as exc:
        err_msg = sanitize_log_text(str(exc) or type(exc).__name__, 900)
        close_old_connections()
        run.status = "failed"
        run.error_message = err_msg
        run.timing = {**timing, "total_elapsed_s": round(time.monotonic() - began, 2)}
        run.finished_at = timezone.now()
        run.save(update_fields=["status", "error_message", "timing", "finished_at"])
        _send_notifications(
            run,
            notify_wecom=notify_wecom,
            notify_dingtalk=notify_dingtalk,
            platform_base_url=platform_base_url,
        )
        return run

    overview_data["scope_clause"] = scope_clause
    overview_data["sls_project"] = client.project
    overview_data["sls_logstore"] = client.logstore

    run_errors = []
    for scope in run_scopes:
        analyzer = get_analyzer(scope)
        if analyzer is None:
            section_statuses[scope] = {
                "status": "skipped",
                "count": 0,
                "elapsed_s": 0.0,
                "error": f"未注册的巡检类型：{scope}",
            }
            close_old_connections()
            run.section_statuses = section_statuses
            run.save(update_fields=["section_statuses"])
            continue

        # 标记当前段为 running 供前端轮询展示
        section_statuses[scope] = {
            "status": "running",
            "count": 0,
            "elapsed_s": 0.0,
            "error": None,
        }
        close_old_connections()
        run.section_statuses = section_statuses
        run.save(update_fields=["section_statuses"])

        try:
            res = analyzer.analyze(
                client,
                business,
                run.window_start,
                run.window_end,
                scope_clause,
                params,
            )
        except Exception as exc:
            err_text = sanitize_log_text(str(exc) or type(exc).__name__, 900)
            res = {
                "scope_type": scope,
                "status": "error",
                "completed": False,
                "elapsed_s": 0.0,
                "error": err_text,
                "overview": {},
                "candidates": [],
                "meta": {},
            }

        candidates = res.get("candidates") or []
        if candidates:
            _enrich_candidates_with_curl(client, candidates, run.window_start, run.window_end)
        close_old_connections()
        if candidates:
            objs = [
                DB_LogBugCandidate(
                    run=run,
                    business=business,
                    scope_type=c.get("scope_type") or scope,
                    fingerprint=str(c.get("fingerprint") or "")[:128],
                    candidate_code=str(c.get("candidate_code") or "")[:50],
                    priority=str(c.get("priority") or "P2")[:10],
                    title=str(c.get("title") or "")[:300],
                    module_name=str(c.get("module_name") or "")[:100],
                    environment=str(c.get("environment") or "")[:200],
                    account=str(c.get("account") or "")[:200],
                    problem=str(c.get("problem") or ""),
                    expected=str(c.get("expected") or ""),
                    actual=str(c.get("actual") or ""),
                    code_location=str(c.get("code_location") or "")[:300],
                    log_samples=str(c.get("log_samples") or ""),
                    code_paths=str(c.get("code_paths") or ""),
                    log_evidence=c.get("log_evidence") or {},
                    review_status="pending",
                )
                for c in candidates
            ]
            DB_LogBugCandidate.objects.bulk_create(objs)

        sec_status = res.get("status") or "ok"
        sec_elapsed = round(float(res.get("elapsed_s") or 0.0), 2)
        sec_error = res.get("error")
        if sec_error:
            run_errors.append(f"[{scope}] {sec_error}")

        section_statuses[scope] = {
            "status": sec_status,
            "count": len(candidates),
            "elapsed_s": sec_elapsed,
            "error": sec_error,
        }
        timing[scope] = sec_elapsed
        if res.get("overview"):
            overview_data[scope] = res["overview"]

        close_old_connections()
        run.section_statuses = section_statuses
        run.timing = timing
        run.overview_data = overview_data
        run.save(update_fields=["section_statuses", "timing", "overview_data"])

    total_elapsed = round(time.monotonic() - began, 2)
    timing["total_elapsed_s"] = total_elapsed
    final_status = _summarize_run_status(section_statuses)

    close_old_connections()
    run.status = final_status
    run.section_statuses = section_statuses
    run.timing = timing
    run.overview_data = overview_data
    run.error_message = "；".join(run_errors)[:2000]
    run.finished_at = timezone.now()
    run.save(
        update_fields=[
            "status",
            "section_statuses",
            "timing",
            "overview_data",
            "error_message",
            "finished_at",
        ]
    )
    _send_notifications(
        run,
        notify_wecom=notify_wecom,
        notify_dingtalk=notify_dingtalk,
        platform_base_url=platform_base_url,
    )
    return run


def run_business_inspection(
    business,
    trigger_type="manual",
    triggered_by="",
    window_days=None,
    window_hours=None,
    scopes=None,
    subject="all",
    sls_client=None,
    notify_wecom=False,
    notify_dingtalk=None,
    platform_base_url="",
):
    """同步执行单业务完整巡检（供定时命令或脚本调用）。"""
    _check_reentrant_lock(business)
    run = _create_run_record(
        business,
        trigger_type=trigger_type,
        triggered_by=triggered_by,
        window_days=window_days,
        window_hours=window_hours,
        scopes=scopes,
        subject=subject,
    )
    return execute_run(
        run,
        sls_client=sls_client,
        notify_wecom=notify_wecom,
        notify_dingtalk=notify_dingtalk,
        scopes=scopes,
        platform_base_url=platform_base_url,
    )


def trigger_async(
    business,
    triggered_by="",
    window_days=None,
    window_hours=None,
    scopes=None,
    subject="all",
    sls_client=None,
    notify_wecom=True,
    notify_dingtalk=None,
    platform_base_url="",
):
    """异步触发单业务巡检（供 Web 手动按钮调用）：先落库 running，再启后台线程执行。"""
    _check_reentrant_lock(business)
    run = _create_run_record(
        business,
        trigger_type="manual",
        triggered_by=triggered_by,
        window_days=window_days,
        window_hours=window_hours,
        scopes=scopes,
        subject=subject,
    )

    def _worker():
        close_old_connections()
        try:
            execute_run(
                run,
                sls_client=sls_client,
                notify_wecom=notify_wecom,
                notify_dingtalk=notify_dingtalk,
                scopes=scopes,
                platform_base_url=platform_base_url,
            )
        except Exception as exc:
            logger.exception("后台日志巡检线程异常 run_id=%s", run.id)
            close_old_connections()
            DB_LogInspectionRun.objects.filter(id=run.id, status="running").update(
                status="failed",
                error_message=sanitize_log_text(str(exc) or type(exc).__name__, 900),
                finished_at=timezone.now(),
            )
        finally:
            close_old_connections()

    thread = threading.Thread(
        target=_worker,
        name=f"log-inspection-{business.code}-{run.id}",
        daemon=True,
    )
    thread.start()
    return run
