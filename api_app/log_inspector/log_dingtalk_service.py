# -*- coding: utf-8 -*-
"""钉钉群巡检摘要与失败告警推送服务（Webhook 模式，支持自定义关键词与可选加签，附带平台直达链接）。"""
import base64
import hashlib
import hmac
import logging
import os
import time
import urllib.parse

from django.utils import timezone
import requests

from .analyzers import ANALYZER_REGISTRY

logger = logging.getLogger(__name__)


def _resolve_webhook(business):
    """优先使用业务配置的 dingtalk_webhook（若为 http(s) Webhook URL），否则回退环境变量 DINGTALK_WEBHOOK_URL。"""
    target = (getattr(business, "dingtalk_webhook", "") or "").strip()
    if target.startswith("http://") or target.startswith("https://"):
        return target
    return os.environ.get("DINGTALK_WEBHOOK_URL", "").strip()


def _resolve_secret(business):
    """优先使用业务配置的 dingtalk_secret，否则回退环境变量 DINGTALK_WEBHOOK_SECRET（未启用加签可留空）。"""
    secret = (getattr(business, "dingtalk_secret", "") or "").strip()
    if secret:
        return secret
    return os.environ.get("DINGTALK_WEBHOOK_SECRET", "").strip()


def build_signed_url(webhook, secret="", timestamp_ms=None):
    """若配置了加签 Secret，按钉钉规范计算 HMAC-SHA256 签名并拼接到 Webhook URL。"""
    secret = (secret or "").strip()
    if not secret:
        return webhook
    ts = str(int(timestamp_ms if timestamp_ms is not None else round(time.time() * 1000)))
    string_to_sign = f"{ts}\n{secret}".encode("utf-8")
    hmac_code = hmac.new(secret.encode("utf-8"), string_to_sign, digestmod=hashlib.sha256).digest()
    sign = urllib.parse.quote_plus(base64.b64encode(hmac_code))
    sep = "&" if "?" in webhook else "?"
    return f"{webhook}{sep}timestamp={ts}&sign={sign}"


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


def _status_label(status):
    status_map = {
        "success": "✅ 巡检完成",
        "partial": "⚠️ 部分完成",
        "failed": "❌ 巡检失败",
        "running": "⏳ 执行中",
    }
    return status_map.get(status, status)


def build_run_title(run):
    """构造钉钉 Markdown 消息预览标题（包含“日志巡检”关键词）。"""
    biz = run.business
    return f"日志巡检通知 · {biz.name}（{_status_label(run.status)}）"


def build_run_markdown(run, base_url=""):
    """构造钉钉 Markdown 巡检摘要正文（兼容钉钉换行规范，控制在安全字节上限内）。"""
    biz = run.business
    title = build_run_title(run)
    elapsed = (run.timing or {}).get("total_elapsed_s", 0)
    win_start = _fmt_bj_time(run.window_start)
    win_end = _fmt_bj_time(run.window_end)
    subj = (run.overview_data or {}).get("subject")
    subj_label = subj.get("label") if isinstance(subj, dict) else ""

    lines = [
        f"### {title}",
        "",
        f"> 批次：`#{run.id}` ｜ 窗口：`{win_start} ~ {win_end}` ｜ 耗时：`{elapsed}s`  ",
    ]
    if subj_label:
        lines.append(f"> 学科范围：{subj_label}  ")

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
    if len(encoded) > 15000:
        content = encoded[:15000].decode("utf-8", errors="ignore") + "\n\n> （已截断）"
    return content


def notify_run_finished(run, timeout=10, base_url=""):
    """推送巡检结果到钉钉群机器人。返回 (ok, message)，不向调用方抛未捕获异常。"""
    biz = run.business
    webhook = _resolve_webhook(biz)
    if not webhook:
        return False, "未配置钉钉 Webhook（业务 dingtalk_webhook 非 URL 且未设置 DINGTALK_WEBHOOK_URL）"

    secret = _resolve_secret(biz)
    url = build_signed_url(webhook, secret=secret)
    payload = {
        "msgtype": "markdown",
        "markdown": {
            "title": build_run_title(run),
            "text": build_run_markdown(run, base_url=base_url),
        },
    }
    try:
        resp = requests.post(url, json=payload, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        if data.get("errcode", 0) != 0:
            msg = f"钉钉返回错误：{data.get('errmsg') or data}"
            logger.warning(msg)
            return False, msg
        return True, "钉钉推送成功"
    except Exception as exc:
        msg = f"钉钉推送异常：{exc}"
        logger.warning(msg)
        return False, msg
