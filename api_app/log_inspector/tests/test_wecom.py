# -*- coding: utf-8 -*-
"""Step 7 单元测试：企业微信巡检摘要与 Webhook 推送。"""
from datetime import timedelta
import os
from unittest.mock import MagicMock, patch

from django.test import TestCase
from django.utils import timezone

from api_app.log_inspector.log_wecom_service import build_run_markdown, notify_run_finished
from api_app.models import DB_LogBusiness, DB_LogInspectionRun


class WecomServiceTests(TestCase):
    def setUp(self):
        self.biz = DB_LogBusiness.objects.create(
            name="习题-全环境",
            code="exam_wecom_test",
            default_qa_owner="吴燕",
            wecom_group="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=mock-key",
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

    def test_build_run_markdown_includes_summary_and_link(self):
        with patch.dict(os.environ, {"LOG_INSPECTOR_BASE_URL": "http://172.16.1.10:8000"}):
            md = build_run_markdown(self.run)
        self.assertIn("习题-全环境", md)
        self.assertIn("部分完成", md)
        self.assertIn("报错 Bug", md)
        self.assertNotIn("归属测试", md)
        expected_end = timezone.localtime(self.run.window_end).strftime("%Y-%m-%d %H:%M")
        self.assertIn(expected_end, md)
        self.assertIn(f"http://172.16.1.10:8000/log_inspector/?business={self.biz.id}", md)

    def test_notify_run_finished_posts_webhook(self):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"errcode": 0, "errmsg": "ok"}
        with patch("api_app.log_inspector.log_wecom_service.requests.post", return_value=mock_resp) as mock_post:
            ok, msg = notify_run_finished(self.run, base_url="http://172.16.1.10:8000")
        self.assertTrue(ok)
        self.assertEqual(msg, "企微推送成功")
        mock_post.assert_called_once()
        sent_md = mock_post.call_args.kwargs["json"]["markdown"]["content"]
        self.assertIn(f"http://172.16.1.10:8000/log_inspector/?business={self.biz.id}", sent_md)
