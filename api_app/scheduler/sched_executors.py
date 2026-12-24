# -*- coding: utf-8 -*-
"""定时任务执行器注册表（支持 log_inspector 与 custom_script）。"""
import os
import shlex
import subprocess
import sys

from api_app.log_inspector.log_defaults import DEFAULT_ENABLED_SCOPES, resolve_subject
from api_app.log_inspector.log_runner import InspectionAlreadyRunningError, run_business_inspection
from api_app.models import DB_LogBusiness

TASK_EXECUTORS = {}

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEDULE_SCRIPTS_DIR = os.path.join(APP_DIR, "data", "schedule_scripts")
ALLOWED_SCRIPT_EXTS = (".py", ".bat", ".cmd", ".ps1")
MAX_SCRIPT_SIZE_BYTES = 2 * 1024 * 1024  # 2MB


def register_executor(task_type):
    def decorator(func):
        TASK_EXECUTORS[task_type] = func
        return func
    return decorator


def resolve_script_path(script_filename):
    """校验并返回自定义脚本绝对路径，防止路径穿越。"""
    name = str(script_filename or "").strip()
    if not name or os.path.basename(name) != name or ".." in name or "/" in name or "\\" in name:
        raise ValueError("脚本文件名不合法")
    ext = os.path.splitext(name)[1].lower()
    if ext not in ALLOWED_SCRIPT_EXTS:
        raise ValueError(f"不支持的脚本类型：{ext}，仅支持 {', '.join(ALLOWED_SCRIPT_EXTS)}")
    return os.path.join(SCHEDULE_SCRIPTS_DIR, name)


def _build_script_command(script_path, args_str=""):
    ext = os.path.splitext(script_path)[1].lower()
    extra_args = []
    if str(args_str or "").strip():
        try:
            extra_args = shlex.split(str(args_str).strip(), posix=(os.name != "nt"))
        except ValueError as exc:
            raise ValueError(f"命令行参数语法错误：{exc}")
    if ext == ".py":
        return [sys.executable, script_path, *extra_args]
    if ext in (".bat", ".cmd"):
        return ["cmd.exe", "/c", script_path, *extra_args]
    if ext == ".ps1":
        return ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script_path, *extra_args]
    raise ValueError(f"不支持的脚本扩展名：{ext}")


def _tail_output(stdout_text, stderr_text, limit=600):
    parts = []
    out = (stdout_text or "").strip()
    err = (stderr_text or "").strip()
    if out:
        parts.append(out[-limit:])
    if err:
        parts.append("ERR: " + err[-limit:])
    text = " | ".join(parts)
    return text[-limit:] if len(text) > limit else text


def validate_task_params(task_type, task_params):
    """保存定时任务前校验并规范化 task_params。"""
    params = task_params if isinstance(task_params, dict) else {}
    if task_type == "log_inspector":
        biz_id = params.get("business_id")
        if not biz_id:
            raise ValueError("请选择目标日志巡检业务")
        biz = DB_LogBusiness.objects.filter(id=biz_id, is_del=False).first()
        if not biz:
            raise ValueError("所选日志巡检业务不存在或已删除")

        try:
            window_hours = float(params.get("window_hours") or 24)
            if window_hours <= 0:
                raise ValueError("巡检时间窗口必须大于 0")
        except (TypeError, ValueError):
            raise ValueError("巡检时间窗口必须是大于 0 的数字")

        raw_scopes = params.get("scopes")
        if raw_scopes is None:
            scopes = list(biz.enabled_scopes or DEFAULT_ENABLED_SCOPES)
        elif isinstance(raw_scopes, list):
            scopes = [str(s).strip() for s in raw_scopes if str(s).strip()]
        else:
            raise ValueError("巡检类型 scopes 必须是数组")
        if not scopes:
            raise ValueError("请至少勾选 1 个巡检类型")

        subj = resolve_subject(params.get("subject") or "all")
        return {
            "business_id": biz.id,
            "subject": subj["key"],
            "window_hours": int(window_hours) if window_hours.is_integer() else window_hours,
            "scopes": scopes,
        }

    if task_type == "custom_script":
        script_filename = str(params.get("script_filename") or "").strip()
        if not script_filename:
            raise ValueError("请先上传要执行的脚本文件")
        script_path = resolve_script_path(script_filename)
        if not os.path.isfile(script_path):
            raise ValueError("上传的脚本文件不存在，请重新上传")

        original_filename = str(params.get("original_filename") or script_filename).strip()[:200]
        args_str = str(params.get("args") or "").strip()[:500]
        if args_str:
            _build_script_command(script_path, args_str)

        try:
            timeout_minutes = int(params.get("timeout_minutes") or 10)
        except (TypeError, ValueError):
            raise ValueError("超时时间必须是整数（分钟）")
        if timeout_minutes < 1 or timeout_minutes > 120:
            raise ValueError("超时时间必须在 1 ~ 120 分钟之间")

        return {
            "script_filename": script_filename,
            "original_filename": original_filename,
            "args": args_str,
            "timeout_minutes": timeout_minutes,
        }

    raise ValueError(f"暂不支持的任务类型：{task_type}")


@register_executor("log_inspector")
def execute_log_inspector_task(task, *, trigger_type="scheduled", platform_base_url="", sls_client=None):
    """执行日志巡检定时任务（直接复用业务配置与企微/钉钉群推送）。"""
    params = task.task_params if isinstance(task.task_params, dict) else {}
    biz_id = params.get("business_id")
    biz = DB_LogBusiness.objects.filter(id=biz_id, is_del=False).first()
    if not biz:
        return {
            "status": "failed",
            "target_run_ids": {},
            "summary": {},
            "message": f"目标业务不存在或已删除（business_id={biz_id}）",
        }

    window_hours = params.get("window_hours") or 24
    scopes = params.get("scopes") or None
    subject = params.get("subject") or "all"

    try:
        run = run_business_inspection(
            biz,
            trigger_type="scheduled" if trigger_type == "scheduled" else "manual",
            triggered_by=f"schedule:{task.name}"[:50],
            window_hours=window_hours,
            scopes=scopes,
            subject=subject,
            sls_client=sls_client,
            notify_wecom=True,
            notify_dingtalk=True,
            platform_base_url=platform_base_url,
        )
    except InspectionAlreadyRunningError as exc:
        return {
            "status": "skipped",
            "target_run_ids": {"business_id": biz.id, "inspection_run_id": exc.run_id},
            "summary": {"business_name": biz.name},
            "message": f"跳过：{exc}",
        }

    cand_count = run.candidates.count()
    ov = run.overview_data or {}
    wecom_notify = ov.get("wecom_notify") or {}
    dingtalk_notify = ov.get("dingtalk_notify") or {}
    subj_info = ov.get("subject") if isinstance(ov.get("subject"), dict) else resolve_subject(subject)
    elapsed = (run.timing or {}).get("total_elapsed_s", 0)

    msg_parts = [f"批次 #{run.id}，候选 {cand_count} 条，耗时 {elapsed}s"]
    has_wecom = bool((biz.wecom_group or "").strip().startswith(("http://", "https://")))
    has_dingtalk = bool((biz.dingtalk_webhook or "").strip().startswith(("http://", "https://")))
    if wecom_notify.get("message") and (wecom_notify.get("ok") or has_wecom or not has_dingtalk):
        msg_parts.append(f"企微：{wecom_notify['message']}")
    if dingtalk_notify.get("message") and (dingtalk_notify.get("ok") or has_dingtalk):
        msg_parts.append(f"钉钉：{dingtalk_notify['message']}")
    if run.error_message:
        msg_parts.append(f"异常：{run.error_message[:240]}")

    return {
        "status": run.status if run.status in ("success", "partial", "failed") else "failed",
        "target_run_ids": {
            "business_id": biz.id,
            "inspection_run_id": run.id,
        },
        "summary": {
            "business_name": biz.name,
            "subject_label": subj_info.get("label", "全学科"),
            "candidate_count": cand_count,
            "section_statuses": run.section_statuses or {},
            "wecom_notify": wecom_notify,
            "dingtalk_notify": dingtalk_notify,
        },
        "message": "；".join(msg_parts),
    }


@register_executor("custom_script")
def execute_custom_script_task(task, *, trigger_type="scheduled", platform_base_url="", sls_client=None):
    """在独立子进程执行用户上传的 .py / .bat / .cmd / .ps1 脚本，带超时强杀与退出码判定。"""
    params = task.task_params if isinstance(task.task_params, dict) else {}
    script_filename = params.get("script_filename") or ""
    original_filename = params.get("original_filename") or script_filename
    args_str = params.get("args") or ""
    timeout_minutes = max(1, int(params.get("timeout_minutes") or 10))

    try:
        script_path = resolve_script_path(script_filename)
        if not os.path.isfile(script_path):
            raise ValueError(f"脚本文件不存在：{original_filename}")
        cmd = _build_script_command(script_path, args_str)
    except ValueError as exc:
        return {
            "status": "failed",
            "target_run_ids": {},
            "summary": {"script": original_filename},
            "message": str(exc),
        }

    run_env = dict(os.environ)
    run_env["PYTHONIOENCODING"] = "utf-8"

    try:
        proc = subprocess.run(
            cmd,
            cwd=SCHEDULE_SCRIPTS_DIR,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_minutes * 60,
            env=run_env,
        )
    except subprocess.TimeoutExpired as exc:
        out_str = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err_str = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        tail = _tail_output(out_str, err_str, 400)
        msg = f"脚本执行超时（>{timeout_minutes} 分钟）已终止"
        if tail:
            msg += f"；输出：{tail}"
        return {
            "status": "failed",
            "target_run_ids": {},
            "summary": {"script": original_filename, "timeout_minutes": timeout_minutes},
            "message": msg,
        }
    except Exception as exc:
        return {
            "status": "failed",
            "target_run_ids": {},
            "summary": {"script": original_filename},
            "message": f"启动脚本失败：{exc}",
        }

    tail = _tail_output(proc.stdout, proc.stderr, 500)
    ok = proc.returncode == 0
    msg = f"退出码 {proc.returncode}" + (f"；输出：{tail}" if tail else "")
    return {
        "status": "success" if ok else "failed",
        "target_run_ids": {},
        "summary": {
            "script": original_filename,
            "returncode": proc.returncode,
        },
        "message": msg,
    }


def get_executor(task_type):
    return TASK_EXECUTORS.get(task_type)
