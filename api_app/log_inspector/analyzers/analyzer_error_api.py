# -*- coding: utf-8 -*-
"""1. 报错接口 Top 10 插件（error，默认 7 天 + 批量回查 Top 错误族代表日志）。"""
import time

from ..log_sanitize import sanitize_log_text
from .analyzer_base import (
    API_PATH_SQL,
    API_URL_FILTER_SQL,
    BaseAnalyzer,
    api_parts,
    make_fingerprint,
    make_log_evidence,
    register_analyzer,
)

DISPLAY_LIMIT = 10


def build_error_api_sql(scope_clause, limit=DISPLAY_LIMIT):
    return (
        f"SELECT {API_PATH_SQL} AS clean_path, count(*) AS error_cnt "
        f"FROM log WHERE {API_URL_FILTER_SQL} AND {scope_clause} "
        f"GROUP BY clean_path ORDER BY error_cnt DESC, clean_path ASC LIMIT {int(limit)}"
    )


def build_error_evidence_sql(scope_clause, clean_paths):
    paths = ", ".join("'" + str(p).replace("'", "''") + "'" for p in clean_paths)
    return (
        f"SELECT {API_PATH_SQL} AS clean_path, max_by(__topic__, __time__) AS topic, message, "
        "count(*) AS error_family_cnt, max_by(location, __time__) AS location, "
        "substr(max_by(message, __time__), 1, 1200) AS sample_message, "
        "substr(max_by(throwable, __time__), 1, 4000) AS sample_throwable, "
        "max_by(traceId, __time__) AS sample_trace_id, from_unixtime(max(__time__)) AS sample_time "
        f"FROM log WHERE {scope_clause} AND {API_PATH_SQL} IN ({paths}) "
        "GROUP BY clean_path, message ORDER BY clean_path, error_family_cnt DESC LIMIT 200"
    )


@register_analyzer
class ErrorApiAnalyzer(BaseAnalyzer):
    scope_type = "error"
    label = "报错 Bug"
    code_prefix = "E"
    description = "按接口聚合 level:ERROR 日志 Top 10，并批量附带主要错误族代表样本"
    default_window_days = 7
    sort = 10

    def analyze(self, sls_client, business, window_start, window_end, scope_clause, params):
        began = time.monotonic()
        sql = build_error_api_sql(scope_clause, DISPLAY_LIMIT)
        try:
            res = sls_client.query_sql(window_start, window_end, sql, search="level:ERROR", limit=DISPLAY_LIMIT)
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

        query_elapsed = round(time.monotonic() - began, 2)
        evidence_status = "skipped"
        evidence_error = None
        evidence_elapsed = 0.0

        # 批量回查代表日志，避免逐接口 N+1；失败不改变主统计状态
        if rows:
            ev_began = time.monotonic()
            try:
                ev_sql = build_error_evidence_sql(scope_clause, [r.get("clean_path", "") for r in rows])
                ev_res = sls_client.query_sql(window_start, window_end, ev_sql, search="level:ERROR", limit=200)
                best = {}
                for sample in ev_res.get("rows") or []:
                    path = sample.get("clean_path") or ""
                    cnt = int(float(sample.get("error_family_cnt") or 0))
                    if path not in best or cnt > int(float(best[path].get("error_family_cnt") or 0)):
                        best[path] = sample
                for row in rows:
                    sample = best.get(row.get("clean_path") or "")
                    if not sample:
                        continue
                    row.update({
                        "topic": sample.get("topic") or "",
                        "error_family_cnt": int(float(sample.get("error_family_cnt") or 0)),
                        "location": sanitize_log_text(sample.get("location"), 300),
                        "sample_message": sanitize_log_text(sample.get("message") or sample.get("sample_message"), 1200),
                        "sample_throwable": sanitize_log_text(sample.get("sample_throwable"), 4000),
                        "sample_trace_id": str(sample.get("sample_trace_id") or ""),
                        "sample_time": str(sample.get("sample_time") or ""),
                    })
                evidence_error = ev_res.get("error")
                evidence_status = "ok" if ev_res.get("completed") and not evidence_error else "partial"
            except Exception as exc:
                evidence_status = "error"
                evidence_error = sanitize_log_text(str(exc) or type(exc).__name__, 300)
            evidence_elapsed = round(time.monotonic() - ev_began, 2)

        prefix = str(business.code).upper()
        candidates = []
        for idx, row in enumerate(rows[:DISPLAY_LIMIT], 1):
            url = sanitize_log_text(row.get("clean_path") or "", 1000)
            env, api = api_parts(url)
            count = int(float(row.get("error_cnt") or 0))
            evidence = make_log_evidence(sls_client, row, "error", window_start, window_end)
            candidates.append({
                "scope_type": self.scope_type,
                "fingerprint": make_fingerprint(self.scope_type, url),
                "candidate_code": f"{prefix}-{self.code_prefix}{idx:02d}",
                "priority": "P1" if count >= 20 else "P2",
                "title": f"[日志巡检-报错][{env} {api}] 接口ERROR {count}次",
                "module_name": business.code,
                "environment": f"生产 {env}（{business.name}）",
                "account": "",
                "problem": (
                    f"{business.name}范围接口在窗口内产生 ERROR 日志 {count} 条。"
                    "该候选由接口 Top 10 自动生成，提单前需结合主要错误族、堆栈和独立请求数复核。"
                ),
                "expected": "接口按业务预期正常执行，异常有明确提示和可追踪原因",
                "actual": f"接口 ERROR 日志 {count} 条",
                "code_location": row.get("location") or f"待下钻定位（{api}）",
                "log_samples": evidence.get("excerpt") or "",
                "code_paths": "",
                "log_evidence": evidence,
            })

        status = "ok" if completed else ("error" if error and not rows else "partial")
        total_errors = sum(int(float(r.get("error_cnt") or 0)) for r in rows)
        return self._result(
            status=status,
            completed=completed,
            elapsed_s=time.monotonic() - began,
            candidates=candidates,
            overview={"top_interface_count": len(rows), "top_error_sum": total_errors},
            error=error,
            meta={
                "query_elapsed_s": query_elapsed,
                "evidence_status": evidence_status,
                "evidence_elapsed_s": evidence_elapsed,
                "evidence_error": evidence_error,
            },
        )
