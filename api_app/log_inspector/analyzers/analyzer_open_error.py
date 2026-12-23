# -*- coding: utf-8 -*-
"""3. 习题打开异常上报插件（open_error，/exam/exercises/reportOpenError，items[0] 去参 + 切片归并）。"""
import time

from ..log_sanitize import sanitize_log_text
from .analyzer_base import (
    API_PATH_SQL,
    BaseAnalyzer,
    api_parts,
    make_fingerprint,
    make_log_evidence,
    register_analyzer,
)

OPEN_ERROR_PATH = "/exam/exercises/reportOpenError"
OPEN_ERROR_SEARCH = f'"{OPEN_ERROR_PATH}"'
DISPLAY_LIMIT = 10
MSG_NORM_SQL = (
    "regexp_replace(coalesce(json_extract_scalar(RequestBody, '$[0].items[0].errorMessage'), ''), "
    "'item [0-9]+:', 'item N:')"
)


def _where_clause(scope_clause, non_empty=False):
    cond = f"{scope_clause} AND RequestUrl LIKE '%{OPEN_ERROR_PATH}%'"
    if non_empty:
        cond += " AND RequestBody IS NOT NULL AND RequestBody != '' AND RequestBody != 'null'"
    return cond


def build_overview_sql(scope_clause):
    non_empty = "RequestBody IS NOT NULL AND RequestBody != '' AND RequestBody != 'null'"
    return (
        "SELECT count(*) AS total_cnt, "
        f"count_if(NOT ({non_empty})) AS empty_cnt, "
        f"approx_distinct(CASE WHEN {non_empty} THEN RequestBody END) AS uniq_body_cnt, "
        "approx_distinct(json_extract_scalar(RequestBody, '$[0].items[0].questionId')) AS uniq_question_cnt, "
        f"count_if({non_empty} AND coalesce(json_array_length(json_extract(RequestBody, '$[0].items')), 0) > 1) AS multi_item_cnt "
        f"FROM log WHERE {_where_clause(scope_clause, non_empty=False)}"
    )


def build_types_sql(scope_clause, limit=50):
    return (
        f"SELECT {MSG_NORM_SQL} AS err_msg, "
        "coalesce(json_extract_scalar(RequestBody, '$[0].items[0].errorTypes[0]'), '') AS err_type, "
        "coalesce(json_extract_scalar(RequestBody, '$[0].platform'), '') AS platform, "
        "count(*) AS cnt, "
        "approx_distinct(json_extract_scalar(RequestBody, '$[0].items[0].questionId')) AS question_cnt, "
        "max_by(json_extract_scalar(RequestBody, '$[0].items[0].questionId'), __time__) AS sample_question_id, "
        "substr(max_by(json_extract_scalar(RequestBody, '$[0].items[0].errorMessage'), __time__), 1, 500) AS sample_raw_msg, "
        "max_by(__topic__, __time__) AS topic, "
        f"max_by({API_PATH_SQL}, __time__) AS clean_path, "
        "max_by(traceId, __time__) AS sample_trace_id, "
        "from_unixtime(max(__time__)) AS sample_time, "
        "from_unixtime(min(__time__)) AS first_seen, "
        "from_unixtime(max(__time__)) AS last_seen "
        f"FROM log WHERE {_where_clause(scope_clause, non_empty=True)} "
        f"GROUP BY err_msg, err_type, platform ORDER BY cnt DESC LIMIT {int(limit)}"
    )


def build_questions_sql(scope_clause, limit=30):
    qid = "json_extract_scalar(RequestBody, '$[0].items[0].questionId')"
    return (
        f"SELECT {qid} AS question_id, {MSG_NORM_SQL} AS err_msg, "
        "coalesce(json_extract_scalar(RequestBody, '$[0].items[0].errorTypes[0]'), '') AS err_type, "
        "count(*) AS cnt, max_by(__topic__, __time__) AS topic, "
        "max_by(traceId, __time__) AS sample_trace_id, "
        "from_unixtime(max(__time__)) AS sample_time, "
        "from_unixtime(min(__time__)) AS first_seen, "
        "from_unixtime(max(__time__)) AS last_seen "
        f"FROM log WHERE {_where_clause(scope_clause, non_empty=True)} "
        f"AND {qid} IS NOT NULL AND {qid} != '' "
        f"GROUP BY question_id, err_msg, err_type ORDER BY cnt DESC LIMIT {int(limit)}"
    )


def build_daily_sql(scope_clause):
    return (
        "SELECT date_trunc('day', from_unixtime(__time__)) AS day, count(*) AS cnt "
        f"FROM log WHERE {_where_clause(scope_clause, non_empty=False)} "
        "GROUP BY day ORDER BY day ASC LIMIT 60"
    )


def merge_overview(rows):
    out = {"total_cnt": 0, "empty_cnt": 0, "uniq_body_cnt": 0, "uniq_question_cnt": 0, "multi_item_cnt": 0}
    for r in rows:
        out["total_cnt"] += int(float(r.get("total_cnt") or 0))
        out["empty_cnt"] += int(float(r.get("empty_cnt") or 0))
        out["multi_item_cnt"] += int(float(r.get("multi_item_cnt") or 0))
        out["uniq_body_cnt"] = max(out["uniq_body_cnt"], int(float(r.get("uniq_body_cnt") or 0)))
        out["uniq_question_cnt"] = max(out["uniq_question_cnt"], int(float(r.get("uniq_question_cnt") or 0)))
    total = out["total_cnt"]
    non_empty = max(0, total - out["empty_cnt"])
    out["empty_rate"] = round(out["empty_cnt"] * 100.0 / total, 2) if total else 0.0
    out["multi_item_rate"] = round(out["multi_item_cnt"] * 100.0 / non_empty, 2) if non_empty else 0.0
    return out


def merge_types(rows):
    agg = {}
    for r in rows:
        msg = sanitize_log_text(r.get("err_msg") or "", 500)
        etype = sanitize_log_text(r.get("err_type") or "", 120)
        plat = sanitize_log_text(r.get("platform") or "", 60)
        key = (msg, etype, plat)
        cnt = int(float(r.get("cnt") or 0))
        qcnt = int(float(r.get("question_cnt") or 0))
        sample_time = str(r.get("sample_time") or "")
        first_seen = str(r.get("first_seen") or "")
        last_seen = str(r.get("last_seen") or "")
        d = agg.get(key)
        if not d:
            agg[key] = {
                "err_msg": msg,
                "err_type": etype,
                "platform": plat,
                "cnt": cnt,
                "question_cnt": qcnt,
                "sample_question_id": str(r.get("sample_question_id") or ""),
                "sample_raw_msg": sanitize_log_text(r.get("sample_raw_msg") or "", 500),
                "topic": str(r.get("topic") or ""),
                "clean_path": sanitize_log_text(r.get("clean_path") or OPEN_ERROR_PATH, 1000),
                "sample_trace_id": str(r.get("sample_trace_id") or ""),
                "sample_time": sample_time,
                "first_seen": first_seen,
                "last_seen": last_seen,
            }
            continue
        d["cnt"] += cnt
        d["question_cnt"] = max(d["question_cnt"], qcnt)
        if first_seen and (not d["first_seen"] or first_seen < d["first_seen"]):
            d["first_seen"] = first_seen
        if last_seen and last_seen > d["last_seen"]:
            d["last_seen"] = last_seen
        if sample_time and sample_time >= d["sample_time"]:
            d["sample_time"] = sample_time
            d["sample_trace_id"] = str(r.get("sample_trace_id") or d["sample_trace_id"])
            d["sample_question_id"] = str(r.get("sample_question_id") or d["sample_question_id"])
            d["sample_raw_msg"] = sanitize_log_text(r.get("sample_raw_msg") or d["sample_raw_msg"], 500)
            d["topic"] = str(r.get("topic") or d["topic"])
            if r.get("clean_path"):
                d["clean_path"] = sanitize_log_text(r["clean_path"], 1000)
    return sorted(agg.values(), key=lambda x: (-x["cnt"], x["err_msg"]))


def merge_questions(rows):
    agg = {}
    for r in rows:
        qid = str(r.get("question_id") or "").strip()
        if not qid:
            continue
        msg = sanitize_log_text(r.get("err_msg") or "", 500)
        etype = sanitize_log_text(r.get("err_type") or "", 120)
        key = (qid, msg, etype)
        cnt = int(float(r.get("cnt") or 0))
        sample_time = str(r.get("sample_time") or "")
        first_seen = str(r.get("first_seen") or "")
        last_seen = str(r.get("last_seen") or "")
        d = agg.get(key)
        if not d:
            agg[key] = {
                "question_id": qid,
                "err_msg": msg,
                "err_type": etype,
                "cnt": cnt,
                "topic": str(r.get("topic") or ""),
                "sample_trace_id": str(r.get("sample_trace_id") or ""),
                "sample_time": sample_time,
                "first_seen": first_seen,
                "last_seen": last_seen,
            }
            continue
        d["cnt"] += cnt
        if first_seen and (not d["first_seen"] or first_seen < d["first_seen"]):
            d["first_seen"] = first_seen
        if last_seen and last_seen > d["last_seen"]:
            d["last_seen"] = last_seen
        if sample_time and sample_time >= d["sample_time"]:
            d["sample_time"] = sample_time
            d["sample_trace_id"] = str(r.get("sample_trace_id") or d["sample_trace_id"])
            d["topic"] = str(r.get("topic") or d["topic"])
    return sorted(agg.values(), key=lambda x: (-x["cnt"], x["question_id"]))


def merge_daily(rows):
    agg = {}
    for r in rows:
        day = str(r.get("day") or "")[:10]
        if not day:
            continue
        agg[day] = agg.get(day, 0) + int(float(r.get("cnt") or 0))
    return [{"day": d, "cnt": c} for d, c in sorted(agg.items())]


@register_analyzer
class OpenErrorAnalyzer(BaseAnalyzer):
    scope_type = "open_error"
    label = "错题上报"
    code_prefix = "O"
    description = "客户端 /exam/exercises/reportOpenError 异常上报 Top 10（items[0] 去参、空包率、高频题与按天趋势）"
    default_window_days = 7
    sort = 30

    def analyze(self, sls_client, business, window_start, window_end, scope_clause, params):
        began = time.monotonic()
        errors = []
        try:
            ov_res = sls_client.query_sliced(
                window_start, window_end, build_overview_sql(scope_clause),
                search=OPEN_ERROR_SEARCH, limit=10, min_slice_s=3600, max_workers=2,
            )
            ty_res = sls_client.query_sliced(
                window_start, window_end, build_types_sql(scope_clause, 50),
                search=OPEN_ERROR_SEARCH, limit=50, min_slice_s=3600, max_workers=2,
            )
            qs_res = sls_client.query_sliced(
                window_start, window_end, build_questions_sql(scope_clause, 30),
                search=OPEN_ERROR_SEARCH, limit=30, min_slice_s=3600, max_workers=2,
            )
            dy_res = sls_client.query_sliced(
                window_start, window_end, build_daily_sql(scope_clause),
                search=OPEN_ERROR_SEARCH, limit=60, min_slice_s=3600, max_workers=2,
            )
        except Exception as exc:
            return self._result(
                status="error",
                completed=False,
                elapsed_s=time.monotonic() - began,
                error=str(exc) or type(exc).__name__,
            )

        overview = merge_overview(ov_res["rows"])
        type_rows = merge_types(ty_res["rows"])
        question_rows = merge_questions(qs_res["rows"])
        daily_rows = merge_daily(dy_res["rows"])

        for part in (ov_res, ty_res, qs_res, dy_res):
            if part.get("error"):
                errors.append(part["error"])

        completed = all(p["completed"] for p in (ov_res, ty_res, qs_res, dy_res))
        slices = sum(p["slices"] for p in (ov_res, ty_res, qs_res, dy_res))
        partial_slices = sum(p["partial_slices"] for p in (ov_res, ty_res, qs_res, dy_res))
        has_data = bool(type_rows or question_rows or overview["total_cnt"] > 0)
        status = "ok" if completed else ("error" if errors and not has_data else "partial")

        prefix = str(business.code).upper()
        candidates = []
        for idx, row in enumerate(type_rows[:DISPLAY_LIMIT], 1):
            url = row.get("clean_path") or OPEN_ERROR_PATH
            env, _api = api_parts(url)
            if env == "unknown" and row.get("topic"):
                env = str(row["topic"]).replace("_exam", "")
            count = int(row.get("cnt") or 0)
            q_cnt = int(row.get("question_cnt") or 0)
            err_type = str(row.get("err_type") or "").strip()
            err_msg = str(row.get("err_msg") or "(空 errorMessage)").strip()
            raw_msg = str(row.get("sample_raw_msg") or err_msg).strip()
            sample_qid = str(row.get("sample_question_id") or "").strip()
            platform = str(row.get("platform") or "app").strip()
            short_msg = err_msg[:42] + ("…" if len(err_msg) > 42 else "")
            tag = f"{env} {err_type}" if err_type else env
            evidence = make_log_evidence(sls_client, row, "open_error", window_start, window_end)
            candidates.append({
                "scope_type": self.scope_type,
                "fingerprint": make_fingerprint(self.scope_type, err_msg, err_type, platform),
                "candidate_code": f"{prefix}-{self.code_prefix}{idx:02d}",
                "priority": "P1" if count >= 1000 or q_cnt >= 20 else "P2",
                "title": f"[日志巡检-错题上报][{tag}] {short_msg}（{count}次/{q_cnt}题）",
                "module_name": f"{business.code}-open-error",
                "environment": f"生产 {env}（{business.name} / {platform}）",
                "account": "",
                "problem": (
                    f"{business.name}范围内客户端（platform={platform}）通过 {OPEN_ERROR_PATH} 上报该类异常 {count} 次，"
                    f"涉及约 {q_cnt} 道题（errorType={err_type or '无'}，示例 questionId={sample_qid or '无'}，"
                    f"时间范围 {row.get('first_seen') or '-'} ~ {row.get('last_seen') or '-'}）。"
                    "提单前需确认属于脏题干数据还是客户端解析逻辑缺陷。"
                ),
                "expected": "客户端正常打开并渲染题目，不触发 reportOpenError 异常上报",
                "actual": f"上报 {count} 次，影响约 {q_cnt} 道题（示例 questionId={sample_qid or '无'}）：{raw_msg[:260]}",
                "code_location": f"习题打开异常上报 {OPEN_ERROR_PATH}（示例 questionId={sample_qid or '未知'}）",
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
                "stats": overview,
                "total_error_types": len(type_rows),
                "top_questions": question_rows[:DISPLAY_LIMIT],
                "daily": daily_rows,
            },
            error="；".join(dict.fromkeys(errors))[:600] or None,
            meta={"slices": slices, "partial_slices": partial_slices},
        )
