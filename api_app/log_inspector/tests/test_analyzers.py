# -*- coding: utf-8 -*-
"""Step 3 单元测试：5 个巡检类型插件（mock SLSClient）。"""
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

from django.test import SimpleTestCase

from api_app.log_inspector.analyzers import (
    ANALYZER_REGISTRY,
    get_analyzer,
    list_scope_registry,
)
from api_app.log_inspector.analyzers.analyzer_open_error import (
    MSG_NORM_SQL,
    merge_daily,
    merge_overview,
    merge_questions,
    merge_types,
)
from api_app.log_inspector.analyzers.analyzer_phone_security import merge_phone_rows
from api_app.log_inspector.analyzers.analyzer_token_surge import build_token_events


def _fake_business():
    return SimpleNamespace(
        id=1,
        name="英语",
        code="english",
        sls_endpoint="cn-hangzhou.log.aliyuncs.com",
        sls_project="tyty",
        sls_logstore="tyty_dcp_tpems",
    )


class RegistryTests(SimpleTestCase):
    def test_all_five_analyzers_registered(self):
        expected = {"error", "timeout", "open_error", "phone_security", "token_surge"}
        self.assertEqual(set(ANALYZER_REGISTRY.keys()), expected)
        meta = list_scope_registry()
        self.assertEqual([m["scope_type"] for m in meta], ["error", "timeout", "open_error", "phone_security", "token_surge"])


class ErrorApiAnalyzerTests(SimpleTestCase):
    def test_error_analyzer_attaches_evidence_and_sanitizes(self):
        sls = MagicMock()
        sls.project = "tyty"
        sls.logstore = "tyty_dcp_tpems"
        sls.query_sql.side_effect = [
            {
                "rows": [
                    {"clean_path": "https://exam.lingshi.com/qbank/ws/exam/saveOrUpdate", "error_cnt": "35"},
                ],
                "completed": True,
                "error": None,
            },
            {
                "rows": [
                    {
                        "clean_path": "https://exam.lingshi.com/qbank/ws/exam/saveOrUpdate",
                        "topic": "ws_exam",
                        "message": "NPE phone=13812345678",
                        "error_family_cnt": "28",
                        "location": "ExamService.java:142",
                        "sample_throwable": "NullPointerException token=secret123",
                        "sample_trace_id": "trace-e1",
                        "sample_time": "2026-12-21 10:00:00",
                    },
                ],
                "completed": True,
                "error": None,
            },
        ]
        analyzer = get_analyzer("error")
        res = analyzer.analyze(
            sls, _fake_business(),
            datetime(2026, 12, 15, 0, 0, 0), datetime(2026, 12, 22, 0, 0, 0),
            "1 = 1", {},
        )
        self.assertEqual(res["status"], "ok")
        self.assertEqual(len(res["candidates"]), 1)
        cand = res["candidates"][0]
        self.assertEqual(cand["candidate_code"], "ENGLISH-E01")
        self.assertEqual(cand["priority"], "P1")
        self.assertTrue(cand["title"].startswith("[日志巡检-报错]"))
        self.assertEqual(cand["log_evidence"]["trace_id"], "trace-e1")
        self.assertIn("138****5678", cand["log_evidence"]["excerpt"])
        self.assertNotIn("13812345678", cand["log_evidence"]["excerpt"])
        self.assertNotIn("secret123", cand["log_evidence"]["excerpt"])


class TimeoutApiAnalyzerTests(SimpleTestCase):
    def test_timeout_analyzer_computes_priority_and_evidence(self):
        sls = MagicMock()
        sls.project = "tyty"
        sls.logstore = "tyty_dcp_tpems"
        sls.query_sql.return_value = {
            "rows": [
                {
                    "clean_path": "https://exam.lingshi.com/qbank/ws/exam/saveOrUpdate",
                    "timeout_cnt": "12",
                    "total": "100",
                    "timeout_rate": "12.0",
                    "p50": "1200",
                    "p90": "45000",
                    "max_time": "320000",
                    "slowest_trace_id": "trace-t1",
                    "topic": "ws_exam",
                    "slowest_time": "2026-12-21 12:30:00",
                }
            ],
            "completed": True,
            "error": None,
        }
        analyzer = get_analyzer("timeout")
        res = analyzer.analyze(
            sls, _fake_business(),
            datetime(2026, 12, 15, 0, 0, 0), datetime(2026, 12, 22, 0, 0, 0),
            "1 = 1", {"timeout_seconds": 60},
        )
        self.assertEqual(res["status"], "ok")
        self.assertEqual(len(res["candidates"]), 1)
        cand = res["candidates"][0]
        self.assertEqual(cand["candidate_code"], "ENGLISH-T01")
        self.assertEqual(cand["priority"], "P1")
        self.assertTrue(cand["title"].startswith("[日志巡检-超时]"))
        self.assertEqual(cand["log_evidence"]["trace_id"], "trace-t1")
        self.assertIn("320.0秒", cand["actual"])


class OpenErrorAnalyzerTests(SimpleTestCase):
    def test_open_error_merge_helpers_and_sql_normalization(self):
        self.assertIn("item [0-9]+:", MSG_NORM_SQL)
        self.assertIn("item N:", MSG_NORM_SQL)

        ov = merge_overview([
            {"total_cnt": "100", "empty_cnt": "20", "uniq_body_cnt": "50", "uniq_question_cnt": "30", "multi_item_cnt": "10"},
            {"total_cnt": "100", "empty_cnt": "30", "uniq_body_cnt": "60", "uniq_question_cnt": "40", "multi_item_cnt": "20"},
        ])
        self.assertEqual(ov["total_cnt"], 200)
        self.assertEqual(ov["empty_cnt"], 50)
        self.assertEqual(ov["empty_rate"], 25.0)
        self.assertEqual(ov["multi_item_rate"], 20.0)
        self.assertEqual(ov["uniq_question_cnt"], 40)

        merged_t = merge_types([
            {
                "err_msg": "item N: parse fail", "err_type": "PARSE_ERROR", "platform": "ios",
                "cnt": "10", "question_cnt": "5", "sample_question_id": "q1",
                "sample_raw_msg": "item 1: parse fail", "topic": "ws_exam",
                "clean_path": "/qbank/ws/exam/exercises/reportOpenError",
                "sample_trace_id": "tr-old", "sample_time": "2026-12-20 08:00:00",
                "first_seen": "2026-12-20 08:00:00", "last_seen": "2026-12-20 08:00:00",
            },
            {
                "err_msg": "item N: parse fail", "err_type": "PARSE_ERROR", "platform": "ios",
                "cnt": "15", "question_cnt": "8", "sample_question_id": "q2",
                "sample_raw_msg": "item 9: parse fail", "topic": "ws_exam",
                "clean_path": "/qbank/ws/exam/exercises/reportOpenError",
                "sample_trace_id": "tr-new", "sample_time": "2026-12-21 09:00:00",
                "first_seen": "2026-12-21 07:00:00", "last_seen": "2026-12-21 09:00:00",
            },
        ])
        self.assertEqual(len(merged_t), 1)
        self.assertEqual(merged_t[0]["cnt"], 25)
        self.assertEqual(merged_t[0]["sample_trace_id"], "tr-new")
        self.assertEqual(merged_t[0]["sample_question_id"], "q2")

        merged_q = merge_questions([
            {"question_id": "q2", "err_msg": "item N: parse fail", "err_type": "PARSE_ERROR", "cnt": "3"},
            {"question_id": "q2", "err_msg": "item N: parse fail", "err_type": "PARSE_ERROR", "cnt": "7"},
        ])
        self.assertEqual(merged_q[0]["cnt"], 10)

        daily = merge_daily([{"day": "2026-12-20 00:00:00", "cnt": "5"}, {"day": "2026-12-20 00:00:00", "cnt": "7"}])
        self.assertEqual(daily, [{"day": "2026-12-20", "cnt": 12}])

    def test_open_error_analyzer_full_run(self):
        sls = MagicMock()
        sls.project = "tyty"
        sls.logstore = "tyty_dcp_tpems"
        sls.query_sliced.side_effect = [
            {"rows": [{"total_cnt": "50", "empty_cnt": "5", "uniq_body_cnt": "30", "uniq_question_cnt": "12", "multi_item_cnt": "3"}], "completed": True, "slices": 1, "partial_slices": 0, "error": None},
            {"rows": [{"err_msg": "item N: bad json", "err_type": "PARSE_ERROR", "platform": "android", "cnt": "45", "question_cnt": "12", "sample_question_id": "9988", "sample_raw_msg": "item 3: bad json", "topic": "ws_exam", "clean_path": "/qbank/ws/exam/exercises/reportOpenError", "sample_trace_id": "tr-o1", "sample_time": "2026-12-21 15:00:00", "first_seen": "2026-12-20 10:00:00", "last_seen": "2026-12-21 15:00:00"}], "completed": True, "slices": 1, "partial_slices": 0, "error": None},
            {"rows": [{"question_id": "9988", "err_msg": "item N: bad json", "err_type": "PARSE_ERROR", "cnt": "20", "topic": "ws_exam", "sample_trace_id": "tr-o1"}], "completed": True, "slices": 1, "partial_slices": 0, "error": None},
            {"rows": [{"day": "2026-12-21 00:00:00", "cnt": "50"}], "completed": True, "slices": 1, "partial_slices": 0, "error": None},
        ]
        res = get_analyzer("open_error").analyze(
            sls, _fake_business(),
            datetime(2026, 12, 15, 0, 0, 0), datetime(2026, 12, 22, 0, 0, 0),
            "1 = 1", {},
        )
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["candidates"][0]["candidate_code"], "ENGLISH-O01")
        self.assertTrue(res["candidates"][0]["title"].startswith("[日志巡检-错题上报]"))
        self.assertEqual(res["overview"]["stats"]["empty_rate"], 10.0)
        self.assertEqual(len(res["overview"]["top_questions"]), 1)
        self.assertEqual(len(res["overview"]["daily"]), 1)


class PhoneSecurityAnalyzerTests(SimpleTestCase):
    def test_phone_merge_and_masking(self):
        rows = merge_phone_rows([
            {"topic": "ws_exam", "clean_path": "/qbank/ws/user/13812345678", "hit_count": "3", "sample_masked": "13812345678", "sample_trace_id": "tr-p1", "first_seen": "2026-12-21 01:00:00", "last_seen": "2026-12-21 02:00:00"},
            {"topic": "ws_exam", "clean_path": "/qbank/ws/user/13812345678", "hit_count": "4", "sample_masked": "", "sample_trace_id": "tr-p2", "first_seen": "2026-12-21 00:30:00", "last_seen": "2026-12-21 03:00:00"},
        ])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["hit_count"], 7)
        self.assertIn("138****5678", rows[0]["clean_path"])
        self.assertNotIn("13812345678", rows[0]["sample_masked"])

    def test_phone_analyzer_keeps_full_scan_window(self):
        sls = MagicMock()
        sls.project = "tyty"
        sls.logstore = "tyty_dcp_tpems"
        sls.query_sliced.return_value = {
            "rows": [
                {"topic": "ws_exam", "clean_path": "/qbank/ws/user/info", "hit_count": "6", "sample_masked": "139****0001", "sample_trace_id": "tr-p1", "first_seen": "2026-12-21 01:00:00", "last_seen": "2026-12-21 05:00:00"}
            ],
            "completed": True,
            "slices": 2,
            "partial_slices": 0,
            "error": None,
        }
        res = get_analyzer("phone_security").analyze(
            sls, _fake_business(),
            datetime(2026, 12, 15, 0, 0, 0), datetime(2026, 12, 22, 0, 0, 0),
            "1 = 1", {"security_phone_days": 1},
        )
        self.assertEqual(res["status"], "ok")
        cand = res["candidates"][0]
        self.assertEqual(cand["candidate_code"], "ENGLISH-S01")
        self.assertTrue(cand["title"].startswith("[日志巡检-敏感信息]"))
        # 完整 1 天窗口
        self.assertEqual(cand["log_evidence"]["query_start"], "2026-12-21T00:00:00")
        self.assertEqual(cand["log_evidence"]["query_end"], "2026-12-22T00:00:00")


class TokenSurgeAnalyzerTests(SimpleTestCase):
    def test_mad_baseline_and_consecutive_hour_merge(self):
        fp = "a" * 64
        start_dt = datetime(2026, 12, 21, 0, 0, 0)
        end_dt = datetime(2026, 12, 22, 0, 0, 0)
        # 22 个正常小时（10 次/小时），2 个连续激增小时（500、800 次/小时）
        baseline_rows = []
        for h in range(24):
            cnt = 500 if h == 10 else (800 if h == 11 else 10)
            baseline_rows.append({"token_fp": fp, "hour_bucket": f"2026-12-21 {h:02d}:00:00", "request_cnt": str(cnt)})
        candidate_rows = [
            {"token_fp": fp, "hour_bucket": "2026-12-21 10:00:00", "request_cnt": "500", "topic": "ws_exam", "sample_trace_id": "tr-10", "sample_time": "2026-12-21 10:30:00"},
            {"token_fp": fp, "hour_bucket": "2026-12-21 11:00:00", "request_cnt": "800", "topic": "ws_exam", "sample_trace_id": "tr-11", "sample_time": "2026-12-21 11:45:00"},
        ]
        settings = {"candidate_min": 100, "absolute_min": 200, "multiplier": 5.0, "mad_multiplier": 6.0, "candidate_limit": 100}
        events, total_events, truncated = build_token_events(candidate_rows, baseline_rows, start_dt, end_dt, settings)
        self.assertFalse(truncated)
        self.assertEqual(total_events, 1)
        ev = events[0]
        self.assertEqual(ev["start"], "2026-12-21T10:00:00")
        self.assertEqual(ev["end"], "2026-12-21T12:00:00")
        self.assertEqual(ev["peak_count"], 800)
        self.assertEqual(ev["baseline_median"], 10.0)
        self.assertEqual(ev["event_total"], 1300)
        self.assertEqual(ev["sample_trace_id"], "tr-11")

    def test_token_surge_analyzer_full_run(self):
        fp = "b" * 64
        sls = MagicMock()
        sls.project = "tyty"
        sls.logstore = "tyty_dcp_tpems"
        sls.query_sliced.side_effect = [
            {
                "rows": [
                    {"token_fp": fp, "hour_bucket": "2026-12-21 14:00:00", "request_cnt": "1200", "topic": "ws_exam", "sample_trace_id": "tr-k1", "sample_time": "2026-12-21 14:10:00"}
                ],
                "completed": True, "slices": 1, "partial_slices": 0, "truncated": False, "failed_ranges": [], "error": None,
            },
            {
                "rows": [
                    {"token_fp": fp, "hour_bucket": "2026-12-21 14:00:00", "request_cnt": "1200"},
                ],
                "completed": True, "slices": 1, "partial_slices": 0, "truncated": False, "failed_ranges": [], "error": None,
            },
            {
                "rows": [
                    {"token_fp": fp, "hour_bucket": "2026-12-21 14:00:00", "clean_path": "/qbank/ws/exam/list", "request_cnt": "1200"},
                ],
                "completed": True, "slices": 1, "partial_slices": 0, "truncated": False, "failed_ranges": [], "error": None,
            },
        ]
        res = get_analyzer("token_surge").analyze(
            sls, _fake_business(),
            datetime(2026, 12, 15, 0, 0, 0), datetime(2026, 12, 22, 0, 0, 0),
            "1 = 1", {"security_token_days": 1},
        )
        self.assertEqual(res["status"], "ok")
        self.assertEqual(len(res["candidates"]), 1)
        cand = res["candidates"][0]
        self.assertEqual(cand["candidate_code"], "ENGLISH-K01")
        self.assertEqual(cand["priority"], "P1")
        self.assertTrue(cand["title"].startswith("[日志巡检-Token激增]"))
        self.assertIn(fp[:16], cand["title"])
        self.assertEqual(cand["log_evidence"]["api_url"], "/qbank/ws/exam/list")
        # 校验已启用索引预过滤与按小时切片参数
        first_kwargs = sls.query_sliced.call_args_list[0].kwargs
        self.assertEqual(first_kwargs["search"], "Duration > 0")
        self.assertEqual(first_kwargs["max_slice_s"], 3600)
        self.assertEqual(first_kwargs["min_slice_s"], 900)
        self.assertEqual(first_kwargs["max_workers"], 4)
        self.assertTrue(first_kwargs["align_to_hour"])

    def test_token_surge_skips_baseline_when_no_token_reaches_absolute_min(self):
        fp = "c" * 64
        sls = MagicMock()
        sls.project = "tyty"
        sls.logstore = "tyty_dcp_tpems"
        # 仅 150 次/小时（< absolute_min=200），且切片未亚小时拆分，应直接跳过第 2 遍基线查询
        sls.query_sliced.return_value = {
            "rows": [
                {"token_fp": fp, "hour_bucket": "2026-12-21 14:00:00", "request_cnt": "150", "topic": "ws_exam", "sample_trace_id": "tr-k2", "sample_time": "2026-12-21 14:10:00"}
            ],
            "completed": True, "slices": 24, "partial_slices": 0, "truncated": False, "failed_ranges": [], "error": None,
        }
        res = get_analyzer("token_surge").analyze(
            sls, _fake_business(),
            datetime(2026, 12, 21, 0, 0, 0), datetime(2026, 12, 22, 0, 0, 0),
            "1 = 1", {"security_token_days": 1},
        )
        self.assertEqual(res["status"], "ok")
        self.assertEqual(sls.query_sliced.call_count, 1)
        self.assertTrue(res["overview"]["baseline_skipped"])
        self.assertEqual(res["overview"]["qualifying_tokens"], 0)
        self.assertEqual(res["overview"]["partial_slices"], 0)
