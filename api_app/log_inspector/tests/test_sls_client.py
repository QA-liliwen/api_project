# -*- coding: utf-8 -*-
"""Step 2 单元测试：脱敏工具与 SLSClient（mock LogClient）。"""
from types import SimpleNamespace
from unittest.mock import MagicMock

from django.test import SimpleTestCase

from api_app.log_inspector.log_sanitize import mask_phone_text, sanitize_log_text, sanitize_nested
from api_app.log_inspector.log_sls_client import (
    SLSClient,
    build_scope_clause,
    merge_search_filter,
)


class _FakeLogItem:
    def __init__(self, contents):
        self._contents = contents

    def get_contents(self):
        return self._contents


class _FakeResponse:
    def __init__(self, rows, completed=True):
        self._rows = [_FakeLogItem(r) for r in rows]
        self._completed = completed

    def get_logs(self):
        return self._rows

    def is_completed(self):
        return self._completed


class SanitizeTests(SimpleTestCase):
    def test_mask_phone_text(self):
        self.assertEqual(mask_phone_text("tel=13812345678 ok"), "tel=138****5678 ok")
        # 12 位数字不应误伤
        self.assertEqual(mask_phone_text("id=138123456789"), "id=138123456789")

    def test_sanitize_log_text_masks_secrets(self):
        raw = (
            "phone=13900001111 "
            "header=Bearer abc.def_123 "
            "jwt=eyJhbGciOiJIUzI1NiJ9.eyJ1c2VyIjoiMSJ9.sig123 "
            '{"password":"mypassword","token":"tok999"}'
        )
        out = sanitize_log_text(raw)
        self.assertIn("139****1111", out)
        self.assertNotIn("13900001111", out)
        self.assertIn("Bearer ***", out)
        self.assertNotIn("abc.def_123", out)
        self.assertIn("***JWT***", out)
        self.assertNotIn("mypassword", out)
        self.assertNotIn("tok999", out)

    def test_sanitize_nested(self):
        data = {"a": ["13812345678", {"token": "token=xyz123"}], "n": 42}
        out = sanitize_nested(data)
        self.assertEqual(out["a"][0], "138****5678")
        self.assertEqual(out["a"][1]["token"], "token=***")
        self.assertEqual(out["n"], 42)


class ScopeClauseTests(SimpleTestCase):
    def test_build_scope_clause_with_defaults_and_envs(self):
        biz = SimpleNamespace(
            topic_exclude_prefixes=[],
            topic_include_prefixes=["ws_"],
            subject_envs=["ws", "gs", "ts"],
        )
        clause = build_scope_clause(biz)
        self.assertIn("NOT regexp_like(coalesce(__topic__, ''), '^(vs2_|vs5_|vs6_|vs7_|xs_)')", clause)
        self.assertIn("regexp_like(coalesce(__topic__, ''), '^(ws_)')", clause)
        self.assertIn("IN ('ws', 'gs', 'ts')", clause)

    def test_merge_search_filter(self):
        self.assertEqual(merge_search_filter("level:ERROR", ""), "level:ERROR")
        self.assertEqual(
            merge_search_filter("level:ERROR", "NOT __topic__:demo_*"),
            "(level:ERROR) and (not __topic__:demo_*)",
        )


class SLSClientTests(SimpleTestCase):
    def test_query_sql_pagination_and_power_sql(self):
        mock_sdk = MagicMock()
        # 第一页满 2 条，第二页 1 条 -> 自动翻页并合并
        mock_sdk.get_logs.side_effect = [
            _FakeResponse([{"id": "1"}, {"id": "2"}], completed=True),
            _FakeResponse([{"id": "3"}], completed=True),
        ]
        cli = SLSClient(
            endpoint="cn-hangzhou.log.aliyuncs.com",
            project="tyty",
            logstore="tyty_dcp_tpems",
            extra_topic_filter="NOT __topic__:test_*",
            client=mock_sdk,
        )
        res = cli.query_sql(
            "2026-12-15T00:00:00",
            "2026-12-22T00:00:00",
            "SELECT * FROM log LIMIT 5",
            search="level:ERROR",
            limit=5,
            page_size=2,
        )
        self.assertTrue(res["completed"])
        self.assertIsNone(res["error"])
        self.assertEqual([r["id"] for r in res["rows"]], ["1", "2", "3"])
        self.assertEqual(mock_sdk.get_logs.call_count, 2)
        first_req = mock_sdk.get_logs.call_args_list[0][0][0]
        self.assertTrue(first_req.power_sql)
        self.assertIn("LIMIT 0, 2", first_req.get_query())
        self.assertIn("(level:ERROR) and (not __topic__:test_*)", first_req.get_query())

    def test_query_sliced_halves_on_incomplete_with_threads(self):
        mock_sdk = MagicMock()

        def _fake_get_logs(req):
            span = req.get_to() - req.get_from()
            # 超过 1 小时返回不完整，触发二分切片；<= 1 小时返回完整
            if span > 3600:
                return _FakeResponse([], completed=False)
            return _FakeResponse([{"span": span}], completed=True)

        mock_sdk.get_logs.side_effect = _fake_get_logs
        cli = SLSClient(project="tyty", logstore="tyty_dcp_tpems", client=mock_sdk)
        res = cli.query_sliced(
            "2026-12-21T00:00:00",
            "2026-12-21T04:00:00",
            "SELECT count(*) AS cnt FROM log",
            limit=50,
            min_slice_s=1800,
            max_workers=2,
        )
        self.assertTrue(res["completed"])
        self.assertEqual(res["partial_slices"], 0)
        # 4h -> 2h+2h -> 4x1h：共 1 + 2 + 4 = 7 次查询，收集到 4 个 1h 切片结果
        self.assertEqual(res["slices"], 7)
        self.assertEqual(len(res["rows"]), 4)

    def test_query_sliced_align_to_hour(self):
        mock_sdk = MagicMock()
        seen_ranges = []

        def _fake_get_logs(req):
            seen_ranges.append((req.get_from(), req.get_to()))
            return _FakeResponse([], completed=True)

        mock_sdk.get_logs.side_effect = _fake_get_logs
        cli = SLSClient(project="tyty", logstore="tyty_dcp_tpems", client=mock_sdk)
        res = cli.query_sliced(
            "2026-12-21T14:25:00",
            "2026-12-21T16:25:00",
            "SELECT count(*) AS cnt FROM log",
            limit=50,
            min_slice_s=900,
            max_slice_s=3600,
            max_workers=1,
            align_to_hour=True,
        )
        self.assertTrue(res["completed"])
        # 14:25~15:00 (2100s), 15:00~16:00 (3600s), 16:00~16:25 (1500s)
        spans = [b - a for a, b in seen_ranges]
        self.assertEqual(spans, [2100, 3600, 1500])
