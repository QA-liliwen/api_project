# -*- coding: utf-8 -*-
"""日志巡检模块 HTTP 接口视图（统一返回 {code, message, data}）。"""
import json
import re

from django.db.models import Count, Q
from django.http import JsonResponse
from django.utils import timezone

from api_app.log_inspector.analyzers import list_scope_registry
from api_app.log_inspector.analyzers.analyzer_base import build_sample_curl
from api_app.log_inspector.log_defaults import (
    DEFAULT_ANALYSIS_PARAMS,
    DEFAULT_ENABLED_SCOPES,
    DEFAULT_SLS_ENDPOINT,
    DEFAULT_SUBJECTS,
    DEFAULT_TAPD_OWNERS,
    DEFAULT_TAPD_TESTERS,
    DEFAULT_TOPIC_EXCLUDE_PREFIXES,
    get_business_analysis_params,
    get_business_enabled_scopes,
    get_business_topic_exclude_prefixes,
    resolve_subject,
)
from api_app.log_inspector.log_runner import InspectionAlreadyRunningError, trigger_async
from api_app.log_inspector.log_sls_client import SLSClient
from api_app.log_inspector.log_tapd_service import submit_candidates_to_tapd
from api_app.models import DB_LogBugCandidate, DB_LogBusiness, DB_LogInspectionRun, DB_LogTapdSubmitLog


def _ok(data=None, message="ok"):
    return JsonResponse({"code": 0, "message": message, "data": data})


def _err(message, code=-1, data=None):
    return JsonResponse({"code": code, "message": str(message), "data": data})


def _parse_json_body(request):
    if not request.body:
        return {}
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ValueError("请求体不是合法的 JSON")
    if not isinstance(data, dict):
        raise ValueError("请求体必须是 JSON 对象")
    return data


def _fmt_dt(dt):
    if not dt:
        return ""
    if timezone.is_aware(dt):
        dt = timezone.localtime(dt)
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _serialize_run_brief(run):
    if not run:
        return None
    ov = run.overview_data or {}
    subj = ov.get("subject") if isinstance(ov.get("subject"), dict) else {"key": "all", "label": "全学科", "envs": []}
    return {
        "id": run.id,
        "business_id": run.business_id,
        "trigger_type": run.trigger_type,
        "triggered_by": run.triggered_by,
        "status": run.status,
        "subject": subj,
        "window_start": _fmt_dt(run.window_start),
        "window_end": _fmt_dt(run.window_end),
        "started_at": _fmt_dt(run.started_at),
        "finished_at": _fmt_dt(run.finished_at),
        "section_statuses": run.section_statuses or {},
        "timing": run.timing or {},
        "error_message": run.error_message or "",
    }


def _serialize_business(biz, latest_run=None):
    return {
        "id": biz.id,
        "name": biz.name,
        "code": biz.code,
        "sls_endpoint": biz.sls_endpoint or DEFAULT_SLS_ENDPOINT,
        "sls_project": biz.sls_project,
        "sls_logstore": biz.sls_logstore,
        "topic_exclude_prefixes": get_business_topic_exclude_prefixes(biz),
        "topic_include_prefixes": biz.topic_include_prefixes or [],
        "extra_topic_filter": biz.extra_topic_filter or "",
        "subject_envs": biz.subject_envs or [],
        "default_dev_owner": biz.default_dev_owner or "",
        "default_qa_owner": biz.default_qa_owner or "",
        "enabled_scopes": get_business_enabled_scopes(biz),
        "analysis_params": get_business_analysis_params(biz),
        "tapd_workspace_id": biz.tapd_workspace_id or "",
        "tapd_iteration_id": biz.tapd_iteration_id or "",
        "tapd_iteration_name": biz.tapd_iteration_name or "",
        "wecom_group": biz.wecom_group or "",
        "dingtalk_webhook": biz.dingtalk_webhook or "",
        "dingtalk_secret": biz.dingtalk_secret or "",
        "is_active": biz.is_active,
        "sort": biz.sort,
        "latest_run": _serialize_run_brief(latest_run),
    }


# 1. GET /api/log_inspector/businesses/
def log_businesses(request):
    businesses = list(DB_LogBusiness.objects.filter(is_del=False).order_by("sort", "id"))
    latest_by_biz = {}
    for biz in businesses:
        latest_by_biz[biz.id] = (
            DB_LogInspectionRun.objects.filter(business_id=biz.id).order_by("-id").first()
        )
    return _ok({
        "businesses": [_serialize_business(b, latest_by_biz.get(b.id)) for b in businesses],
        "scope_registry": list_scope_registry(),
        "subjects": list(DEFAULT_SUBJECTS),
        "tapd_options": {
            "testers": [t["name"] for t in DEFAULT_TAPD_TESTERS],
            "owners": list(DEFAULT_TAPD_OWNERS),
        },
        "defaults": {
            "sls_endpoint": DEFAULT_SLS_ENDPOINT,
            "topic_exclude_prefixes": list(DEFAULT_TOPIC_EXCLUDE_PREFIXES),
            "enabled_scopes": list(DEFAULT_ENABLED_SCOPES),
            "analysis_params": dict(DEFAULT_ANALYSIS_PARAMS),
        },
    })


# 2. POST /api/log_inspector/businesses/save/
def log_business_save(request):
    if request.method != "POST":
        return _err("仅支持 POST 请求")
    try:
        body = _parse_json_body(request)
    except ValueError as exc:
        return _err(exc)

    biz_id = body.get("id")
    name = str(body.get("name") or "").strip()
    code = str(body.get("code") or "").strip()
    if not name:
        return _err("业务名称不能为空")
    if not code or not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{0,49}", code):
        return _err("业务标识 code 需以字母开头，仅支持字母、数字、下划线或连字符")

    def _str_list(val, default=None):
        if val is None:
            return list(default or [])
        if isinstance(val, str):
            return [x.strip() for x in re.split(r"[,，\s]+", val) if x.strip()]
        if isinstance(val, list):
            return [str(x).strip() for x in val if str(x).strip()]
        return list(default or [])

    if biz_id:
        biz = DB_LogBusiness.objects.filter(id=biz_id, is_del=False).first()
        if not biz:
            return _err("未找到对应业务配置")
    else:
        biz = DB_LogBusiness()

    # 唯一性校验
    if DB_LogBusiness.objects.filter(name=name).exclude(id=biz.id).exists():
        return _err(f"业务名称「{name}」已存在")
    if DB_LogBusiness.objects.filter(code=code).exclude(id=biz.id).exists():
        return _err(f"业务标识「{code}」已存在")

    biz.name = name
    biz.code = code
    biz.sls_endpoint = str(body.get("sls_endpoint") or DEFAULT_SLS_ENDPOINT).strip()
    biz.sls_project = str(body.get("sls_project") or "").strip()
    biz.sls_logstore = str(body.get("sls_logstore") or "").strip()
    biz.topic_exclude_prefixes = _str_list(body.get("topic_exclude_prefixes"), DEFAULT_TOPIC_EXCLUDE_PREFIXES)
    biz.topic_include_prefixes = _str_list(body.get("topic_include_prefixes"), [])
    biz.extra_topic_filter = str(body.get("extra_topic_filter") or "").strip()
    biz.subject_envs = _str_list(body.get("subject_envs"), [])
    biz.default_dev_owner = str(body.get("default_dev_owner") or "").strip()
    biz.default_qa_owner = str(body.get("default_qa_owner") or "").strip()
    biz.enabled_scopes = _str_list(body.get("enabled_scopes"), DEFAULT_ENABLED_SCOPES)
    params = dict(DEFAULT_ANALYSIS_PARAMS)
    if isinstance(body.get("analysis_params"), dict):
        params.update(body["analysis_params"])
    biz.analysis_params = params
    biz.tapd_workspace_id = str(body.get("tapd_workspace_id") or "").strip()
    biz.tapd_iteration_id = str(body.get("tapd_iteration_id") or "").strip()
    biz.tapd_iteration_name = str(body.get("tapd_iteration_name") or "").strip()
    biz.wecom_group = str(body.get("wecom_group") or "").strip()
    biz.dingtalk_webhook = str(body.get("dingtalk_webhook") or "").strip()
    biz.dingtalk_secret = str(body.get("dingtalk_secret") or "").strip()
    biz.is_active = bool(body.get("is_active", True))
    biz.is_del = False
    try:
        biz.sort = int(body.get("sort", biz.sort or 0))
    except (TypeError, ValueError):
        biz.sort = 0
    biz.save()

    latest_run = DB_LogInspectionRun.objects.filter(business_id=biz.id).order_by("-id").first()
    return _ok(_serialize_business(biz, latest_run), message="保存成功")


# 3. POST /api/log_inspector/businesses/delete/
def log_business_delete(request):
    if request.method != "POST":
        return _err("仅支持 POST 请求")
    try:
        body = _parse_json_body(request)
    except ValueError as exc:
        return _err(exc)

    biz_id = body.get("id")
    if not biz_id:
        return _err("缺少参数 id")
    updated = DB_LogBusiness.objects.filter(id=biz_id, is_del=False).update(is_del=True, is_active=False)
    if not updated:
        return _err("未找到对应业务或已删除")
    return _ok({"id": biz_id}, message="删除成功")


# 4. GET /api/log_inspector/runs/
def log_runs(request):
    business_id = request.GET.get("business_id")
    if not business_id:
        return _err("缺少参数 business_id")
    try:
        limit = max(1, min(100, int(request.GET.get("limit") or 20)))
    except ValueError:
        limit = 20

    runs = list(
        DB_LogInspectionRun.objects.filter(business_id=business_id)
        .annotate(candidate_count=Count("candidates"))
        .order_by("-id")[:limit]
    )
    items = []
    for r in runs:
        d = _serialize_run_brief(r)
        d["candidate_count"] = r.candidate_count
        items.append(d)
    return _ok({"runs": items})


# 5. POST /api/log_inspector/runs/trigger/
def log_run_trigger(request):
    if request.method != "POST":
        return _err("仅支持 POST 请求")
    try:
        body = _parse_json_body(request)
    except ValueError as exc:
        return _err(exc)

    business_id = body.get("business_id")
    if not business_id:
        return _err("缺少参数 business_id")
    biz = DB_LogBusiness.objects.filter(id=business_id, is_del=False).first()
    if not biz:
        return _err("未找到对应业务配置")

    window_days = body.get("window_days")
    if window_days is not None and window_days != "":
        try:
            window_days = int(window_days)
        except (TypeError, ValueError):
            return _err("window_days 必须是整数")
    else:
        window_days = None

    window_hours = body.get("window_hours")
    if window_hours is not None and window_hours != "":
        try:
            window_hours = float(window_hours)
            if window_hours <= 0:
                return _err("window_hours 必须大于 0")
        except (TypeError, ValueError):
            return _err("window_hours 必须是数字")
    else:
        window_hours = None

    scopes = body.get("scopes")
    if scopes is not None:
        if not isinstance(scopes, list):
            return _err("scopes 必须是数组")
        scopes = [str(s).strip() for s in scopes if str(s).strip()]
        if not scopes:
            return _err("请至少勾选 1 个巡检类型")

    subject = str(body.get("subject") or "all").strip()

    triggered_by = str(body.get("triggered_by") or "").strip()
    if not triggered_by and getattr(request, "user", None) and request.user.is_authenticated:
        triggered_by = request.user.username
    triggered_by = triggered_by or "web"

    platform_base_url = request.build_absolute_uri("/").rstrip("/")
    try:
        run = trigger_async(
            biz,
            triggered_by=triggered_by,
            window_days=window_days,
            window_hours=window_hours,
            scopes=scopes,
            subject=subject,
            notify_wecom=True,
            notify_dingtalk=True,
            platform_base_url=platform_base_url,
        )
    except InspectionAlreadyRunningError as exc:
        return _err(str(exc), data={"run_id": exc.run_id})
    except Exception as exc:
        return _err(f"触发巡检失败：{exc}")

    return _ok({"run_id": run.id, "status": run.status, "run": _serialize_run_brief(run)}, message="已开始后台巡检")


# 6. GET /api/log_inspector/runs/detail/
def log_run_detail(request):
    run_id = request.GET.get("run_id")
    if not run_id:
        return _err("缺少参数 run_id")
    run = DB_LogInspectionRun.objects.select_related("business").filter(id=run_id).first()
    if not run:
        return _err("未找到对应巡检批次")

    # 按 scope_type 聚合各审核状态数量，供左侧二级菜单角标使用
    agg_rows = (
        DB_LogBugCandidate.objects.filter(run_id=run.id)
        .values("scope_type")
        .annotate(
            total=Count("id"),
            pending=Count("id", filter=Q(review_status="pending")),
            submitted=Count("id", filter=Q(review_status="submitted")),
            ignored=Count("id", filter=Q(review_status="ignored")),
        )
    )
    scope_counts = {
        r["scope_type"]: {
            "total": r["total"],
            "pending": r["pending"],
            "submitted": r["submitted"],
            "ignored": r["ignored"],
        }
        for r in agg_rows
    }

    data = _serialize_run_brief(run)
    data["overview_data"] = run.overview_data or {}
    data["scope_counts"] = scope_counts
    return _ok(data)


# 7. GET /api/log_inspector/candidates/
def log_candidates(request):
    run_id = request.GET.get("run_id")
    if not run_id:
        return _err("缺少参数 run_id")
    run = DB_LogInspectionRun.objects.select_related("business").filter(id=run_id).first()
    if not run:
        return _err("未找到对应巡检批次")

    scope_type = (request.GET.get("scope_type") or "").strip()
    review_status = (request.GET.get("review_status") or "").strip()
    subject_key = (request.GET.get("subject") or "").strip().lower()

    qs = DB_LogBugCandidate.objects.filter(run_id=run.id).order_by("id")
    if scope_type and scope_type != "all":
        qs = qs.filter(scope_type=scope_type)
    if review_status and review_status != "all":
        qs = qs.filter(review_status=review_status)

    candidates = list(qs)
    # 若该批次是全学科巡检，但前端切到了具体学科，则按 env 即时过滤展示
    run_subj = ((run.overview_data or {}).get("subject") or {}).get("key", "all")
    if subject_key and subject_key != "all" and run_subj == "all":
        subj_envs = set(resolve_subject(subject_key).get("envs") or [])
        if subj_envs:
            def _match_subject(c):
                ev = c.log_evidence or {}
                url = str(ev.get("api_url") or "")
                topic = str(ev.get("topic") or "")
                env_text = str(c.environment or "")
                for e in subj_envs:
                    if f"/qbank/{e}/" in url or topic.startswith(f"{e}_") or f"生产 {e}" in env_text:
                        return True
                return False
            candidates = [c for c in candidates if _match_subject(c)]
    fps = [c.fingerprint for c in candidates if c.fingerprint]
    history_map = {}
    if fps:
        prev_rows = (
            DB_LogBugCandidate.objects.filter(
                business_id=run.business_id,
                fingerprint__in=fps,
                review_status__in=["submitted", "ignored"],
            )
            .exclude(run_id=run.id)
            .order_by("-id")
            .values("id", "fingerprint", "review_status", "tapd_bug_id", "ignore_reason", "updated_at")
        )
        for pr in prev_rows:
            fp = pr["fingerprint"]
            if fp not in history_map:
                history_map[fp] = {
                    "candidate_id": pr["id"],
                    "review_status": pr["review_status"],
                    "tapd_bug_id": pr["tapd_bug_id"] or "",
                    "ignore_reason": pr["ignore_reason"] or "",
                    "updated_at": _fmt_dt(pr["updated_at"]),
                }

    items = []
    for c in candidates:
        items.append({
            "id": c.id,
            "run_id": c.run_id,
            "business_id": c.business_id,
            "scope_type": c.scope_type,
            "fingerprint": c.fingerprint,
            "candidate_code": c.candidate_code,
            "priority": c.priority,
            "title": c.title,
            "module_name": c.module_name,
            "environment": c.environment,
            "account": c.account,
            "problem": c.problem,
            "expected": c.expected,
            "actual": c.actual,
            "code_location": c.code_location,
            "log_samples": c.log_samples,
            "code_paths": c.code_paths,
            "log_evidence": c.log_evidence or {},
            "review_status": c.review_status,
            "ignore_reason": c.ignore_reason,
            "tapd_bug_id": c.tapd_bug_id,
            "updated_at": _fmt_dt(c.updated_at),
            "history_tag": history_map.get(c.fingerprint),
        })

    return _ok({"candidates": items, "total": len(items)})


# 8. POST /api/log_inspector/candidates/ignore/
def log_candidate_ignore(request):
    if request.method != "POST":
        return _err("仅支持 POST 请求")
    try:
        body = _parse_json_body(request)
    except ValueError as exc:
        return _err(exc)

    cand_id = body.get("id")
    if not cand_id:
        return _err("缺少参数 id")
    cand = DB_LogBugCandidate.objects.filter(id=cand_id).first()
    if not cand:
        return _err("未找到对应候选记录")

    new_status = str(body.get("review_status") or "ignored").strip()
    if new_status not in ("ignored", "pending"):
        return _err("review_status 仅支持 ignored 或 pending")

    cand.review_status = new_status
    cand.ignore_reason = str(body.get("ignore_reason") or "").strip()[:300] if new_status == "ignored" else ""
    cand.save(update_fields=["review_status", "ignore_reason", "updated_at"])

    return _ok({
        "id": cand.id,
        "review_status": cand.review_status,
        "ignore_reason": cand.ignore_reason,
    }, message="操作成功")


# 9. POST /api/log_inspector/candidates/submit_tapd/
def log_candidate_submit_tapd(request):
    if request.method != "POST":
        return _err("仅支持 POST 请求")
    try:
        body = _parse_json_body(request)
    except ValueError as exc:
        return _err(exc)

    bugs = body.get("bugs") or []
    workspace_id = str(body.get("workspace_id") or "").strip()
    submitted_by = str(body.get("submitted_by") or "").strip()
    if not submitted_by and getattr(request, "user", None) and request.user.is_authenticated:
        submitted_by = request.user.username

    try:
        results = submit_candidates_to_tapd(
            bugs=bugs,
            workspace_id=workspace_id,
            submitted_by=submitted_by,
        )
    except Exception as exc:
        return _err(f"提单失败：{exc}")

    ok_cnt = sum(1 for r in results if r.get("ok"))
    bad_cnt = len(results) - ok_cnt
    return _ok(
        {"results": results, "success_count": ok_cnt, "failed_count": bad_cnt},
        message=f"提单完成：成功 {ok_cnt} 条，失败 {bad_cnt} 条",
    )


# 10. POST /api/log_inspector/candidates/clear_submit/
def log_candidate_clear_submit(request):
    """删除平台内提单记录（重置该候选状态为 pending、清空 tapd_bug_id 并清理审计日志，不影响 TAPD）。"""
    if request.method != "POST":
        return _err("仅支持 POST 请求")
    try:
        body = _parse_json_body(request)
    except ValueError as exc:
        return _err(exc)

    cand_id = body.get("id")
    if not cand_id:
        return _err("缺少参数 id")
    cand = DB_LogBugCandidate.objects.filter(id=cand_id).first()
    if not cand:
        return _err("未找到对应候选记录")

    DB_LogTapdSubmitLog.objects.filter(candidate_id=cand.id).delete()
    cand.review_status = "pending"
    cand.tapd_bug_id = ""
    cand.save(update_fields=["review_status", "tapd_bug_id", "updated_at"])

    return _ok(
        {"id": cand.id, "review_status": cand.review_status, "tapd_bug_id": ""},
        message="已删除提单记录",
    )


# 11. POST /api/log_inspector/candidates/generate_curl/
def log_candidate_generate_curl(request):
    """基于候选记录的 traceId 实时查 SLS 原始日志，生成脱敏复现 cURL 并写回 log_evidence.sample_curl。"""
    if request.method != "POST":
        return _err("仅支持 POST 请求")
    try:
        body = _parse_json_body(request)
    except ValueError as exc:
        return _err(exc)

    cand_id = body.get("id")
    if not cand_id:
        return _err("缺少参数 id")
    cand = DB_LogBugCandidate.objects.select_related("business", "run").filter(id=cand_id).first()
    if not cand:
        return _err("未找到对应候选记录")

    ev = dict(cand.log_evidence or {})
    trace_id = str(ev.get("trace_id") or "").strip()
    api_url = str(ev.get("api_url") or "").strip()
    raw_log = {}

    if trace_id:
        try:
            client = SLSClient.from_business(cand.business)
            start_t = cand.run.window_start if cand.run else ev.get("query_start")
            end_t = cand.run.window_end if cand.run else ev.get("query_end")
            raw_map = client.fetch_raw_logs_by_traces(start_t, end_t, [trace_id], line=20)
            raw_log = raw_map.get(trace_id) or {}
        except Exception as exc:
            return _err(f"查询 SLS 原始日志失败：{exc}")

    curl_text = build_sample_curl(raw_log, fallback_url=api_url)
    if not curl_text:
        return _err("未能从日志中提取到有效的接口 URL，无法生成 cURL")

    ev["sample_curl"] = curl_text
    cand.log_evidence = ev
    cand.save(update_fields=["log_evidence", "updated_at"])
    return _ok({"id": cand.id, "curl": curl_text}, message="cURL 生成成功")
