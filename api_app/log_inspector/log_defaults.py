# -*- coding: utf-8 -*-
"""日志巡检业务默认配置常量（集中维护在后端代码，不写死在 models.py）。"""

DEFAULT_SLS_ENDPOINT = "cn-hangzhou.log.aliyuncs.com"

DEFAULT_TOPIC_EXCLUDE_PREFIXES = ["vs2_", "vs5_", "vs6_", "vs7_", "xs_"]

DEFAULT_ENABLED_SCOPES = [
    "error",
    "timeout",
    "open_error",
    "phone_security",
    "token_surge",
]

DEFAULT_ANALYSIS_PARAMS = {
    "window_days": 7,
    "timeout_seconds": 60,
    "security_phone_days": 1,
    "security_token_days": 1,
    "security_token_candidate_min": 200,
    "security_token_candidate_limit": 500,
}

DEFAULT_SUBJECTS = [
    {"key": "all", "label": "全学科", "envs": []},
    {"key": "english", "label": "英语", "envs": ["ws", "gs", "ts"]},
    {"key": "chinese", "label": "中文阅读", "envs": ["zs"]},
    {"key": "physics", "label": "物理", "envs": ["ef"]},
    {"key": "math", "label": "数学思维", "envs": ["ms"]},
    {"key": "chemistry", "label": "化学", "envs": ["jf"]},
]

# TAPD 提单下拉选项（测试人员同时决定 te、reporter 及对应 Bearer Token；处理人决定 current_owner）
DEFAULT_TAPD_TESTERS = [
    {"name": "吴燕", "token_env": "TAPD_BEARER_TOKEN"},
    {"name": "李力文", "token_env": "TAPD_BEARER_TOKEN_LILIWEN"},
]

DEFAULT_TAPD_OWNERS = [
    "宛超",
]


def resolve_subject(subject_key=""):
    key = str(subject_key or "all").strip().lower()
    for item in DEFAULT_SUBJECTS:
        if item["key"] == key or item["label"] == subject_key:
            return {"key": item["key"], "label": item["label"], "envs": list(item["envs"])}
    return {"key": "all", "label": "全学科", "envs": []}


def get_business_topic_exclude_prefixes(business):
    return list(business.topic_exclude_prefixes) if business.topic_exclude_prefixes else list(DEFAULT_TOPIC_EXCLUDE_PREFIXES)


def get_business_enabled_scopes(business):
    return list(business.enabled_scopes) if business.enabled_scopes else list(DEFAULT_ENABLED_SCOPES)


def get_business_analysis_params(business):
    merged = dict(DEFAULT_ANALYSIS_PARAMS)
    if isinstance(business.analysis_params, dict):
        merged.update(business.analysis_params)
    return merged
