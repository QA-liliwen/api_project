# -*- coding: utf-8 -*-
"""巡检插件基类、注册表、通用证据包构造与稳定指纹工具。"""
from datetime import datetime, timedelta
import hashlib
import json
import re
from urllib.parse import urlparse

from ..log_sanitize import mask_phone_text, sanitize_log_text

DEFAULT_PROD_GATEWAY = "https://api1.lingshi.com"

# 公共 SLS SQL 片段（与原 log-defect-analyzer/run.py 口径一致）
API_PATH_SQL = "regexp_replace(RequestUrl, '=[^&]*', '=*')"
API_URL_FILTER_SQL = (
    "RequestUrl IS NOT NULL AND RequestUrl != '' AND RequestUrl != 'null' "
    "AND RequestUrl NOT LIKE '%api/Health/check%'"
)
TOKEN_VALID_SQL = "Token IS NOT NULL AND Token != '' AND Token != 'null'"
TOKEN_FINGERPRINT_SQL = "lower(to_hex(sha256(to_utf8(Token))))"

ANALYZER_REGISTRY = {}


def register_analyzer(cls):
    """类装饰器：将 Analyzer 子类按 scope_type 注册到全局注册表。"""
    key = getattr(cls, "scope_type", "")
    if not key:
        raise ValueError(f"{cls.__name__} 缺少 scope_type")
    ANALYZER_REGISTRY[key] = cls
    return cls


def get_analyzer(scope_type):
    cls = ANALYZER_REGISTRY.get(scope_type)
    return cls() if cls else None


def list_scope_registry():
    """返回按 sort 排序的巡检类型元数据（供前端二级菜单与业务配置弹窗动态渲染）。"""
    items = [
        {
            "scope_type": cls.scope_type,
            "label": cls.label,
            "code_prefix": cls.code_prefix,
            "description": cls.description,
            "default_window_days": cls.default_window_days,
            "sort": cls.sort,
        }
        for cls in ANALYZER_REGISTRY.values()
    ]
    return sorted(items, key=lambda x: (x["sort"], x["scope_type"]))


def make_fingerprint(scope_type, *parts):
    """生成稳定去重指纹（跨周识别已忽略或已提单仍在复现的候选）。"""
    normalized = "|".join(str(p or "").strip().lower() for p in parts)
    raw = f"{scope_type}|{normalized}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]
    return f"{scope_type}:{digest}"


def api_parts(url):
    """从接口 URL 提取 env（/qbank/{env}/）与末两段接口路径。"""
    text = str(url or "")
    match = re.search(r"/qbank/([^/?#]+)/", text)
    env = match.group(1) if match else "unknown"
    parts = [p for p in urlparse(text).path.split("/") if p]
    return env, "/".join(parts[-2:]) or "unknown"


def fmt_seconds(ms_value):
    try:
        return f"{float(ms_value) / 1000:.1f}秒"
    except (TypeError, ValueError):
        return "未知"


def infer_topic(row, url=""):
    if row.get("topic"):
        return str(row["topic"])
    env, _ = api_parts(url or row.get("clean_path") or row.get("api_url") or "")
    if env != "unknown":
        return f"{env}_exam"
    return ""


def _evidence_window(window_start, window_end, sample_time=""):
    if sample_time:
        try:
            point = datetime.fromisoformat(str(sample_time).replace("Z", "+00:00"))
            return (
                (point - timedelta(minutes=5)).isoformat(timespec="seconds"),
                (point + timedelta(minutes=5)).isoformat(timespec="seconds"),
            )
        except ValueError:
            pass
    s = window_start.isoformat(timespec="seconds") if isinstance(window_start, datetime) else str(window_start or "")
    e = window_end.isoformat(timespec="seconds") if isinstance(window_end, datetime) else str(window_end or "")
    return s, e


def make_log_evidence(sls_client, row, kind, window_start, window_end, note=""):
    """生成可直接去 SLS 复核的结构化证据包；查询语句与摘录均不含原始手机号或 Token。"""
    url = row.get("clean_path") or row.get("api_url") or ""
    topic = infer_topic(row, url)
    trace = str(row.get("sample_trace_id") or row.get("slowest_trace_id") or "")
    sample_time = str(row.get("sample_time") or row.get("slowest_time") or row.get("last_seen") or "")

    if kind == "phone_security":
        # 手机号扫描的代表 trace 来自整个扫描窗口，保留完整窗口以便复核
        q_start = window_start.isoformat(timespec="seconds") if isinstance(window_start, datetime) else str(window_start or "")
        q_end = window_end.isoformat(timespec="seconds") if isinstance(window_end, datetime) else str(window_end or "")
    else:
        q_start, q_end = _evidence_window(window_start, window_end, sample_time)

    search = (
        "level:ERROR"
        if kind == "error"
        else ('"/exam/exercises/reportOpenError"' if kind == "open_error" else "")
    )
    if topic:
        search = (search + " and " if search else "") + f"__topic__:{topic}"
    if not search:
        search = "*"

    fallback = ""
    if kind == "open_error":
        qid = str(row.get("sample_question_id") or "").replace("'", "''")
        extra = f" AND json_extract_scalar(RequestBody, '$[0].items[0].questionId') = '{qid}'" if qid else ""
        fallback = (
            search
            + " | SELECT __topic__, RequestUrl, RequestBody, traceId FROM log "
            "WHERE RequestUrl LIKE '%/exam/exercises/reportOpenError%' "
            "AND RequestBody IS NOT NULL AND RequestBody != '' AND RequestBody != 'null'"
            + extra
            + " ORDER BY __time__ DESC LIMIT 20"
        )
    elif kind == "token_surge" and row.get("token_fp"):
        fp = str(row["token_fp"]).lower()
        ev_start = int(datetime.fromisoformat(row["start"]).timestamp())
        ev_end = int(datetime.fromisoformat(row["end"]).timestamp())
        fallback = (
            search
            + f" | set session mode=scan; SELECT RequestUrl, traceId, Duration FROM log WHERE {TOKEN_VALID_SQL}"
            + f" AND {TOKEN_FINGERPRINT_SQL} = '{fp}'"
            + f" AND __time__ >= {ev_start} AND __time__ < {ev_end}"
            + " ORDER BY __time__ DESC LIMIT 20"
        )
    elif url:
        path = sanitize_log_text(url, 1000).replace("'", "''")
        order = "Duration DESC" if kind == "timeout" else "__time__ DESC"
        fallback = (
            search
            + " | SELECT RequestUrl, message, traceId, Duration FROM log "
            f"WHERE {API_PATH_SQL} = '{path}' ORDER BY {order} LIMIT 20"
        )

    query = (f"__topic__:{topic} and traceId:{trace}" if topic else f"traceId:{trace}") if trace else fallback

    excerpts = []
    if kind == "error":
        if row.get("sample_message"):
            excerpts.append("message：" + sanitize_log_text(row["sample_message"], 1200))
        if row.get("location"):
            excerpts.append("location：" + sanitize_log_text(row["location"], 300))
        if row.get("sample_throwable"):
            excerpts.append("throwable：" + sanitize_log_text(row["sample_throwable"], 4000))
    elif kind == "timeout" and row.get("max_time") is not None:
        excerpts.append(f"最大耗时：{row.get('max_time', '?')} ms（最慢请求样本）")
    elif kind == "open_error":
        if row.get("err_type"):
            excerpts.append("errorType：" + sanitize_log_text(row["err_type"], 120))
        if row.get("platform"):
            excerpts.append("platform：" + sanitize_log_text(row["platform"], 60))
        if row.get("sample_question_id"):
            excerpts.append("示例 questionId：" + str(row["sample_question_id"]))
        if row.get("sample_raw_msg") or row.get("err_msg"):
            excerpts.append("errorMessage：" + sanitize_log_text(row.get("sample_raw_msg") or row.get("err_msg"), 500))
        if row.get("cnt") is not None:
            excerpts.append(f"上报次数：{row.get('cnt', 0)} ｜ 影响题目数（近似）：{row.get('question_cnt', 0)}")
    elif kind == "phone_security" and row.get("sample_masked"):
        excerpts.append("手机号脱敏样例：" + mask_phone_text(row["sample_masked"]))
    elif kind == "token_surge":
        excerpts.append(f"Token 指纹：{row.get('token_fingerprint', '')}（原始 Token 未保存）")
        excerpts.append(
            f"峰值：{row.get('peak_count', 0)} 次/小时；基线：{row.get('baseline_median', 0)}；"
            f"检测阈值：{row.get('threshold', 0)}"
        )
        if row.get("new_or_low_baseline"):
            excerpts.append("该 Token 属于新出现或低基线，需结合业务流量人工复核")

    labels = {
        "error": "接口 Top 错误族代表日志",
        "timeout": "最慢请求日志",
        "open_error": "习题打开异常上报代表日志",
        "phone_security": "手机号命中日志",
        "token_surge": "Token 激增峰值请求日志",
    }
    default_notes = {
        "error": "样本只代表该接口主要错误族，不代表全部错误",
        "open_error": "该日志为客户端主动上报（非 level:ERROR），可用 traceId 和推荐时间窗在 SLS 复核完整 RequestBody",
        "phone_security": "代表 traceId 来自整个安全扫描窗口，请保留完整窗口复核",
        "token_surge": "traceId 指向峰值时段请求；原始 Token 只在有权限的 SLS 原始日志中复核",
    }
    return {
        "project": getattr(sls_client, "project", ""),
        "logstore": getattr(sls_client, "logstore", ""),
        "sample_type": labels.get(kind, "日志样本"),
        "topic": topic,
        "api_url": sanitize_log_text(url, 1000),
        "sample_time": sample_time,
        "trace_id": trace,
        "query_start": q_start,
        "query_end": q_end,
        "query": sanitize_log_text(query, 3000),
        "fallback_query": sanitize_log_text(fallback, 3000),
        "excerpt": sanitize_log_text("\n".join(excerpts), 5000),
        "error_family_cnt": row.get("error_family_cnt"),
        "note": note or default_notes.get(kind, "可用 traceId 和推荐时间窗在 SLS 复核原始日志"),
    }


def _shell_quote(value):
    return "'" + str(value).replace("'", "'\"'\"'") + "'"


def _normalize_curl_url(raw_url="", uri=""):
    """将内网服务地址（如 https://exam-jh-service/qbank/...）转为对外网关 URL 并脱敏。"""
    raw_url = str(raw_url or "").strip()
    uri = str(uri or "").strip()
    parsed = urlparse(raw_url) if raw_url else None
    path = uri or (parsed.path if parsed else "")
    query = parsed.query if parsed else ""
    if not path:
        return ""
    if not path.startswith("/"):
        path = "/" + path
    host = (parsed.netloc if parsed else "") or ""
    if not host or "." not in host:
        base = DEFAULT_PROD_GATEWAY
    else:
        scheme = parsed.scheme if (parsed and parsed.scheme in ("http", "https")) else "https"
        base = f"{scheme}://{host}"
    full = f"{base}{path}"
    if query:
        full += f"?{query}"
    return sanitize_log_text(full, 1200)


def _unwrap_aop_request_body(raw_body):
    """解析 Spring LogAop 序列化的 RequestBody，单对象数组 [{...}] 自动解包为 {...}。"""
    text = str(raw_body or "").strip()
    if not text or text.lower() == "null":
        return None, None
    safe = sanitize_log_text(text, 3000)
    try:
        parsed = json.loads(safe)
    except ValueError:
        return safe, None
    if isinstance(parsed, list):
        if len(parsed) == 1 and isinstance(parsed[0], (dict, list)):
            return json.dumps(parsed[0], ensure_ascii=False), None
        return None, safe
    if isinstance(parsed, dict):
        return json.dumps(parsed, ensure_ascii=False), None
    return None, safe


def build_sample_curl(raw_log, fallback_url=""):
    """基于单条 SLS 原始日志构造脱敏后的复现 cURL（不含真实 Token 与明文手机号）。"""
    log = raw_log if isinstance(raw_log, dict) else {}
    url = _normalize_curl_url(log.get("RequestUrl") or fallback_url, log.get("URI") or "")
    if not url:
        return ""

    body_json, body_note = _unwrap_aop_request_body(log.get("RequestBody"))
    method = str(log.get("HttpMethod") or "").strip().upper()
    if not method:
        method = "POST" if body_json else "GET"

    headers = []
    content_type = str(log.get("ContentType") or "").strip()
    if content_type:
        headers.append(("Content-Type", sanitize_log_text(content_type, 200)))
    elif method in ("POST", "PUT", "PATCH") and body_json:
        headers.append(("Content-Type", "application/json"))

    inst_id = str(log.get("InstId") or "").strip()
    if inst_id and inst_id.lower() != "null":
        headers.append(("instid", inst_id))
    server_id = str(log.get("ServerId") or "").strip()
    if server_id and server_id.lower() != "null":
        headers.append(("serverid", server_id))
    headers.append(("token", "<TOKEN>"))

    user_agent = str(log.get("UserAgent") or "").strip()
    if user_agent and user_agent.lower() != "null":
        headers.append(("User-Agent", sanitize_log_text(user_agent, 300)))

    lines = [f"curl -X {method} {_shell_quote(url)}"]
    for hk, hv in headers:
        lines.append(f"  -H {_shell_quote(f'{hk}: {hv}')}")

    comment = ""
    if method == "GET":
        if body_note:
            comment = f"# 日志入参值（GET 参数名需按接口定义补充）：{body_note}"
        elif body_json:
            comment = f"# 日志入参值（GET 参数名需按接口定义补充）：{body_json}"
    else:
        if body_json:
            lines.append(f"  --data-raw {_shell_quote(body_json)}")
        elif body_note:
            comment = f"# 日志入参值：{body_note}"
        elif log:
            comment = "# 该条日志未记录 RequestBody"

    curl_cmd = " \\\n".join(lines)
    if comment:
        return f"{curl_cmd}\n{comment}"
    return curl_cmd


class BaseAnalyzer:
    """所有巡检类型插件的抽象基类。"""

    scope_type = ""
    label = ""
    code_prefix = "X"
    description = ""
    default_window_days = 7
    sort = 100

    def analyze(self, sls_client, business, window_start, window_end, scope_clause, params):
        raise NotImplementedError

    def _result(self, status, completed, elapsed_s, candidates=None, overview=None, error=None, meta=None):
        return {
            "scope_type": self.scope_type,
            "label": self.label,
            "status": status,
            "completed": bool(completed),
            "elapsed_s": round(float(elapsed_s), 2),
            "error": sanitize_log_text(error, 900) if error else None,
            "overview": overview or {},
            "candidates": candidates or [],
            "meta": meta or {},
        }
