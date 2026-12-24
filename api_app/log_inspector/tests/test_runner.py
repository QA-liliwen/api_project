# -*- coding: utf-8 -*-
"""Step 4 单元测试：巡检编排引擎（runner.py）与管理命令（run_log_inspection）。"""
from datetime import timedelta
from io import StringIO
from unittest.mock import MagicMock, patch

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from api_app.log_inspector.log_runner import (
    STALE_RUNNING_MINUTES,
    InspectionAlreadyRunningError,
    run_business_inspection,
)
from api_app.models import DB_LogBugCandidate, DB_LogBusiness, DB_LogInspectionRun


def _make_mock_sls():
    sls = MagicMock()
    sls.project = "tyty"
    sls.logstore = "tyty_dcp_tpems"
    sls.query_sql.return_value = {
        "rows": [
            {
                "clean_path": "https://exam.lingshi.com/qbank/ws/exam/saveOrUpdate",
                "error_cnt": "25",
                "timeout_cnt": "5",
                "total": "100",
                "timeout_rate": "5.0",
                "p50": "500",
                "p90": "2000",
                "max_time": "80000",
                "slowest_trace_id": "tr-t1",
                "topic": "ws_exam",
                "slowest_time": "2026-12-21 10:00:00",
                "message": "NPE",
                "error_family_cnt": "20",
                "location": "ExamService.java:88",
                "sample_throwable": "NullPointerException",
                "sample_trace_id": "tr-e1",
                "sample_time": "2026-12-21 10:00:00",
            }
        ],
        "completed": True,
        "error": None,
    }
    sls.query_sliced.return_value = {
        "rows": [],
        "completed": True,
        "slices": 1,
        "partial_slices": 0,
        "truncated": False,
        "failed_ranges": [],
        "error": None,
    }
    return sls


class RunnerTests(TestCase):
    def setUp(self):
        self.biz = DB_LogBusiness.objects.create(
            name="测试业务-习题",
            code="test_exam",
            sls_project="tyty",
            sls_logstore="tyty_dcp_tpems",
            enabled_scopes=["error", "timeout"],
            tapd_workspace_id="67615724",
        )

    def test_run_business_inspection_writes_run_and_candidates(self):
        run = run_business_inspection(
            self.biz,
            trigger_type="manual",
            triggered_by="tester",
            window_days=7,
            sls_client=_make_mock_sls(),
        )
        self.assertEqual(run.status, "success")
        self.assertIsNotNone(run.finished_at)
        self.assertEqual(run.section_statuses["error"]["status"], "ok")
        self.assertEqual(run.section_statuses["timeout"]["status"], "ok")
        self.assertIn("total_elapsed_s", run.timing)
        self.assertEqual(DB_LogBugCandidate.objects.filter(run=run).count(), 2)

    def test_reentrant_lock_blocks_concurrent_run_and_releases_stale(self):
        now = timezone.now()
        active_run = DB_LogInspectionRun.objects.create(
            business=self.biz,
            status="running",
            window_start=now - timedelta(days=7),
            window_end=now,
        )
        with self.assertRaises(InspectionAlreadyRunningError):
            run_business_inspection(self.biz, sls_client=_make_mock_sls())

        # 将该 running 记录模拟为超过阈值卡死，应自动释放并允许新任务执行
        stale_time = now - timedelta(minutes=STALE_RUNNING_MINUTES + 5)
        DB_LogInspectionRun.objects.filter(id=active_run.id).update(started_at=stale_time)
        new_run = run_business_inspection(self.biz, sls_client=_make_mock_sls())
        active_run.refresh_from_db()
        self.assertEqual(active_run.status, "failed")
        self.assertEqual(new_run.status, "success")

    def test_partial_status_when_one_analyzer_fails(self):
        sls = _make_mock_sls()
        # error 查 2 次（榜单 + 证据）成功，timeout 第 3 次抛异常
        ok_resp = sls.query_sql.return_value
        sls.query_sql.side_effect = [ok_resp, ok_resp, RuntimeError("SLS timeout")]
        run = run_business_inspection(self.biz, sls_client=sls)
        self.assertEqual(run.status, "partial")
        self.assertEqual(run.section_statuses["error"]["status"], "ok")
        self.assertEqual(run.section_statuses["timeout"]["status"], "error")
        self.assertIn("SLS timeout", run.error_message)
        self.assertEqual(DB_LogBugCandidate.objects.filter(run=run, scope_type="error").count(), 1)

    def test_management_command_runs_specified_business(self):
        out = StringIO()
        with patch("api_app.log_inspector.log_runner.SLSClient.from_business", return_value=_make_mock_sls()):
            call_command("run_log_inspection", "--business", "test_exam", "--days", "3", stdout=out)
        output = out.getvalue()
        self.assertIn("完成：run_id=", output)
        self.assertIn("status=success", output)
        self.assertEqual(DB_LogInspectionRun.objects.filter(business=self.biz).count(), 1)

    def test_custom_window_hours_and_selected_scopes(self):
        run = run_business_inspection(
            self.biz,
            trigger_type="manual",
            triggered_by="tester",
            window_hours=1,
            scopes=["error"],
            sls_client=_make_mock_sls(),
        )
        self.assertEqual(run.status, "success")
        self.assertEqual(int((run.window_end - run.window_start).total_seconds()), 3600)
        self.assertEqual(list(run.section_statuses.keys()), ["error"])
        self.assertEqual(DB_LogBugCandidate.objects.filter(run=run).count(), 1)
