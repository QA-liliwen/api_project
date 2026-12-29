# -*- coding: utf-8 -*-
"""阿里云 SLS 通用客户端：直接复用 aliyun.log.LogClient，内置 power_sql + LIMIT 翻页 + 并发二分切片。"""
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime, timedelta
import os
from pathlib import Path
import re

from aliyun.log import GetLogsRequest, LogClient

from .log_defaults import DEFAULT_SLS_ENDPOINT, get_business_topic_exclude_prefixes
from .log_sanitize import sanitize_log_text

# 只从绝对 URL 或相对路径的首个 /qbank/{env}/ 提取，排除域名、查询参数和相似 env 的误命中
ENV_PATH_PATTERN = r"^(?:https?://[^/?#]+)?/qbank/([^/?#]+)/"

_LIMIT_TAIL_RE = re.compile(r"\bLIMIT\s+(\d+)\s*$", re.IGNORECASE)


def _read_env_credential(env_name, env_file=None):
    """优先从环境变量读取凭证；依次回退 LOG_INSPECTOR_ENV_FILE / QBOT_ENV_FILE / 项目根目录 .env。"""
    value = os.environ.get(env_name, "").strip()
    if value:
        return value
    candidates = []
    if env_file:
        candidates.append(Path(env_file))
    for key in ("LOG_INSPECTOR_ENV_FILE", "QBOT_ENV_FILE"):
        p = os.environ.get(key, "").strip()
        if p:
            candidates.append(Path(p))
    # 回退到 Django 项目根目录的 .env
    candidates.append(Path(__file__).resolve().parents[2] / ".env")

    for path in candidates:
        try:
            if not path.is_file():
                continue
            for line in path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#") or "=" not in stripped:
                    continue
                k, v = stripped.split("=", 1)
                if k.strip() == env_name:
                    val = v.strip().strip('"').strip("'")
                    if val:
                        return val
        except OSError:
            continue
    return ""


def _parse_dt(value):
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def _to_unix(value):
    return int(_parse_dt(value).timestamp())


def _normalize_prefixes(prefixes):
    return [str(p).strip().rstrip("_") for p in (prefixes or []) if str(p).strip()]


def build_prod_clause(topic_exclude_prefixes=None, topic_include_prefixes=None):
    """拼装生产 topic 过滤 SQL WHERE 片段：黑名单 NOT regexp_like AND 白名单 regexp_like。"""
    ex = _normalize_prefixes(topic_exclude_prefixes)
    inc = _normalize_prefixes(topic_include_prefixes)
    parts = []
    if ex:
        parts.append("NOT regexp_like(coalesce(__topic__, ''), '^(" + "|".join(p + "_" for p in ex) + ")')")
    if inc:
        parts.append("regexp_like(coalesce(__topic__, ''), '^(" + "|".join(p + "_" for p in inc) + ")')")
    return " AND ".join(parts)


def build_subject_clause(subject_envs=None):
    """拼装 URL /qbank/{env}/ 精确范围过滤 SQL WHERE 片段。"""
    envs = [str(e).strip() for e in (subject_envs or []) if str(e).strip()]
    if not envs:
        return ""
    for env in envs:
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", env):
            raise ValueError(f"非法的 subject_env 标识：{env}")
    values = ", ".join(repr(e) for e in dict.fromkeys(envs))
    return f"regexp_extract(coalesce(RequestUrl, ''), '{ENV_PATH_PATTERN}', 1) IN ({values})"


def build_scope_clause(business, subject_envs=None):
    """统一拼装业务的 SQL WHERE 范围过滤子句（topic 黑白名单 + subject_envs）。"""
    exclude_prefixes = get_business_topic_exclude_prefixes(business)
    include_prefixes = getattr(business, "topic_include_prefixes", None) or []
    envs = subject_envs if subject_envs is not None else (getattr(business, "subject_envs", None) or [])
    parts = [
        build_prod_clause(exclude_prefixes, include_prefixes),
        build_subject_clause(envs),
    ]
    return " AND ".join(p for p in parts if p) or "1 = 1"


def merge_search_filter(search="*", extra_topic_filter=""):
    """将业务附加的 SLS 索引检索子句（extra_topic_filter）并入检索部分。"""
    base = (search or "*").strip() or "*"
    raw_tf = (extra_topic_filter or "").strip()
    if not raw_tf:
        return base
    normalized = re.sub(r"\bNOT\b", "not", raw_tf)
    return f"({base}) and ({normalized})"


def _rewrite_paged_sql(sql, offset, page_size):
    """SLS 分析型 SQL 不支持 offset 参数翻页，改写为 LIMIT offset, page_size。"""
    match = _LIMIT_TAIL_RE.search(sql)
    if match:
        return f"{sql[:match.start()]}LIMIT {offset}, {page_size}"
    return f"{sql} LIMIT {offset}, {page_size}"


class SLSClient:
    """阿里云 SLS 查询服务封装，支持 power_sql 自动翻页与并发二分切片。"""

    def __init__(
        self,
        endpoint="",
        project="",
        logstore="",
        extra_topic_filter="",
        access_key_id=None,
        access_key_secret=None,
        client=None,
    ):
        self.endpoint = (endpoint or DEFAULT_SLS_ENDPOINT).strip()
        self.project = (project or "").strip()
        self.logstore = (logstore or "").strip()
        self.extra_topic_filter = (extra_topic_filter or "").strip()

        if not self.project or not self.logstore:
            raise ValueError("SLS project 和 logstore 不能为空")

        if client is not None:
            self._client = client
        else:
            ak = (access_key_id or _read_env_credential("ALIYUN_AK_ID")).strip()
            sk = (access_key_secret or _read_env_credential("ALIYUN_AK_SECRET")).strip()
            if not ak or not sk:
                raise RuntimeError(
                    "SLS 凭证未设置：请配置环境变量 ALIYUN_AK_ID 和 ALIYUN_AK_SECRET"
                )
            self._client = LogClient(self.endpoint, ak, sk)

    @classmethod
    def from_business(cls, business, client=None):
        """从 DB_LogBusiness 实例构造 SLSClient。"""
        return cls(
            endpoint=business.sls_endpoint or DEFAULT_SLS_ENDPOINT,
            project=business.sls_project,
            logstore=business.sls_logstore,
            extra_topic_filter=business.extra_topic_filter or "",
            client=client,
        )

    def query_sql(self, start, end, sql, search="*", limit=200, page_size=100, power_sql=True):
        """执行分析型 SQL（search | SELECT ...），自动翻页到 limit。

        返回：{query, rows, completed, error}
        """
        t0 = _to_unix(start)
        t1 = _to_unix(end)
        merged_search = merge_search_filter(search, self.extra_topic_filter)
        full_query = f"{merged_search} | {sql}"

        m = _LIMIT_TAIL_RE.search(sql)
        target_limit = min(int(limit), int(m.group(1))) if m else int(limit)
        if target_limit <= 0:
            return {"query": full_query, "rows": [], "completed": True, "error": None}

        rows = []
        offset = 0
        completed = True
        error = None

        while len(rows) < target_limit:
            batch_size = min(int(page_size), target_limit - len(rows))
            paged_query = f"{merged_search} | {_rewrite_paged_sql(sql, offset, batch_size)}"
            try:
                req = GetLogsRequest(
                    self.project,
                    self.logstore,
                    t0,
                    t1,
                    query=paged_query,
                    line=batch_size,
                    offset=0,
                    reverse=False,
                    power_sql=power_sql,
                )
                resp = self._client.get_logs(req)
            except Exception as exc:
                error = sanitize_log_text(str(exc) or type(exc).__name__, 600)
                completed = False
                break

            page_logs = resp.get_logs() or []
            completed = completed and bool(resp.is_completed())
            rows.extend(item.get_contents() for item in page_logs)
            if len(page_logs) < batch_size:
                break
            offset += batch_size

        return {
            "query": full_query,
            "rows": rows[:target_limit],
            "completed": completed and error is None,
            "error": error,
        }

    def query_sliced(
        self,
        start,
        end,
        sql,
        search="*",
        limit=500,
        min_slice_s=300,
        max_slice_s=None,
        max_workers=1,
        power_sql=True,
        check_truncated=False,
        align_to_hour=False,
        page_size=100,
    ):
        """通用自适应二分切片查询：遇 SLS 未扫完全量时对半切分重试，支持可选线程池并发（无死锁）。

        返回：{query, rows, completed, slices, partial_slices, truncated, failed_ranges, error}
        """
        start_dt = _parse_dt(start)
        end_dt = _parse_dt(end)
        merged_search = merge_search_filter(search, self.extra_topic_filter)
        full_query = f"{merged_search} | {sql}"

        if end_dt <= start_dt:
            return {
                "query": full_query,
                "rows": [],
                "completed": True,
                "slices": 0,
                "partial_slices": 0,
                "truncated": False,
                "failed_ranges": [],
                "error": None,
            }

        # 初始时间段切分（如 token_surge 按小时 max_slice_s=3600 预切，可选对齐整点避免切碎 clock hour）
        initial_segments = []
        if max_slice_s and max_slice_s > 0:
            cursor = start_dt
            if align_to_hour and max_slice_s == 3600:
                next_hour = cursor.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
                if cursor < next_hour < end_dt:
                    initial_segments.append((cursor, next_hour))
                    cursor = next_hour
            while cursor < end_dt:
                seg_end = min(end_dt, cursor + timedelta(seconds=max_slice_s))
                initial_segments.append((cursor, seg_end))
                cursor = seg_end
        else:
            initial_segments.append((start_dt, end_dt))

        rows = []
        errors = []
        failed_ranges = []
        slices = 0
        partial_slices = 0
        truncated = False

        def _handle_result(a_dt, b_dt, res, submit_fn):
            nonlocal slices, partial_slices, truncated
            slices += 1
            complete = bool(res.get("completed")) and not res.get("error")
            span = (b_dt - a_dt).total_seconds()
            if not complete and not res.get("error") and span > min_slice_s:
                mid_dt = a_dt + timedelta(seconds=span / 2)
                if mid_dt > a_dt and mid_dt < b_dt:
                    submit_fn(a_dt, mid_dt)
                    submit_fn(mid_dt, b_dt)
                    return
            if not complete:
                partial_slices += 1
                failed_ranges.append({
                    "start": a_dt.isoformat(timespec="seconds"),
                    "end": b_dt.isoformat(timespec="seconds"),
                })
            if res.get("error"):
                errors.append(sanitize_log_text(res["error"], 300))
            res_rows = res.get("rows") or []
            if len(res_rows) >= int(limit):
                truncated = True
            rows.extend(res_rows)

        workers = max(1, int(max_workers or 1))
        if workers == 1:
            queue = list(initial_segments)
            while queue:
                a_dt, b_dt = queue.pop(0)
                res = self.query_sql(a_dt, b_dt, sql, search=search, limit=limit, page_size=page_size, power_sql=power_sql)
                _handle_result(a_dt, b_dt, res, lambda x, y: queue.append((x, y)))
        else:
            with ThreadPoolExecutor(max_workers=workers) as executor:
                pending = {}

                def _submit(a_dt, b_dt):
                    fut = executor.submit(
                        self.query_sql, a_dt, b_dt, sql, search, limit, page_size, power_sql
                    )
                    pending[fut] = (a_dt, b_dt)

                for seg_a, seg_b in initial_segments:
                    _submit(seg_a, seg_b)

                while pending:
                    done, _ = wait(pending.keys(), return_when=FIRST_COMPLETED)
                    for fut in done:
                        a_dt, b_dt = pending.pop(fut)
                        try:
                            res = fut.result()
                        except Exception as exc:
                            res = {
                                "rows": [],
                                "completed": False,
                                "error": sanitize_log_text(str(exc) or type(exc).__name__, 300),
                            }
                        _handle_result(a_dt, b_dt, res, _submit)

        unique_errors = list(dict.fromkeys(errors))
        return {
            "query": full_query,
            "rows": rows,
            "completed": partial_slices == 0 and (not truncated if check_truncated else True),
            "slices": slices,
            "partial_slices": partial_slices,
            "truncated": truncated,
            "failed_ranges": failed_ranges,
            "error": "；".join(unique_errors)[:900] or None,
        }

    def fetch_raw_logs_by_traces(self, start_time, end_time, trace_ids, line=100):
        """按 traceId 批量拉取原始 SLS 日志（含 HttpMethod/URI/RequestBody 等未建统计索引字段）。"""
        unique_ids = list(dict.fromkeys(str(t).strip() for t in (trace_ids or []) if str(t).strip()))
        if not unique_ids:
            return {}
        from_ts = _to_unix(start_time)
        to_ts = _to_unix(end_time)
        if to_ts <= from_ts:
            to_ts = from_ts + 600
        query = " OR ".join(f'traceId:"{tid.replace(chr(34), "")}"' for tid in unique_ids)
        req = GetLogsRequest(
            self.project,
            self.logstore,
            from_ts,
            to_ts,
            query=query,
            line=int(line),
        )
        resp = self._client.get_logs(req)
        logs = resp.get_logs() or []
        by_trace = {}
        for lg in logs:
            contents = lg.get_contents() or {}
            tid = str(contents.get("traceId") or "").strip()
            if not tid:
                continue
            prev = by_trace.get(tid)
            has_url = bool(contents.get("RequestUrl") or contents.get("URI"))
            has_body = bool(contents.get("RequestBody") and str(contents.get("RequestBody")).lower() != "null")
            if prev is None:
                by_trace[tid] = contents
                continue
            prev_url = bool(prev.get("RequestUrl") or prev.get("URI"))
            prev_body = bool(prev.get("RequestBody") and str(prev.get("RequestBody")).lower() != "null")
            if (has_url and not prev_url) or (has_url and has_body and not prev_body):
                by_trace[tid] = contents
        return by_trace
