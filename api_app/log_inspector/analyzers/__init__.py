# -*- coding: utf-8 -*-
"""日志巡检分析器插件包：导入即自动注册全部 5 个内置巡检类型。

模块清单：
- analyzer_base.py           : 分析器基类、注册表、稳定指纹、log_evidence 与 cURL 构造
- analyzer_error_api.py      : 报错接口 Top 10（error）
- analyzer_timeout_api.py    : 超时接口 Top 10（timeout）
- analyzer_open_error.py     : 习题打开异常上报（open_error）
- analyzer_phone_security.py : 日志明文手机号扫描（phone_security）
- analyzer_token_surge.py    : 单 Token 请求激增检测（token_surge）
"""
from .analyzer_base import ANALYZER_REGISTRY, BaseAnalyzer, get_analyzer, list_scope_registry, make_fingerprint, make_log_evidence

# 导入各插件以触发 @register_analyzer 注册
from . import analyzer_error_api, analyzer_open_error, analyzer_phone_security, analyzer_timeout_api, analyzer_token_surge  # noqa: F401

__all__ = [
    "ANALYZER_REGISTRY",
    "BaseAnalyzer",
    "get_analyzer",
    "list_scope_registry",
    "make_fingerprint",
    "make_log_evidence",
]
