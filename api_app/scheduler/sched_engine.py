# -*- coding: utf-8 -*-
"""平台内置轻量定时调度引擎：后台守护线程每 10 秒扫 DB 到期任务，支持原子抢占与防重入。"""
from datetime import timedelta
import logging
import os
import sys
import threading
import time

from django.db import close_old_connections
from django.utils import timezone

from api_app.models import DB_ScheduledTask, DB_ScheduledTaskLog

from .sched_cron import compute_next_run
from .sched_executors import get_executor

logger = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = 10
STALE_LOG_MINUTES = 35

_lock = threading.Lock()
_scheduler_thread = None
_stop_event = threading.Event()
_started_at = None
_last_tick_at = None
_last_known_base_url = ""

_SKIP_COMMANDS = {
    "makemigrations",
    "migrate",
    "test",
    "collectstatic",
    "shell",
    "dbshell",
    "check",
    "createsuperuser",
    "changepassword",
    "loaddata",
    "dumpdata",
    "run_log_inspection",
}


def remember_base_url(base_url):
    """记录最近一次 Web 请求的访问地址，供后台定时推送企微消息拼接可点击链接。"""
    global _last_known_base_url
    cleaned = str(base_url or "").strip().rstrip("/")
    if cleaned.startswith("http://") or cleaned.startswith("https://"):
        _last_known_base_url = cleaned


def get_effective_base_url(override=""):
    return (
        str(override or "").strip().rstrip("/")
        or (os.environ.get("LOG_INSPECTOR_BASE_URL") or "").strip().rstrip("/")
        or _last_known_base_url
    )


def get_scheduler_status():
    alive = bool(_scheduler_thread and _scheduler_thread.is_alive())
    return {
        "running": alive,
        "poll_interval_s": POLL_INTERVAL_SECONDS,
        "started_at": timezone.localtime(_started_at).strftime("%Y-%m-%d %H:%M:%S") if _started_at else "",
        "last_tick_at": timezone.localtime(_last_tick_at).strftime("%Y-%m-%d %H:%M:%S") if _last_tick_at else "",
    }


def _cleanup_stale_task_logs(task):
    cutoff = timezone.now() - timedelta(minutes=STALE_LOG_MINUTES)
    stale_qs = DB_ScheduledTaskLog.objects.filter(
        task=task,
        status="running",
        started_at__lt=cutoff,
    )
    if stale_qs.exists():
        stale_qs.update(
            status="failed",
            message=f"执行超过 {STALE_LOG_MINUTES} 分钟未结束，已自动超时释放",
            finished_at=timezone.now(),
        )


def _execute_task_log(task, log_obj, *, trigger_type="scheduled", platform_base_url="", sls_client=None):
    began = time.monotonic()
    executor = get_executor(task.task_type)
    if executor is None:
        finished = timezone.now()
        close_old_connections()
        log_obj.status = "failed"
        log_obj.message = f"未注册的任务执行器：{task.task_type}"
        log_obj.finished_at = finished
        log_obj.duration_seconds = round(time.monotonic() - began, 2)
        log_obj.save(update_fields=["status", "message", "finished_at", "duration_seconds"])
        DB_ScheduledTask.objects.filter(id=task.id).update(last_status="failed", last_run_at=finished)
        return log_obj

    try:
        res = executor(
            task,
            trigger_type=trigger_type,
            platform_base_url=get_effective_base_url(platform_base_url),
            sls_client=sls_client,
        )
        status = res.get("status") or "success"
        target_run_ids = res.get("target_run_ids") or {}
        summary = res.get("summary") or {}
        message = str(res.get("message") or "")
    except Exception as exc:
        logger.exception("定时任务执行异常 task_id=%s log_id=%s", task.id, log_obj.id)
        status = "failed"
        target_run_ids = {}
        summary = {}
        message = f"执行异常：{exc}"

    finished = timezone.now()
    elapsed = round(time.monotonic() - began, 2)
    close_old_connections()
    log_obj.status = status
    log_obj.target_run_ids = target_run_ids
    log_obj.summary = summary
    log_obj.message = message[:2000]
    log_obj.finished_at = finished
    log_obj.duration_seconds = elapsed
    log_obj.save(
        update_fields=["status", "target_run_ids", "summary", "message", "finished_at", "duration_seconds"]
    )
    DB_ScheduledTask.objects.filter(id=task.id).update(last_status=status, last_run_at=finished)
    return log_obj


def dispatch_task_async(task, *, trigger_type="scheduled", platform_base_url="", sls_client=None):
    """创建执行记录并在独立后台线程运行；若命中防重入策略则返回 skipped 记录。"""
    close_old_connections()
    _cleanup_stale_task_logs(task)

    if task.overlap_policy == "skip":
        active = DB_ScheduledTaskLog.objects.filter(task=task, status="running").order_by("-id").first()
        if active:
            now = timezone.now()
            skipped = DB_ScheduledTaskLog.objects.create(
                task=task,
                trigger_type=trigger_type,
                status="skipped",
                message=f"上一次执行（#{active.id}）仍在进行中，本次按防重入策略自动跳过",
                finished_at=now,
                duration_seconds=0.0,
            )
            DB_ScheduledTask.objects.filter(id=task.id).update(last_status="skipped", last_run_at=now)
            return skipped

    now = timezone.now()
    log_obj = DB_ScheduledTaskLog.objects.create(
        task=task,
        trigger_type=trigger_type,
        status="running",
        message="正在执行中…",
    )
    DB_ScheduledTask.objects.filter(id=task.id).update(last_status="running", last_run_at=now)

    def _worker():
        close_old_connections()
        try:
            _execute_task_log(
                task,
                log_obj,
                trigger_type=trigger_type,
                platform_base_url=platform_base_url,
                sls_client=sls_client,
            )
        finally:
            close_old_connections()

    th = threading.Thread(
        target=_worker,
        name=f"scheduled-task-{task.id}-log-{log_obj.id}",
        daemon=True,
    )
    th.start()
    return log_obj


def tick_once(now=None, *, run_sync=False, sls_client=None):
    """扫描所有到期任务并原子抢占触发。返回本次触发的 DB_ScheduledTaskLog 列表。"""
    global _last_tick_at
    close_old_connections()
    current = now if now is not None else timezone.now()
    _last_tick_at = current

    due_tasks = list(
        DB_ScheduledTask.objects.filter(
            is_del=False,
            is_enabled=True,
            next_run_at__isnull=False,
            next_run_at__lte=current,
        ).order_by("next_run_at", "id")
    )

    triggered_logs = []
    for task in due_tasks:
        expected_next = task.next_run_at
        try:
            new_next = compute_next_run(task.schedule_mode, task.schedule_config, after=current)
        except ValueError as exc:
            DB_ScheduledTask.objects.filter(id=task.id).update(is_enabled=False, last_status="failed")
            DB_ScheduledTaskLog.objects.create(
                task=task,
                trigger_type="scheduled",
                status="failed",
                message=f"频率配置异常，已自动停用：{exc}",
                finished_at=current,
                duration_seconds=0.0,
            )
            continue

        # 原子抢占：确保多进程/并发场景下同一触发窗口只执行一次
        claimed = DB_ScheduledTask.objects.filter(
            id=task.id,
            is_del=False,
            is_enabled=True,
            next_run_at=expected_next,
        ).update(next_run_at=new_next)
        if claimed != 1:
            continue

        task.next_run_at = new_next
        if run_sync:
            _cleanup_stale_task_logs(task)
            if task.overlap_policy == "skip" and DB_ScheduledTaskLog.objects.filter(task=task, status="running").exists():
                log_obj = DB_ScheduledTaskLog.objects.create(
                    task=task,
                    trigger_type="scheduled",
                    status="skipped",
                    message="上一次执行仍在进行中，本次按防重入策略自动跳过",
                    finished_at=current,
                    duration_seconds=0.0,
                )
                DB_ScheduledTask.objects.filter(id=task.id).update(last_status="skipped", last_run_at=current)
            else:
                log_obj = DB_ScheduledTaskLog.objects.create(
                    task=task,
                    trigger_type="scheduled",
                    status="running",
                    message="正在执行中…",
                )
                DB_ScheduledTask.objects.filter(id=task.id).update(last_status="running", last_run_at=current)
                _execute_task_log(task, log_obj, trigger_type="scheduled", sls_client=sls_client)
            triggered_logs.append(log_obj)
        else:
            log_obj = dispatch_task_async(task, trigger_type="scheduled", sls_client=sls_client)
            triggered_logs.append(log_obj)

    return triggered_logs


def _scheduler_loop():
    logger.info("内置定时任务调度线程已启动（轮询间隔 %ss）", POLL_INTERVAL_SECONDS)
    while not _stop_event.is_set():
        try:
            tick_once()
        except Exception:
            logger.exception("定时任务调度轮询异常")
        finally:
            close_old_connections()
        _stop_event.wait(POLL_INTERVAL_SECONDS)


def _should_autostart():
    """仅在实际提供 Web 服务时自动启动调度线程，避免 migrate/test/runserver 父进程重复启动。"""
    if os.environ.get("DISABLE_BUILTIN_SCHEDULER", "").strip() in ("1", "true", "True"):
        return False
    argv = [str(a) for a in sys.argv]
    if any(cmd in _SKIP_COMMANDS for cmd in argv[1:3]):
        return False
    if "pytest" in (argv[0] if argv else ""):
        return False
    if "runserver" in argv:
        # Django runserver 默认热重载会有父/子两个进程，仅在子进程 RUN_MAIN=true 或 --noreload 时启动
        if "--noreload" not in argv and os.environ.get("RUN_MAIN") != "true":
            return False
    return True


def start_scheduler_if_needed():
    global _scheduler_thread, _started_at
    if not _should_autostart():
        return False
    with _lock:
        if _scheduler_thread and _scheduler_thread.is_alive():
            return True
        _stop_event.clear()
        _started_at = timezone.now()
        _scheduler_thread = threading.Thread(
            target=_scheduler_loop,
            name="api-project-builtin-scheduler",
            daemon=True,
        )
        _scheduler_thread.start()
        return True
