# -*- coding: utf-8 -*-
"""2. 超时接口 Top 10 插件（timeout，默认 7 天，阈值默认 60s，含 p50/p90/max_time）。"""
import math
import time

from ..log_sanitize import sanitize_log_text
from .analyzer_base import (
    API_PATH_SQL,
    API_URL_FILTER_SQL,
    BaseAnalyzer,
    api_parts,
    fmt_seconds,
    make_fingerprint,
    make_log_evidence,
    register_analyzer,
)

DISPLAY_LIMIT = 10


def resolve_timeout_seconds(params):
    val = float((params or {}).get("timeout_seconds", 60))
    if not math.isfinite(val) or val <= 0 or not math.isfinite(val * 1000):
        raise ValueError(f"超时阈值必须是大于 0 的有限秒数，当前：{val:g}")
    return val


def build_timeout_sql(scope_clause, threshold_ms):
    over = f"Duration > {threshold_ms:.15g}"
    return (
        f"SELECT {API_PATH_SQL} AS clean_path, "
        f"count_if({over}) AS timeout_cnt, count(*) AS total, "
        f"round(count_if({over}) * 100.0 / count(*), 2) AS timeout_rate, "
        "approx_percentile(Duration, 0.5) AS p50, approx_percentile(Duration, 0.9) AS p90, "
        "max(Duration) AS max_time, max_by(traceId, Duration) AS slowest_trace_id, "
        "max_by(__topic__, Duration) AS topic, from_unixtime(max_by(__time__, Duration)) AS slowest_time, "
        f"from_unixtime(min(if({over}, __time__))) AS first_timeout, "
        f"from_unixtime(max(if({over}, __time__))) AS last_timeout "
        f"FROM log WHERE Duration > 0 AND {API_URL_FILTER_SQL} AND {scope_clause} "
        f"GROUP BY clean_path HAVING count_if({over}) > 0 ORDER BY timeout_cnt DESC LIMIT 200"
    )


@register_analyzer
class TimeoutApiAnalyzer(BaseAnalyzer):
    scope_type = "timeout"
    label = "超时 Bug"
    code_prefix = "T"
    description = "按接口聚合单次耗时超过阈值的超时请求 Top 10（含 p50/p90/最大耗时）"
    default_window_days = 7
    sort = 20

    def analyze(self, sls_client, business, window_start, window_end, scope_clause, params):
        began = time.monotonic()
        threshold_s = resolve_timeout_seconds(params)
        sql = build_timeout_sql(scope_clause, threshold_s * 1000.0)
        try:
            res = sls_client.query_sql(window_start, window_end, sql, search="*", limit=200)
            rows = res.get("rows") or []
            error = res.get("error")
            completed = bool(res.get("completed")) and not error
        except Exception as exc:
            return self._result(
                status="error",
                completed=False,
                elapsed_s=time.monotonic() - began,
                error=str(exc) or type(exc).__name__,
            )

        prefix = str(business.code).upper()
        candidates = []
        for idx, row in enumerate(rows[:DISPLAY_LIMIT], 1):
            url = sanitize_log_text(row.get("clean_path") or "", 1000)
            env, api = api_parts(url)
            count = int(float(row.get("timeout_cnt") or 0))
            total = int(float(row.get("total") or 0))
            max_time = float(row.get("max_time") or 0)
            rate = float(row.get("timeout_rate") or 0)
            evidence = make_log_evidence(sls_client, row, "timeout", window_start, window_end)
            candidates.append({
                "scope_type": self.scope_type,
                "fingerprint": make_fingerprint(self.scope_type, url),
                "candidate_code": f"{prefix}-{self.code_prefix}{idx:02d}",
                "priority": "P1" if max_time >= 300000 or rate >= 10 else "P2",
                "title": f"[日志巡检-超时][{env} {api}] {count}次超过{threshold_s:g}秒",
                "module_name": f"{business.code}-performance",
                "environment": f"生产 {env}（{business.name}）",
                "account": "",
                "problem": (
                    f"{business.name}范围接口总调用 {total} 次，超过 {threshold_s:g} 秒 {count} 次，"
                    f"超时率 {rate}%；p50={fmt_seconds(row.get('p50'))}，"
                    f"p90={fmt_seconds(row.get('p90'))}，最大 {fmt_seconds(max_time)}。"
                    "提单前需下钻最慢 trace 确认阻塞点。"
                ),
                "expected": "接口在合理时间内返回，下游调用具备超时、取消和降级机制",
                "actual": f"{count} 次超过 {threshold_s:g} 秒，最大 {fmt_seconds(max_time)}",
                "code_location": f"待下钻定位耗时调用链（{api}）",
                "log_samples": evidence.get("excerpt") or "",
                "code_paths": "",
                "log_evidence": evidence,
            })

        status = "ok" if completed else ("error" if error and not rows else "partial")
        return self._result(
            status=status,
            completed=completed,
            elapsed_s=time.monotonic() - began,
            candidates=candidates,
            overview={
                "threshold_seconds": threshold_s,
                "total_timeout_interfaces": len(rows),
                "top_timeout_sum": sum(int(float(r.get("timeout_cnt") or 0)) for r in rows[:DISPLAY_LIMIT]),
            },
            error=error,
        )
