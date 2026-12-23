# -*- coding: utf-8 -*-
"""巡检插件包：导入即自动注册全部 5 个内置巡检类型。"""
from .base import ANALYZER_REGISTRY, BaseAnalyzer, get_analyzer, list_scope_registry, make_fingerprint, make_log_evidence

# 导入各插件以触发 @register_analyzer 注册
from . import error_api, open_error, phone_security, timeout_api, token_surge  # noqa: F401

__all__ = [
    "ANALYZER_REGISTRY",
    "BaseAnalyzer",
    "get_analyzer",
    "list_scope_registry",
    "make_fingerprint",
    "make_log_evidence",
]
