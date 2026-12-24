# -*- coding: utf-8 -*-
"""定时任务模块单元测试：Cron/频率计算、内置调度 tick、防重入与 8 个 HTTP 接口。"""
from datetime import datetime, timedelta
import json
import os
from unittest.mock import MagicMock, patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone

from api_app.log_inspector.log_runner import InspectionAlreadyRunningError
from api_app.models import DB_LogBusiness, DB_LogInspectionRun, DB_ScheduledTask, DB_ScheduledTaskLog
from api_app.scheduler.sched_cron import (
    compute_next_run,
    describe_schedule,
    normalize_schedule,
    preview_next_runs,
)
from api_app.scheduler.sched_engine import tick_once


class CronUtilsTests(TestCase):
    def test_interval_daily_weekly_cron_calculations(self):
        tz = timezone.get_current_timezone()
        # 2026-12-23 (周三) 10:15 北京时间
        base = timezone.make_aware(datetime(2026, 12, 23, 10, 15, 0), tz)

        # 1. interval
        nxt_int = timezone.localtime(compute_next_run("interval", {"every": 30, "unit": "minutes"}, after=base))
        self.assertEqual(nxt_int.strftime("%Y-%m-%d %H:%M"), "2026-12-23 10:45")
        self.assertEqual(describe_schedule("interval", {"every": 30, "unit": "minutes"}), "每隔 30 分钟")

        # 2. daily multi-time
        nxt_day = timezone.localtime(compute_next_run("daily", {"times": ["09:00", "14:30", "18:00"]}, after=base))
        self.assertEqual(nxt_day.strftime("%Y-%m-%d %H:%M"), "2026-12-23 14:30")
        nxt_day2 = timezone.localtime(compute_next_run("daily", {"times": ["09:00"]}, after=base))
        self.assertEqual(nxt_day2.strftime("%Y-%m-%d %H:%M"), "2026-12-24 09:00")

        # 3. weekly (周一/周五 09:30 -> 下一次为周五 2026-12-25 09:30)
        nxt_wk = timezone.localtime(compute_next_run("weekly", {"days": [1, 5], "time": "09:30"}, after=base))
        self.assertEqual(nxt_wk.strftime("%Y-%m-%d %H:%M"), "2026-12-25 09:30")

        # 4. cron: */30 9-21 * * 1-5
        nxt_cron = timezone.localtime(compute_next_run("cron", {"expr": "*/30 9-21 * * 1-5"}, after=base))
        self.assertEqual(nxt_cron.strftime("%Y-%m-%d %H:%M"), "2026-12-23 10:30")

        # 5. preview 5 runs
        preview = preview_next_runs("cron", {"expr": "0 9 * * 1-5"}, count=5, after=base)
        self.assertEqual(len(preview), 5)
        self.assertEqual(preview[0], "2026-12-24 09:00")
        self.assertEqual(preview[1], "2026-12-25 09:00")
        # 跳过周末 26/27，下周一 28
        self.assertEqual(preview[2], "2026-12-28 09:00")

    def test_invalid_schedule_raises_value_error(self):
        with self.assertRaises(ValueError):
            normalize_schedule("cron", {"expr": "* * *"})
        with self.assertRaises(ValueError):
            normalize_schedule("daily", {"times": ["25:99"]})
        with self.assertRaises(ValueError):
            normalize_schedule("interval", {"every": 0, "unit": "minutes"})


class SchedulerEngineAndApiTests(TestCase):
    def setUp(self):
        self.biz = DB_LogBusiness.objects.create(
            name="习题-定时单测",
            code="exam_sched_test",
            sls_project="tyty",
            sls_logstore="tyty_dcp_tpems",
            enabled_scopes=["error", "timeout"],
            wecom_group="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=mock-sched",
            dingtalk_webhook="https://oapi.dingtalk.com/robot/send?access_token=mock-dt",
        )

    def _post_json(self, url, payload):
        return self.client.post(url, data=json.dumps(payload), content_type="application/json")

    def test_crud_preview_toggle_run_now_and_logs(self):
        # 1. meta
        r_meta = self.client.get("/api/schedules/meta/").json()
        self.assertEqual(r_meta["code"], 0)
        self.assertEqual(len(r_meta["data"]["businesses"]), 1)
        self.assertTrue(r_meta["data"]["businesses"][0]["has_wecom"])
        self.assertTrue(r_meta["data"]["businesses"][0]["has_dingtalk"])

        # 2. preview
        r_prev = self._post_json("/api/schedules/preview/", {
            "schedule_mode": "interval",
            "schedule_config": {"every": 15, "unit": "minutes"},
            "count": 5,
        }).json()
        self.assertEqual(r_prev["code"], 0)
        self.assertEqual(len(r_prev["data"]["next_runs"]), 5)

        # 3. save (create)
        r_save = self._post_json("/api/schedules/save/", {
            "name": "每30分钟巡检",
            "task_type": "log_inspector",
            "description": "核心报错监控",
            "schedule_mode": "interval",
            "schedule_config": {"every": 30, "unit": "minutes"},
            "task_params": {
                "business_id": self.biz.id,
                "subject": "english",
                "window_hours": 24,
                "scopes": ["error"],
            },
            "overlap_policy": "skip",
            "is_enabled": True,
        }).json()
        self.assertEqual(r_save["code"], 0)
        task_id = r_save["data"]["id"]
        self.assertTrue(r_save["data"]["is_enabled"])
        self.assertTrue(bool(r_save["data"]["next_run_at"]))

        # 4. list
        r_list = self.client.get("/api/schedules/list/?enabled=true").json()
        self.assertEqual(r_list["code"], 0)
        self.assertEqual(len(r_list["data"]["tasks"]), 1)

        # 5. toggle off -> on
        r_off = self._post_json("/api/schedules/toggle/", {"id": task_id, "is_enabled": False}).json()
        self.assertEqual(r_off["code"], 0)
        self.assertFalse(r_off["data"]["is_enabled"])
        self.assertEqual(r_off["data"]["next_run_at"], "")

        r_on = self._post_json("/api/schedules/toggle/", {"id": task_id, "is_enabled": True}).json()
        self.assertEqual(r_on["code"], 0)
        self.assertTrue(r_on["data"]["is_enabled"])
        self.assertTrue(bool(r_on["data"]["next_run_at"]))

        # 6. run_now (mock dispatch_task_async)
        fake_log = DB_ScheduledTaskLog.objects.create(
            task_id=task_id,
            trigger_type="manual",
            status="running",
            message="正在执行中…",
        )
        with patch("api_app.scheduler.sched_views.dispatch_task_async", return_value=fake_log) as mock_disp:
            r_run = self._post_json("/api/schedules/run_now/", {"id": task_id}).json()
            self.assertEqual(r_run["code"], 0)
            self.assertEqual(r_run["data"]["log"]["id"], fake_log.id)
            mock_disp.assert_called_once()

        # 7. logs
        r_logs = self.client.get(f"/api/schedules/logs/?task_id={task_id}").json()
        self.assertEqual(r_logs["code"], 0)
        self.assertEqual(len(r_logs["data"]["logs"]), 1)

        # 8. delete (soft)
        r_del = self._post_json("/api/schedules/delete/", {"id": task_id}).json()
        self.assertEqual(r_del["code"], 0)
        task = DB_ScheduledTask.objects.get(id=task_id)
        self.assertTrue(task.is_del)
        self.assertFalse(task.is_enabled)

    def test_tick_once_executes_due_task_and_handles_overlap_skip(self):
        now = timezone.now()
        task = DB_ScheduledTask.objects.create(
            name="到期巡检任务",
            task_type="log_inspector",
            schedule_mode="interval",
            schedule_config={"every": 30, "unit": "minutes"},
            task_params={
                "business_id": self.biz.id,
                "subject": "all",
                "window_hours": 1,
                "scopes": ["error"],
            },
            overlap_policy="skip",
            is_enabled=True,
            next_run_at=now - timedelta(minutes=1),
        )

        fake_run = DB_LogInspectionRun.objects.create(
            business=self.biz,
            trigger_type="scheduled",
            status="success",
            window_start=now - timedelta(hours=1),
            window_end=now,
            section_statuses={"error": {"status": "ok", "count": 2, "elapsed_s": 1.1, "error": None}},
            timing={"total_elapsed_s": 1.1},
            overview_data={
                "wecom_notify": {"ok": True, "message": "企微推送成功"},
                "dingtalk_notify": {"ok": True, "message": "钉钉推送成功"},
            },
        )
        with patch("api_app.scheduler.sched_executors.run_business_inspection", return_value=fake_run) as mock_inspect:
            logs = tick_once(now=now, run_sync=True)

        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0].status, "success")
        self.assertEqual(logs[0].target_run_ids.get("inspection_run_id"), fake_run.id)
        mock_inspect.assert_called_once()
        self.assertTrue(mock_inspect.call_args.kwargs["notify_wecom"])
        self.assertTrue(mock_inspect.call_args.kwargs["notify_dingtalk"])
        self.assertIn("钉钉：钉钉推送成功", logs[0].message)

        task.refresh_from_db()
        self.assertEqual(task.last_status, "success")
        self.assertGreater(task.next_run_at, now)

        # 模拟业务正在巡检中 -> 优雅跳过
        task.next_run_at = now - timedelta(seconds=5)
        task.save(update_fields=["next_run_at"])
        with patch(
            "api_app.scheduler.sched_executors.run_business_inspection",
            side_effect=InspectionAlreadyRunningError(fake_run.id),
        ):
            logs2 = tick_once(now=now, run_sync=True)
        self.assertEqual(len(logs2), 1)
        self.assertEqual(logs2[0].status, "skipped")

    def test_custom_script_upload_save_and_execute(self):
        from api_app.scheduler.sched_executors import SCHEDULE_SCRIPTS_DIR

        # 1. 拒绝非法后缀
        bad_file = SimpleUploadedFile("evil.exe", b"mz", content_type="application/octet-stream")
        r_bad = self.client.post("/api/schedules/upload_script/", {"file": bad_file}).json()
        self.assertEqual(r_bad["code"], -1)

        # 2. 上传合法 .py 脚本
        py_code = b"import sys\nprint('HELLO_SCHED', ' '.join(sys.argv[1:]))\n"
        good_file = SimpleUploadedFile("demo_job.py", py_code, content_type="text/x-python")
        r_up = self.client.post("/api/schedules/upload_script/", {"file": good_file}).json()
        self.assertEqual(r_up["code"], 0)
        stored = r_up["data"]["script_filename"]
        stored_path = os.path.join(SCHEDULE_SCRIPTS_DIR, stored)
        self.assertTrue(os.path.isfile(stored_path))

        try:
            # 3. 保存自定义脚本定时任务
            r_save = self._post_json("/api/schedules/save/", {
                "name": "自定义Python脚本任务",
                "task_type": "custom_script",
                "schedule_mode": "interval",
                "schedule_config": {"every": 10, "unit": "minutes"},
                "task_params": {
                    "script_filename": stored,
                    "original_filename": "demo_job.py",
                    "args": "--env test",
                    "timeout_minutes": 5,
                },
                "is_enabled": True,
            }).json()
            self.assertEqual(r_save["code"], 0)
            task_id = r_save["data"]["id"]
            self.assertEqual(r_save["data"]["target_summary"]["original_filename"], "demo_job.py")

            # 4. 触发到期执行并校验真实子进程输出
            now = timezone.now()
            DB_ScheduledTask.objects.filter(id=task_id).update(next_run_at=now - timedelta(seconds=5))
            logs = tick_once(now=now, run_sync=True)
            self.assertEqual(len(logs), 1)
            self.assertEqual(logs[0].status, "success")
            self.assertIn("HELLO_SCHED --env test", logs[0].message)
            self.assertEqual(logs[0].summary.get("returncode"), 0)

            # 5. 按类型筛选列表
            r_list = self.client.get("/api/schedules/list/?task_type=custom_script").json()
            self.assertEqual(len(r_list["data"]["tasks"]), 1)
        finally:
            if os.path.isfile(stored_path):
                os.remove(stored_path)
