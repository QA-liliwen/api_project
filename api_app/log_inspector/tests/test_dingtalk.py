# -*- coding: utf-8 -*-
"""单元测试：钉钉群机器人巡检摘要、可选加签与 Webhook 推送。"""
from datetime import timedelta
import os
from unittest.mock import MagicMock, patch
import urllib.parse

from django.test import TestCase
from django.utils import timezone

from api_app.log_inspector.log_dingtalk_service import (
    build_run_markdown,
    build_run_title,
    build_signed_url,
    notify_run_finished,
)
from api_app.models import DB_LogBusiness, DB_LogInspectionRun


class DingtalkServiceTests(TestCase):
    def setUp(self):
        self.biz = DB_LogBusiness.objects.create(
            name="习题-全环境",
            code="exam_dingtalk_test",
            default_qa_owner="吴燕",
            dingtalk_webhook="https://oapi.dingtalk.com/robot/send?access_token=mock-token",
        )
        now = timezone.now()
        self.run = DB_LogInspectionRun.objects.create(
            business=self.biz,
            trigger_type="scheduled",
            triggered_by="cron",
            status="partial",
            window_start=now - timedelta(days=7),
            window_end=now,
            section_statuses={
                "error": {"status": "ok", "count": 5, "elapsed_s": 2.1, "error": None},
                "timeout": {"status": "error", "count": 0, "elapsed_s": 1.0, "error": "SLS timeout"},
            },
            timing={"total_elapsed_s": 3.1},
            error_message="[timeout] SLS timeout",
        )

    def test_build_run_title_and_markdown_include_keyword_and_link(self):
        with patch.dict(os.environ, {"LOG_INSPECTOR_BASE_URL": "http://172.16.1.10:8000"}):
            title = build_run_title(self.run)
            md = build_run_markdown(self.run)
        self.assertIn("日志巡检", title)
        self.assertIn("习题-全环境", md)
        self.assertIn("部分完成", md)
        self.assertIn("报错 Bug", md)
        self.assertNotIn("归属测试", md)
        expected_end = timezone.localtime(self.run.window_end).strftime("%Y-%m-%d %H:%M")
        self.assertIn(expected_end, md)
        self.assertIn(f"http://172.16.1.10:8000/log_inspector/?business={self.biz.id}", md)

    def test_build_signed_url_with_and_without_secret(self):
        base = "https://oapi.dingtalk.com/robot/send?access_token=abc"
        self.assertEqual(build_signed_url(base, ""), base)

        signed = build_signed_url(base, "SECtestsecret", timestamp_ms=1700000000000)
        parsed = urllib.parse.urlparse(signed)
        qs = urllib.parse.parse_qs(parsed.query)
        self.assertEqual(qs["access_token"], ["abc"])
        self.assertEqual(qs["timestamp"], ["1700000000000"])
        self.assertTrue(qs["sign"][0])

    def test_notify_run_finished_posts_markdown_payload(self):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"errcode": 0, "errmsg": "ok"}
        with patch("api_app.log_inspector.log_dingtalk_service.requests.post", return_value=mock_resp) as mock_post:
            ok, msg = notify_run_finished(self.run, base_url="http://172.16.1.10:8000")
        self.assertTrue(ok)
        self.assertEqual(msg, "钉钉推送成功")
        mock_post.assert_called_once()
        sent_payload = mock_post.call_args.kwargs["json"]
        self.assertEqual(sent_payload["msgtype"], "markdown")
        self.assertIn("日志巡检", sent_payload["markdown"]["title"])
        self.assertIn(
            f"http://172.16.1.10:8000/log_inspector/?business={self.biz.id}",
            sent_payload["markdown"]["text"],
        )

    def test_notify_run_finished_uses_secret_when_configured(self):
        self.biz.dingtalk_secret = "SECmock123"
        self.biz.save(update_fields=["dingtalk_secret"])
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"errcode": 0, "errmsg": "ok"}
        with patch("api_app.log_inspector.log_dingtalk_service.requests.post", return_value=mock_resp) as mock_post:
            ok, msg = notify_run_finished(self.run)
        self.assertTrue(ok)
        called_url = mock_post.call_args.args[0]
        self.assertIn("timestamp=", called_url)
        self.assertIn("sign=", called_url)

    def test_notify_run_finished_handles_dingtalk_errcode(self):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"errcode": 310000, "errmsg": "keywords not in content"}
        with patch("api_app.log_inspector.log_dingtalk_service.requests.post", return_value=mock_resp):
            ok, msg = notify_run_finished(self.run)
        self.assertFalse(ok)
        self.assertIn("keywords not in content", msg)
