# -*- coding: utf-8 -*-
"""4. 手机号明文日志安全扫描插件（phone_security，默认最近 1 天，并发二分切片 + 二次脱敏）。"""
from datetime import datetime, timedelta
import time

from ..log_sanitize import PHONE_SLS_PATTERN, mask_phone_text
from .analyzer_base import (
    API_PATH_SQL,
    API_URL_FILTER_SQL,
    BaseAnalyzer,
    api_parts,
    make_fingerprint,
    make_log_evidence,
    register_analyzer,
)

DISPLAY_LIMIT = 5


def build_phone_scan_sql(scope_clause):
    p = PHONE_SLS_PATTERN
    text = "concat(coalesce(message, ''), ' ', coalesce(RequestBody, ''), ' ', coalesce(RequestUrl, ''))"
    hit = f"regexp_like({text}, '{p}')"
    phone = f"regexp_extract({text}, '{p}', 2)"
    masked = f"concat(substr({phone}, 1, 3), '****', substr({phone}, 8, 4))"
    return (
        "set session mode=scan; SELECT __topic__ AS topic, "
        f"{API_PATH_SQL} AS clean_path, count(*) AS hit_count, "
        "from_unixtime(min(__time__)) AS first_seen, from_unixtime(max(__time__)) AS last_seen, "
        "arbitrary(nullif(traceId, 'null')) AS sample_trace_id, "
        f"arbitrary({masked}) AS sample_masked FROM log "
        f"WHERE {API_URL_FILTER_SQL} AND {scope_clause} AND {hit} "
        "GROUP BY topic, clean_path ORDER BY hit_count DESC LIMIT 500"
    )


def merge_phone_rows(rows):
    agg = {}
    for row in rows:
        key = (str(row.get("topic") or "?"), str(row.get("clean_path") or "?"))
        d = agg.setdefault(key, {
            "topic": key[0],
            "clean_path": key[1],
            "hit_count": 0,
            "first_seen": "",
            "last_seen": "",
            "sample_trace_id": "",
            "sample_masked": "",
        })
        d["hit_count"] += int(float(row.get("hit_count") or 0))
        first, last = str(row.get("first_seen") or ""), str(row.get("last_seen") or "")
        if first and (not d["first_seen"] or first < d["first_seen"]):
            d["first_seen"] = first
        if last and last > d["last_seen"]:
            d["last_seen"] = last
        if not d["sample_masked"] and row.get("sample_masked"):
            d["sample_masked"] = mask_phone_text(row["sample_masked"])
        if not d["sample_trace_id"] and row.get("sample_trace_id"):
            d["sample_trace_id"] = str(row["sample_trace_id"])

    merged = sorted(agg.values(), key=lambda x: (-x["hit_count"], x["clean_path"]))
    for item in merged:
        for k, v in list(item.items()):
            if isinstance(v, str):
                item[k] = mask_phone_text(v)
    return merged


@register_analyzer
class PhoneSecurityAnalyzer(BaseAnalyzer):
    scope_type = "phone_security"
    label = "手机号安全"
    code_prefix = "S"
    description = "Scan 模式扫描日志中疑似明文手机号 Top 5（默认最近 1 天，全程脱敏）"
    default_window_days = 1
    sort = 40

    def analyze(self, sls_client, business, window_start, window_end, scope_clause, params):
        began = time.monotonic()
        days = int((params or {}).get("security_phone_days") or 1)
        if days <= 0:
            raise ValueError("security_phone_days 必须大于 0")
        end_dt = window_end if isinstance(window_end, datetime) else datetime.fromisoformat(str(window_end))
        start_dt = window_start if isinstance(window_start, datetime) else datetime.fromisoformat(str(window_start))
        scan_start = max(start_dt, end_dt - timedelta(days=days))

        sql = build_phone_scan_sql(scope_clause)
        try:
            res = sls_client.query_sliced(
                scan_start, end_dt, sql,
                search="*", limit=500, min_slice_s=300, max_workers=3,
            )
            rows = merge_phone_rows(res["rows"])
            error = res.get("error")
            completed = bool(res.get("completed"))
            slices = res.get("slices", 0)
            partial_slices = res.get("partial_slices", 0)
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
            url = mask_phone_text(row.get("clean_path") or "")
            env, api = api_parts(url)
            count = int(row.get("hit_count") or 0)
            sample = mask_phone_text(row.get("sample_masked") or "")
            actual = f"疑似 {count} 条日志记录明文手机号格式"
            if sample:
                actual += f"；脱敏样例：{sample}"
            evidence = make_log_evidence(sls_client, row, "phone_security", scan_start, end_dt)
            candidates.append({
                "scope_type": self.scope_type,
                "fingerprint": make_fingerprint(self.scope_type, row.get("topic") or "", url),
                "candidate_code": f"{prefix}-{self.code_prefix}{idx:02d}",
                "priority": "P2",
                "title": f"[日志巡检-敏感信息][{env} {api}] 日志疑似记录手机号 {count}次",
                "module_name": f"{business.code}-security",
                "environment": f"生产 {env}（{business.name}）",
                "account": "",
                "problem": (
                    f"{business.name}范围接口在手机号安全扫描窗口内有 {count} 条日志命中手机号格式，"
                    f"topic={row.get('topic', '?')}。扫描范围为 message、RequestBody、RequestUrl。"
                    "该结果只表示日志疑似记录敏感信息，不代表接口响应越权；提单前需确认号码真实性及日志是否必要。"
                ),
                "expected": "生产日志不记录明文手机号；确有排障需要时采用统一脱敏并控制日志访问权限",
                "actual": actual,
                "code_location": f"待定位该接口日志打印点并接入统一脱敏（{api}）",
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
                "scan_start": scan_start.isoformat(timespec="seconds"),
                "scan_end": end_dt.isoformat(timespec="seconds"),
                "total_interfaces": len(rows),
            },
            error=error,
            meta={"slices": slices, "partial_slices": partial_slices},
        )
