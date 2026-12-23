# -*- coding: utf-8 -*-
"""日志与敏感信息二次脱敏工具（迁移自 log-defect-analyzer/run.py）。"""
import re

PHONE_SLS_PATTERN = r"(^|[^0-9])(1[3-9][0-9]{9})([^0-9]|$)"
_PHONE_PY_PATTERN = re.compile(r"(?<!\d)(1[3-9]\d{9})(?!\d)")
_JWT_PATTERN = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
_BEARER_PATTERN = re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/=-]+")
_SECRET_KV_PATTERN = re.compile(
    r"(?i)(token|password|passwd|secret|authorization|access[_-]?key)(\"?\s*[:=]\s*\"?)([^\s,&}\"]+)"
)


def mask_phone_text(value):
    """手机号只保留前 3 后 4；用于报告、候选和异常输出的二次脱敏。"""
    return _PHONE_PY_PATTERN.sub(
        lambda m: m.group(1)[:3] + "****" + m.group(1)[-4:],
        str(value or ""),
    )


def sanitize_log_text(value, limit=4000):
    """日志样本白名单字段的二次脱敏；不完整复制请求体、响应或凭证。"""
    text = mask_phone_text(value)
    text = _JWT_PATTERN.sub("***JWT***", text)
    text = _BEARER_PATTERN.sub(r"\1***", text)
    text = _SECRET_KV_PATTERN.sub(r"\1\2***", text)
    if limit is not None and limit > 0:
        return text[:limit]
    return text


def sanitize_nested(obj, limit=4000):
    """递归脱敏嵌套 dict / list 中的字符串字段。"""
    if isinstance(obj, dict):
        return {k: sanitize_nested(v, limit=limit) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize_nested(v, limit=limit) for v in obj]
    if isinstance(obj, str):
        return sanitize_log_text(obj, limit=limit)
    return obj
