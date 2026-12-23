# -*- coding: utf-8 -*-
"""企业微信巡检摘要与失败告警推送服务（Webhook 模式，附带平台直达链接）。"""
import logging
import os

from django.utils import timezone
import requests

from .analyzers import ANALYZER_REGISTRY

logger = logging.getLogger(__name__)


def _resolve_webhook(business):
    """优先使用业务配置的 wecom_group（若为 http(s) Webhook URL），否则回退环境变量 WECOM_WEBHOOK_URL。"""
    target = (getattr(business, "wecom_group", "") or "").strip()
    if target.startswith("http://") or target.startswith("https://"):
        return target
    return os.environ.get("WECOM_WEBHOOK_URL", "").strip()


def _build_platform_url(business, base_url=""):
    base = (os.environ.get("LOG_INSPECTOR_BASE_URL") or base_url or "").strip().rstrip("/")
    path = f"/log_inspector/?business={business.id}"
    return f"{base}{path}" if base else path


def _fmt_bj_time(dt):
    if not dt:
        return "-"
    if timezone.is_aware(dt):
        dt = timezone.localtime(dt)
    return dt.strftime("%Y-%m-%d %H:%M")


def build_run_markdown(run, base_url=""):
    """构造企微 Markdown 巡检摘要（控制在 4096 字节上限内）。"""
    biz = run.business
    status_map = {
        "success": "✅ 巡检完成",
        "partial": "⚠️ 部分完成",
        "failed": "❌ 巡检失败",
        "running": "⏳ 执行中",
    }
    status_label = status_map.get(run.status, run.status)
    elapsed = (run.timing or {}).get("total_elapsed_s", 0)
    win_start = _fmt_bj_time(run.window_start)
    win_end = _fmt_bj_time(run.window_end)
    subj = (run.overview_data or {}).get("subject")
    subj_label = subj.get("label") if isinstance(subj, dict) else ""

    lines = [
        f"### 日志巡检通知 · {biz.name}（{status_label}）",
        f"> 批次：`#{run.id}` ｜ 窗口：`{win_start} ~ {win_end}` ｜ 耗时：`{elapsed}s`",
    ]
    if subj_label:
        lines.append(f"> 学科范围：{subj_label}")

    statuses = run.section_statuses or {}
    if statuses:
        lines.append("")
        for scope, info in statuses.items():
            cls = ANALYZER_REGISTRY.get(scope)
            label = cls.label if cls else scope
            st = info.get("status", "-")
            cnt = info.get("count", 0)
            sec_t = info.get("elapsed_s", 0)
            icon = "🟢" if st == "ok" else ("🟡" if st == "partial" else ("🔴" if st == "error" else "⚪"))
            lines.append(f"- {icon} **{label}**：{cnt} 条候选（{st}，{sec_t}s）")

    if run.error_message:
        lines.append("")
        lines.append(f"> ⚠️ 异常摘要：{run.error_message[:300]}")

    url = _build_platform_url(biz, base_url=base_url)
    lines.append("")
    lines.append(f"👉 [进入日志巡检平台审核与提单]({url})")

    content = "\n".join(lines)
    encoded = content.encode("utf-8")
    if len(encoded) > 3900:
        content = encoded[:3900].decode("utf-8", errors="ignore") + "\n> （已截断）"
    return content


def notify_run_finished(run, timeout=10, base_url=""):
    """推送巡检结果到企业微信群机器人。返回 (ok, message)，不向调用方抛未捕获异常。"""
    biz = run.business
    webhook = _resolve_webhook(biz)
    if not webhook:
        return False, "未配置企微 Webhook（业务 wecom_group 非 URL 且未设置 WECOM_WEBHOOK_URL）"

    payload = {
        "msgtype": "markdown",
        "markdown": {"content": build_run_markdown(run, base_url=base_url)},
    }
    try:
        resp = requests.post(webhook, json=payload, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        if data.get("errcode", 0) != 0:
            msg = f"企微返回错误：{data.get('errmsg') or data}"
            logger.warning(msg)
            return False, msg
        return True, "企微推送成功"
    except Exception as exc:
        msg = f"企微推送异常：{exc}"
        logger.warning(msg)
        return False, msg
