# -*- coding: utf-8 -*-
"""定时任务中心 HTTP 接口视图（统一返回 {code, message, data}）。"""
import json
import os
import re
from uuid import uuid4

from django.http import JsonResponse
from django.utils import timezone

from api_app.log_inspector.analyzers import ANALYZER_REGISTRY, list_scope_registry
from api_app.log_inspector.log_defaults import (
    DEFAULT_ENABLED_SCOPES,
    DEFAULT_SUBJECTS,
    get_business_enabled_scopes,
    resolve_subject,
)
from api_app.models import DB_LogBusiness, DB_ScheduledTask, DB_ScheduledTaskLog
from api_app.scheduler.sched_cron import (
    compute_next_run,
    describe_schedule,
    normalize_schedule,
    preview_next_runs,
)
from api_app.scheduler.sched_engine import (
    dispatch_task_async,
    get_scheduler_status,
    remember_base_url,
)
from api_app.scheduler.sched_executors import (
    ALLOWED_SCRIPT_EXTS,
    MAX_SCRIPT_SIZE_BYTES,
    SCHEDULE_SCRIPTS_DIR,
    validate_task_params,
)

WINDOW_HOUR_OPTIONS = [
    {"value": 1, "label": "一小时"},
    {"value": 6, "label": "6小时"},
    {"value": 24, "label": "一天"},
    {"value": 72, "label": "三天"},
    {"value": 168, "label": "一周"},
]
_WINDOW_LABEL_MAP = {opt["value"]: opt["label"] for opt in WINDOW_HOUR_OPTIONS}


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


def _fmt_bj(dt, with_seconds=True):
    if not dt:
        return ""
    if timezone.is_aware(dt):
        dt = timezone.localtime(dt)
    return dt.strftime("%Y-%m-%d %H:%M:%S" if with_seconds else "%Y-%m-%d %H:%M")


def _fmt_window(hours):
    try:
        iv = int(hours) if float(hours).is_integer() else float(hours)
    except (TypeError, ValueError):
        return "-"
    return _WINDOW_LABEL_MAP.get(iv, f"{iv}小时")


def _serialize_log(log_obj, task_name_map=None):
    if not log_obj:
        return None
    tname = (task_name_map or {}).get(log_obj.task_id)
    if tname is None:
        tname = getattr(log_obj.task, "name", f"#{log_obj.task_id}")
    return {
        "id": log_obj.id,
        "task_id": log_obj.task_id,
        "task_name": tname,
        "trigger_type": log_obj.trigger_type,
        "status": log_obj.status,
        "target_run_ids": log_obj.target_run_ids or {},
        "summary": log_obj.summary or {},
        "message": log_obj.message or "",
        "started_at": _fmt_bj(log_obj.started_at),
        "finished_at": _fmt_bj(log_obj.finished_at),
        "duration_seconds": log_obj.duration_seconds,
    }


def _serialize_task(task, biz_map=None, latest_log=None):
    params = task.task_params if isinstance(task.task_params, dict) else {}
    target_summary = {}
    if task.task_type == "log_inspector":
        biz_id = params.get("business_id")
        biz = (biz_map or {}).get(biz_id)
        if biz is None and biz_id:
            biz = DB_LogBusiness.objects.filter(id=biz_id, is_del=False).first()
        subj = resolve_subject(params.get("subject") or "all")
        scopes = params.get("scopes") or []
        scope_labels = [
            ANALYZER_REGISTRY[s].label if s in ANALYZER_REGISTRY else s
            for s in scopes
        ]
        wecom_url = (getattr(biz, "wecom_group", "") or "").strip() if biz else ""
        has_wecom = wecom_url.startswith("http://") or wecom_url.startswith("https://")
        dingtalk_url = (getattr(biz, "dingtalk_webhook", "") or "").strip() if biz else ""
        has_dingtalk = dingtalk_url.startswith("http://") or dingtalk_url.startswith("https://")
        target_summary = {
            "business_id": biz.id if biz else biz_id,
            "business_name": biz.name if biz else f"业务 #{biz_id or '-'}（已删除）",
            "subject_label": subj["label"],
            "window_hours": params.get("window_hours") or 24,
            "window_label": _fmt_window(params.get("window_hours") or 24),
            "scope_labels": scope_labels,
            "has_wecom": has_wecom,
            "has_dingtalk": has_dingtalk,
        }
    elif task.task_type == "custom_script":
        target_summary = {
            "script_filename": params.get("script_filename") or "",
            "original_filename": params.get("original_filename") or params.get("script_filename") or "",
            "args": params.get("args") or "",
            "timeout_minutes": params.get("timeout_minutes") or 10,
        }

    return {
        "id": task.id,
        "name": task.name,
        "task_type": task.task_type,
        "description": task.description or "",
        "schedule_mode": task.schedule_mode,
        "schedule_config": task.schedule_config or {},
        "schedule_desc": describe_schedule(task.schedule_mode, task.schedule_config),
        "task_params": params,
        "target_summary": target_summary,
        "overlap_policy": task.overlap_policy,
        "is_enabled": task.is_enabled,
        "next_run_at": _fmt_bj(task.next_run_at, with_seconds=False),
        "last_run_at": _fmt_bj(task.last_run_at),
        "last_status": task.last_status,
        "latest_log": _serialize_log(latest_log, {task.id: task.name}) if latest_log else None,
        "created_at": _fmt_bj(task.created_at),
        "updated_at": _fmt_bj(task.updated_at),
    }


# 1. GET /api/schedules/meta/
def schedule_meta(request):
    remember_base_url(request.build_absolute_uri("/"))
    businesses = list(DB_LogBusiness.objects.filter(is_del=False).order_by("sort", "id"))
    biz_items = []
    for b in businesses:
        wecom = (b.wecom_group or "").strip()
        dingtalk = (b.dingtalk_webhook or "").strip()
        biz_items.append({
            "id": b.id,
            "name": b.name,
            "code": b.code,
            "enabled_scopes": get_business_enabled_scopes(b),
            "has_wecom": wecom.startswith("http://") or wecom.startswith("https://"),
            "wecom_group": wecom,
            "has_dingtalk": dingtalk.startswith("http://") or dingtalk.startswith("https://"),
            "dingtalk_webhook": dingtalk,
        })
    return _ok({
        "businesses": biz_items,
        "subjects": list(DEFAULT_SUBJECTS),
        "scope_registry": list_scope_registry(),
        "default_scopes": list(DEFAULT_ENABLED_SCOPES),
        "window_options": list(WINDOW_HOUR_OPTIONS),
        "allowed_script_exts": list(ALLOWED_SCRIPT_EXTS),
        "scheduler_status": get_scheduler_status(),
    })


# 2. GET /api/schedules/list/
def schedule_list(request):
    remember_base_url(request.build_absolute_uri("/"))
    enabled_filter = (request.GET.get("enabled") or "all").strip().lower()
    task_type_filter = (request.GET.get("task_type") or "all").strip()
    keyword = (request.GET.get("keyword") or "").strip().lower()

    qs = DB_ScheduledTask.objects.filter(is_del=False).order_by("-is_enabled", "-id")
    if enabled_filter == "true":
        qs = qs.filter(is_enabled=True)
    elif enabled_filter == "false":
        qs = qs.filter(is_enabled=False)
    if task_type_filter and task_type_filter != "all":
        qs = qs.filter(task_type=task_type_filter)

    tasks = list(qs)
    if keyword:
        tasks = [
            t for t in tasks
            if keyword in (t.name or "").lower() or keyword in (t.description or "").lower()
        ]

    biz_map = {b.id: b for b in DB_LogBusiness.objects.filter(is_del=False)}
    latest_logs = {}
    for t in tasks:
        latest_logs[t.id] = DB_ScheduledTaskLog.objects.filter(task_id=t.id).order_by("-id").first()

    return _ok({
        "tasks": [_serialize_task(t, biz_map=biz_map, latest_log=latest_logs.get(t.id)) for t in tasks],
        "scheduler_status": get_scheduler_status(),
    })


# 3. POST /api/schedules/save/
def schedule_save(request):
    if request.method != "POST":
        return _err("仅支持 POST 请求")
    remember_base_url(request.build_absolute_uri("/"))
    try:
        body = _parse_json_body(request)
    except ValueError as exc:
        return _err(exc)

    task_id = body.get("id")
    name = str(body.get("name") or "").strip()
    if not name:
        return _err("任务名称不能为空")
    task_type = str(body.get("task_type") or "log_inspector").strip()
    description = str(body.get("description") or "").strip()[:300]
    overlap_policy = str(body.get("overlap_policy") or "skip").strip()
    if overlap_policy not in ("skip", "allow"):
        return _err("防重入策略仅支持 skip 或 allow")
    is_enabled = bool(body.get("is_enabled", True))

    try:
        mode, norm_cfg = normalize_schedule(body.get("schedule_mode"), body.get("schedule_config"))
        norm_params = validate_task_params(task_type, body.get("task_params"))
        next_run = compute_next_run(mode, norm_cfg) if is_enabled else None
    except ValueError as exc:
        return _err(exc)

    old_script_filename = ""
    if task_id:
        task = DB_ScheduledTask.objects.filter(id=task_id, is_del=False).first()
        if not task:
            return _err("未找到对应定时任务")
        if task.task_type == "custom_script" and isinstance(task.task_params, dict):
            old_script_filename = str(task.task_params.get("script_filename") or "").strip()
    else:
        task = DB_ScheduledTask()

    task.name = name[:100]
    task.task_type = task_type
    task.description = description
    task.schedule_mode = mode
    task.schedule_config = norm_cfg
    task.task_params = norm_params
    task.overlap_policy = overlap_policy
    task.is_enabled = is_enabled
    task.next_run_at = next_run
    task.is_del = False
    task.save()

    # 若自定义脚本已替换或切换类型，清理不再被其他任务引用的旧脚本文件
    new_script_filename = norm_params.get("script_filename", "") if task_type == "custom_script" else ""
    if old_script_filename and old_script_filename != new_script_filename:
        still_used = any(
            isinstance(t.task_params, dict) and t.task_params.get("script_filename") == old_script_filename
            for t in DB_ScheduledTask.objects.filter(is_del=False, task_type="custom_script").exclude(id=task.id)
        )
        if not still_used:
            old_path = os.path.join(SCHEDULE_SCRIPTS_DIR, os.path.basename(old_script_filename))
            try:
                if os.path.isfile(old_path):
                    os.remove(old_path)
            except OSError:
                pass

    latest = DB_ScheduledTaskLog.objects.filter(task_id=task.id).order_by("-id").first()
    return _ok(_serialize_task(task, latest_log=latest), message="保存成功")


# 4. POST /api/schedules/toggle/
def schedule_toggle(request):
    if request.method != "POST":
        return _err("仅支持 POST 请求")
    remember_base_url(request.build_absolute_uri("/"))
    try:
        body = _parse_json_body(request)
    except ValueError as exc:
        return _err(exc)

    task_id = body.get("id")
    if not task_id:
        return _err("缺少参数 id")
    task = DB_ScheduledTask.objects.filter(id=task_id, is_del=False).first()
    if not task:
        return _err("未找到对应定时任务")

    new_enabled = body.get("is_enabled")
    if new_enabled is None:
        new_enabled = not task.is_enabled
    else:
        new_enabled = bool(new_enabled)

    try:
        next_run = compute_next_run(task.schedule_mode, task.schedule_config) if new_enabled else None
    except ValueError as exc:
        return _err(f"启用失败，频率配置异常：{exc}")

    task.is_enabled = new_enabled
    task.next_run_at = next_run
    task.save(update_fields=["is_enabled", "next_run_at", "updated_at"])
    latest = DB_ScheduledTaskLog.objects.filter(task_id=task.id).order_by("-id").first()
    return _ok(
        _serialize_task(task, latest_log=latest),
        message="已启用" if new_enabled else "已停用",
    )


# 5. POST /api/schedules/delete/
def schedule_delete(request):
    if request.method != "POST":
        return _err("仅支持 POST 请求")
    try:
        body = _parse_json_body(request)
    except ValueError as exc:
        return _err(exc)

    task_id = body.get("id")
    if not task_id:
        return _err("缺少参数 id")
    updated = DB_ScheduledTask.objects.filter(id=task_id, is_del=False).update(
        is_del=True,
        is_enabled=False,
        next_run_at=None,
    )
    if not updated:
        return _err("未找到对应定时任务或已删除")
    return _ok({"id": task_id}, message="删除成功")


# 6. POST /api/schedules/preview/
def schedule_preview(request):
    if request.method != "POST":
        return _err("仅支持 POST 请求")
    try:
        body = _parse_json_body(request)
    except ValueError as exc:
        return _err(exc)

    try:
        mode, cfg = normalize_schedule(body.get("schedule_mode"), body.get("schedule_config"))
        count = int(body.get("count") or 5)
        next_runs = preview_next_runs(mode, cfg, count=count)
        desc = describe_schedule(mode, cfg)
    except (ValueError, TypeError) as exc:
        return _err(exc)

    return _ok({"schedule_desc": desc, "next_runs": next_runs})


# 7. POST /api/schedules/run_now/
def schedule_run_now(request):
    if request.method != "POST":
        return _err("仅支持 POST 请求")
    base_url = request.build_absolute_uri("/").rstrip("/")
    remember_base_url(base_url)
    try:
        body = _parse_json_body(request)
    except ValueError as exc:
        return _err(exc)

    task_id = body.get("id")
    if not task_id:
        return _err("缺少参数 id")
    task = DB_ScheduledTask.objects.filter(id=task_id, is_del=False).first()
    if not task:
        return _err("未找到对应定时任务")

    log_obj = dispatch_task_async(task, trigger_type="manual", platform_base_url=base_url)
    msg = "已跳过（上轮仍在运行）" if log_obj.status == "skipped" else "已触发后台执行"
    return _ok({"log": _serialize_log(log_obj, {task.id: task.name})}, message=msg)


# 8. GET /api/schedules/logs/
def schedule_logs(request):
    remember_base_url(request.build_absolute_uri("/"))
    task_id = (request.GET.get("task_id") or "").strip()
    try:
        limit = max(1, min(100, int(request.GET.get("limit") or 30)))
    except ValueError:
        limit = 30

    qs = DB_ScheduledTaskLog.objects.select_related("task").order_by("-id")
    if task_id:
        qs = qs.filter(task_id=task_id)
    rows = list(qs[:limit])
    return _ok({"logs": [_serialize_log(r) for r in rows]})


# 9. POST /api/schedules/upload_script/
def schedule_upload_script(request):
    """上传自定义定时执行脚本（支持 .py / .bat / .cmd / .ps1，最大 2MB）。"""
    if request.method != "POST":
        return _err("仅支持 POST 请求")
    uploaded = request.FILES.get("file")
    if not uploaded:
        return _err("请选择要上传的脚本文件")

    orig_name = os.path.basename(str(uploaded.name or "").strip())
    ext = os.path.splitext(orig_name)[1].lower()
    if ext not in ALLOWED_SCRIPT_EXTS:
        return _err(f"不支持的脚本格式（{ext or '无后缀'}），仅支持 {', '.join(ALLOWED_SCRIPT_EXTS)}")
    if uploaded.size > MAX_SCRIPT_SIZE_BYTES:
        return _err("脚本文件大小不能超过 2MB")

    stem = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fa5]+", "_", os.path.splitext(orig_name)[0]).strip("_") or "script"
    stored_name = f"{uuid4().hex[:12]}_{stem[:60]}{ext}"
    os.makedirs(SCHEDULE_SCRIPTS_DIR, exist_ok=True)
    dest_path = os.path.join(SCHEDULE_SCRIPTS_DIR, stored_name)
    with open(dest_path, "wb") as f:
        for chunk in uploaded.chunks():
            f.write(chunk)

    return _ok(
        {
            "script_filename": stored_name,
            "original_filename": orig_name,
            "size": uploaded.size,
        },
        message="脚本上传成功",
    )
