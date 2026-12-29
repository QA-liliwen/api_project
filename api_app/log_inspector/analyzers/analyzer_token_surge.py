# -*- coding: utf-8 -*-
"""5. 单 Token 请求激增检测插件（token_surge，SHA-256 指纹 + MAD 稳健基线，默认最近 1 天）。"""
from datetime import datetime, timedelta
import statistics
import time

from ..log_sanitize import sanitize_nested
from .analyzer_base import (
    API_PATH_SQL,
    API_URL_FILTER_SQL,
    TOKEN_FINGERPRINT_SQL,
    TOKEN_VALID_SQL,
    BaseAnalyzer,
    api_parts,
    make_fingerprint,
    make_log_evidence,
    register_analyzer,
)

DISPLAY_LIMIT = 5
# 利用 SLS 已建索引字段 Duration 先做检索预过滤，再进入 mode=scan，大幅降低扫描量（与 _token_where 中 Duration > 0 完全等价）
TOKEN_SCAN_SEARCH = "Duration > 0"
TOKEN_SLICE_MAX_S = 3600
TOKEN_SLICE_MIN_S = 900
TOKEN_SLICE_WORKERS = 4


def resolve_token_settings(params):
    p = params or {}
    values = {
        "days": int(p.get("security_token_days") or 1),
        "candidate_min": int(p.get("security_token_candidate_min") or 100),
        "absolute_min": int(p.get("security_token_absolute_min") or 200),
        "multiplier": float(p.get("security_token_multiplier") or 5),
        "mad_multiplier": float(p.get("security_token_mad_multiplier") or 6),
        "candidate_limit": int(p.get("security_token_candidate_limit") or 100),
    }
    if any(values[k] <= 0 for k in values):
        raise ValueError("Token 激增检测的窗口、阈值和候选上限必须大于 0")
    return values


def _token_where(scope_clause):
    return f"{scope_clause} AND Duration > 0 AND {API_URL_FILTER_SQL} AND {TOKEN_VALID_SQL}"


def build_candidate_sql(scope_clause, min_requests, limit=10000):
    hour = "date_trunc('hour', from_unixtime(__time__))"
    return (
        "set session mode=scan; "
        f"SELECT {TOKEN_FINGERPRINT_SQL} AS token_fp, {hour} AS hour_bucket, "
        "count(distinct RequestId) AS request_cnt, max_by(__topic__, __time__) AS topic, "
        "max_by(traceId, __time__) AS sample_trace_id, from_unixtime(max(__time__)) AS sample_time "
        f"FROM log WHERE {_token_where(scope_clause)} "
        f"GROUP BY token_fp, hour_bucket HAVING count(distinct RequestId) >= {int(min_requests)} "
        f"ORDER BY request_cnt DESC LIMIT {int(limit)}"
    )


def build_baseline_sql(scope_clause, fingerprints, limit=30000):
    hour = "date_trunc('hour', from_unixtime(__time__))"
    values = ", ".join("'" + str(v) + "'" for v in fingerprints)
    return (
        "set session mode=scan; "
        f"SELECT {TOKEN_FINGERPRINT_SQL} AS token_fp, {hour} AS hour_bucket, count(distinct RequestId) AS request_cnt "
        f"FROM log WHERE {_token_where(scope_clause)} AND {TOKEN_FINGERPRINT_SQL} IN ({values}) "
        f"GROUP BY token_fp, hour_bucket ORDER BY token_fp, hour_bucket LIMIT {int(limit)}"
    )


def build_event_sql(scope_clause, events, limit=10000):
    hour = "date_trunc('hour', from_unixtime(__time__))"
    ranges = []
    for ev in events:
        start_ts = int(datetime.fromisoformat(ev["start"]).timestamp())
        end_ts = int(datetime.fromisoformat(ev["end"]).timestamp())
        ranges.append(f"({TOKEN_FINGERPRINT_SQL} = '{ev['token_fp']}' AND __time__ >= {start_ts} AND __time__ < {end_ts})")
    return (
        "set session mode=scan; "
        f"SELECT {TOKEN_FINGERPRINT_SQL} AS token_fp, {hour} AS hour_bucket, {API_PATH_SQL} AS clean_path, "
        "count(distinct RequestId) AS request_cnt, max_by(__topic__, __time__) AS topic, "
        "max_by(traceId, __time__) AS sample_trace_id, from_unixtime(max(__time__)) AS sample_time "
        f"FROM log WHERE {_token_where(scope_clause)} AND ({' OR '.join(ranges)}) "
        f"GROUP BY token_fp, hour_bucket, clean_path ORDER BY token_fp, hour_bucket, request_cnt DESC LIMIT {int(limit)}"
    )


def _hour_key(value):
    return datetime.fromisoformat(str(value).replace(" ", "T")).isoformat()


def build_token_events(candidate_rows, baseline_rows, start_dt, end_dt, settings, failed_ranges=None):
    """用查询成功覆盖的小时（含 0 请求）计算中位数 + MAD 稳健基线，并合并连续异常小时。"""
    candidate_samples, peaks = {}, {}
    for row in candidate_rows:
        fp = str(row.get("token_fp") or "").lower()
        if not fp:
            continue
        hour = _hour_key(row.get("hour_bucket"))
        key = (fp, hour)
        count = int(float(row.get("request_cnt") or 0))
        prev = candidate_samples.get(key)
        if prev:
            count += int(float(prev.get("request_cnt") or 0))
        sample = (
            dict(row)
            if not prev or str(row.get("sample_time") or "") >= str(prev.get("sample_time") or "")
            else dict(prev)
        )
        sample["request_cnt"] = count
        candidate_samples[key] = sample
        if fp not in peaks or count > peaks[fp]:
            peaks[fp] = count

    ranked = sorted(peaks, key=lambda fp: (-peaks[fp], fp))
    selected = ranked[: settings["candidate_limit"]]
    selected_set = set(selected)

    hourly = {fp: {} for fp in selected}
    for row in baseline_rows:
        fp = str(row.get("token_fp") or "").lower()
        if fp in selected_set:
            hour = _hour_key(row.get("hour_bucket"))
            hourly[fp][hour] = hourly[fp].get(hour, 0) + int(float(row.get("request_cnt") or 0))

    cursor = start_dt.replace(minute=0, second=0, microsecond=0)
    hours = []
    while cursor < end_dt:
        hours.append(cursor)
        cursor += timedelta(hours=1)

    failed = []
    for item in failed_ranges or []:
        try:
            fs = datetime.fromisoformat(item["start"])
            fe = datetime.fromisoformat(item["end"])
            if fe > fs:
                failed.append((fs, fe))
        except (KeyError, TypeError, ValueError):
            continue

    valid_hours = [
        h for h in hours
        if not any(h < fe and h + timedelta(hours=1) > fs for fs, fe in failed)
    ]

    events = []
    for fp in selected:
        counts = [hourly[fp].get(h.isoformat(), 0) for h in valid_hours]
        if not counts:
            continue
        baseline = float(statistics.median(counts))
        mad = float(statistics.median([abs(v - baseline) for v in counts]))
        threshold = max(
            float(settings["absolute_min"]),
            baseline * settings["multiplier"],
            baseline + settings["mad_multiplier"] * 1.4826 * mad,
        )
        active_hours = sum(v > 0 for v in counts)

        anomalies = []
        for h, count in zip(valid_hours, counts):
            if count < threshold:
                continue
            same_hour = [v for hh, v in zip(valid_hours, counts) if hh.hour == h.hour and hh != h]
            same_median = float(statistics.median(same_hour)) if same_hour else 0.0
            anomalies.append({
                "hour": h,
                "count": count,
                "threshold": threshold,
                "same_hour_median": same_median,
            })

        groups = []
        for item in anomalies:
            if groups and (item["hour"] - groups[-1][-1]["hour"]).total_seconds() == 3600:
                groups[-1].append(item)
            else:
                groups.append([item])

        for group in groups:
            peak = max(group, key=lambda x: x["count"])
            peak_hour = peak["hour"].isoformat()
            sample = candidate_samples.get((fp, peak_hour), {})
            mult = (peak["count"] / baseline) if baseline > 0 else None
            events.append({
                "token_fp": fp,
                "token_fingerprint": fp[:16],
                "start": group[0]["hour"].isoformat(),
                "end": (group[-1]["hour"] + timedelta(hours=1)).isoformat(),
                "peak_hour": peak_hour,
                "peak_count": peak["count"],
                "baseline_median": round(baseline, 2),
                "mad": round(mad, 2),
                "threshold": round(threshold, 2),
                "multiplier": round(mult, 2) if mult is not None else None,
                "same_hour_median": round(peak["same_hour_median"], 2),
                "active_hours": active_hours,
                "new_or_low_baseline": baseline == 0 or active_hours <= 24,
                "event_total": sum(x["count"] for x in group),
                "event_excess": round(sum(max(0.0, x["count"] - baseline) for x in group), 2),
                "peak_excess": round(peak["count"] - peak["threshold"], 2),
                "topic": sample.get("topic") or "",
                "sample_trace_id": str(sample.get("sample_trace_id") or ""),
                "sample_time": str(sample.get("sample_time") or ""),
                "top_apis": [],
            })

    events.sort(key=lambda e: (-e["peak_excess"], -e["event_excess"], -(e["multiplier"] or 0), e["token_fp"]))
    unique, seen = [], set()
    for ev in events:
        if ev["token_fp"] not in seen:
            unique.append(ev)
            seen.add(ev["token_fp"])
    return unique[:DISPLAY_LIMIT], len(events), len(ranked) > len(selected)


@register_analyzer
class TokenSurgeAnalyzer(BaseAnalyzer):
    scope_type = "token_surge"
    label = "Token 激增"
    code_prefix = "K"
    description = "Scan 模式按 SHA-256 指纹 + MAD 稳健基线检测单 Token 请求激增 Top 5（不保存原始 Token）"
    default_window_days = 1
    sort = 50

    def analyze(self, sls_client, business, window_start, window_end, scope_clause, params):
        began = time.monotonic()
        settings = resolve_token_settings(params)
        end_dt = window_end if isinstance(window_end, datetime) else datetime.fromisoformat(str(window_end))
        start_dt = window_start if isinstance(window_start, datetime) else datetime.fromisoformat(str(window_start))
        scan_start = max(start_dt, end_dt - timedelta(days=settings["days"]))

        try:
            initial = sls_client.query_sliced(
                scan_start, end_dt, build_candidate_sql(scope_clause, settings["candidate_min"]),
                search=TOKEN_SCAN_SEARCH, limit=10000,
                min_slice_s=TOKEN_SLICE_MIN_S, max_slice_s=TOKEN_SLICE_MAX_S,
                max_workers=TOKEN_SLICE_WORKERS, check_truncated=True, align_to_hour=True, page_size=1000,
            )
            candidate_rows = initial["rows"]
            baseline = {"rows": [], "completed": True, "error": None, "slices": 0, "partial_slices": 0, "failed_ranges": []}
            events, total_events, candidate_truncated = [], 0, False
            baseline_skipped = False
            qualifying_fps = []

            fingerprints = sorted({str(r.get("token_fp") or "").lower() for r in candidate_rows if r.get("token_fp")})
            if fingerprints:
                hour_counts, peaks = {}, {}
                for row in candidate_rows:
                    fp = str(row.get("token_fp") or "").lower()
                    if not fp:
                        continue
                    key = (fp, _hour_key(row.get("hour_bucket")))
                    hour_counts[key] = hour_counts.get(key, 0) + int(float(row.get("request_cnt") or 0))
                for (fp, _h), cnt in hour_counts.items():
                    peaks[fp] = max(peaks.get(fp, 0), cnt)

                # 计算按整点切分时应有的切片数：若未触发亚小时细分，则整小时计数无拆裂，
                # 可无损过滤掉峰值 < absolute_min（必然不会触发告警）的 Token，避免无意义的二次全量扫描
                cursor = scan_start.replace(minute=0, second=0, microsecond=0)
                expected_hour_slices = 0
                while cursor < end_dt:
                    expected_hour_slices += 1
                    cursor += timedelta(hours=1)
                no_sub_hour_split = int(initial.get("slices") or 0) <= max(1, expected_hour_slices)

                if no_sub_hour_split:
                    qualifying_fps = [fp for fp in fingerprints if peaks.get(fp, 0) >= settings["absolute_min"]]
                else:
                    qualifying_fps = list(fingerprints)

                if qualifying_fps:
                    top_fps = sorted(qualifying_fps, key=lambda fp: (-peaks.get(fp, 0), fp))[: settings["candidate_limit"]]
                    qualifying_rows = [
                        r for r in candidate_rows
                        if str(r.get("token_fp") or "").lower() in set(top_fps)
                    ]
                    baseline = sls_client.query_sliced(
                        scan_start, end_dt, build_baseline_sql(scope_clause, top_fps),
                        search=TOKEN_SCAN_SEARCH, limit=30000,
                        min_slice_s=TOKEN_SLICE_MIN_S, max_slice_s=TOKEN_SLICE_MAX_S,
                        max_workers=TOKEN_SLICE_WORKERS, check_truncated=True, align_to_hour=True, page_size=1000,
                    )
                    events, total_events, _ = build_token_events(
                        qualifying_rows, baseline["rows"], scan_start, end_dt, settings, baseline.get("failed_ranges"),
                    )
                    candidate_truncated = len(qualifying_fps) > len(top_fps)
                else:
                    baseline_skipped = True

            enrichment = {"completed": True, "error": None, "slices": 0, "partial_slices": 0}
            if events:
                enrichment = sls_client.query_sliced(
                    scan_start, end_dt, build_event_sql(scope_clause, events),
                    search=TOKEN_SCAN_SEARCH, limit=10000,
                    min_slice_s=TOKEN_SLICE_MIN_S, max_slice_s=TOKEN_SLICE_MAX_S,
                    max_workers=TOKEN_SLICE_WORKERS, align_to_hour=True, page_size=1000,
                )
                by_ev = {(e["token_fp"], e["start"], e["end"]): {"event": e, "apis": {}} for e in events}
                for row in enrichment["rows"]:
                    fp = str(row.get("token_fp") or "").lower()
                    h_dt = datetime.fromisoformat(_hour_key(row.get("hour_bucket")))
                    for ev in events:
                        if ev["token_fp"] != fp:
                            continue
                        if not (datetime.fromisoformat(ev["start"]) <= h_dt < datetime.fromisoformat(ev["end"])):
                            continue
                        path = str(row.get("clean_path") or "")
                        entry = by_ev[(fp, ev["start"], ev["end"])]
                        entry["apis"][path] = entry["apis"].get(path, 0) + int(float(row.get("request_cnt") or 0))
                        break
                for item in by_ev.values():
                    item["event"]["top_apis"] = [
                        {"clean_path": p, "request_cnt": c}
                        for p, c in sorted(item["apis"].items(), key=lambda kv: (-kv[1], kv[0]))[:3]
                    ]
        except Exception as exc:
            return self._result(
                status="error",
                completed=False,
                elapsed_s=time.monotonic() - began,
                error=str(exc) or type(exc).__name__,
            )

        errors = [v for v in (initial.get("error"), baseline.get("error"), enrichment.get("error")) if v]
        total_slices = int(initial.get("slices") or 0) + int(baseline.get("slices") or 0) + int(enrichment.get("slices") or 0)
        total_partial_slices = (
            int(initial.get("partial_slices") or 0)
            + int(baseline.get("partial_slices") or 0)
            + int(enrichment.get("partial_slices") or 0)
        )
        # 仅当真正存在 SLS 切片未扫全或返回错误时才标 partial；按峰值取 Top candidate_limit 属于正常聚焦策略
        completed = (
            bool(initial["completed"])
            and bool(baseline["completed"])
            and bool(enrichment["completed"])
        )
        status = "ok" if completed else ("partial" if candidate_rows or events else "error")

        sanitized_events = [sanitize_nested(e) for e in events]
        prefix = str(business.code).upper()
        candidates = []
        for idx, row in enumerate(sanitized_events[:DISPLAY_LIMIT], 1):
            top_apis = row.get("top_apis") or []
            url = top_apis[0].get("clean_path", "") if top_apis else ""
            env, _api = api_parts(url)
            fp = str(row.get("token_fingerprint") or row.get("token_fp", "")[:16])
            peak = int(float(row.get("peak_count") or 0))
            b_med = float(row.get("baseline_median") or 0)
            ratio = f"{row.get('multiplier')}倍" if row.get("multiplier") is not None else "低基线"
            ev_row = dict(row)
            if url:
                ev_row["clean_path"] = url
            evidence = make_log_evidence(sls_client, ev_row, "token_surge", scan_start, end_dt)
            candidates.append({
                "scope_type": self.scope_type,
                "fingerprint": make_fingerprint(self.scope_type, row.get("token_fp") or fp),
                "candidate_code": f"{prefix}-{self.code_prefix}{idx:02d}",
                "priority": "P1" if peak >= 1000 else "P2",
                "title": f"[日志巡检-Token激增][{fp}] 峰值{peak}次/小时",
                "module_name": f"{business.code}-security",
                "environment": f"生产 {env}（{business.name}）",
                "account": "",
                "problem": (
                    f"{business.name}范围内 Token 指纹 {fp} 在 {row.get('start')} ~ {row.get('end')} 出现请求激增，"
                    f"峰值 {peak} 次/小时，自身基线 {b_med}，放大倍数 {ratio}。"
                    "该结果是安全事件线索，可能包含正常业务高峰、机构任务或批处理；需人工复核，不自动封禁。"
                ),
                "expected": "Token 请求量符合真实业务行为；异常爬虫或盗用可被识别、限流和追踪",
                "actual": f"峰值 {peak} 次/小时，检测阈值 {row.get('threshold', 0)}，事件总请求 {row.get('event_total', 0)}",
                "code_location": "安全事件复核：结合 trace、用户和来源确认是否爬虫/盗用，不直接对应代码缺陷",
                "log_samples": evidence.get("excerpt") or "",
                "code_paths": "",
                "log_evidence": evidence,
            })

        return self._result(
            status=status,
            completed=completed,
            elapsed_s=time.monotonic() - began,
            candidates=candidates,
            overview={
                "scan_start": scan_start.isoformat(timespec="seconds"),
                "scan_end": end_dt.isoformat(timespec="seconds"),
                "candidate_hours": len(candidate_rows),
                "candidate_tokens": len(fingerprints),
                "qualifying_tokens": len(qualifying_fps),
                "baseline_skipped": baseline_skipped,
                "total_events": total_events,
                "candidate_truncated": candidate_truncated or bool(initial.get("truncated")),
                "slices": total_slices,
                "partial_slices": total_partial_slices,
            },
            error="；".join(errors)[:900] or None,
            meta={
                "slices": total_slices,
                "partial_slices": total_partial_slices,
            },
        )
