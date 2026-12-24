# -*- coding: utf-8 -*-
"""Step 5 单元测试：TAPD 提单服务与 9 个 HTTP 接口。"""
from datetime import timedelta
import json
from unittest.mock import MagicMock, patch

from django.test import TestCase
from django.utils import timezone

from api_app.models import (
    DB_LogBugCandidate,
    DB_LogBusiness,
    DB_LogInspectionRun,
    DB_LogTapdSubmitLog,
)


class LogInspectorApiTests(TestCase):
    def setUp(self):
        self.biz = DB_LogBusiness.objects.create(
            name="习题-测试",
            code="exam_test",
            sls_project="tyty",
            sls_logstore="tyty_dcp_tpems",
            default_dev_owner="张三",
            default_qa_owner="吴燕",
            tapd_workspace_id="67615724",
            tapd_iteration_id="iter_001",
            tapd_iteration_name="2026-12迭代",
        )
        now = timezone.now()
        self.old_run = DB_LogInspectionRun.objects.create(
            business=self.biz,
            status="success",
            window_start=now - timedelta(days=14),
            window_end=now - timedelta(days=7),
        )
        self.run = DB_LogInspectionRun.objects.create(
            business=self.biz,
            status="success",
            window_start=now - timedelta(days=7),
            window_end=now,
            section_statuses={"error": {"status": "ok", "count": 1, "elapsed_s": 1.2, "error": None}},
            timing={"error": 1.2, "total_elapsed_s": 1.2},
            overview_data={"error": {"top_interface_count": 1}},
        )
        # 历史批次已提单同指纹，用于验证历史标签回显
        DB_LogBugCandidate.objects.create(
            run=self.old_run,
            business=self.biz,
            scope_type="error",
            fingerprint="error:samefp",
            candidate_code="EXAM_TEST-E01",
            priority="P1",
            title="[报错] 旧批次同问题",
            review_status="submitted",
            tapd_bug_id="11676157240010001",
        )
        self.cand = DB_LogBugCandidate.objects.create(
            run=self.run,
            business=self.biz,
            scope_type="error",
            fingerprint="error:samefp",
            candidate_code="EXAM_TEST-E01",
            priority="P1",
            title="[报错][ws saveOrUpdate] 接口ERROR 30次",
            problem="接口报错",
            expected="正常",
            actual="报错30次",
            review_status="pending",
        )

    def _post_json(self, url, payload):
        return self.client.post(url, data=json.dumps(payload), content_type="application/json")

    def test_business_crud_endpoints(self):
        # 1. list
        r = self.client.get("/api/log_inspector/businesses/").json()
        self.assertEqual(r["code"], 0)
        self.assertEqual(len(r["data"]["businesses"]), 1)
        self.assertEqual(len(r["data"]["scope_registry"]), 5)

        # 2. create
        r2 = self._post_json("/api/log_inspector/businesses/save/", {
            "name": "英语",
            "code": "english",
            "sls_project": "tyty",
            "sls_logstore": "tyty_dcp_tpems",
            "subject_envs": ["ws", "gs", "ts"],
            "default_dev_owner": "李四",
            "default_qa_owner": "吴燕",
            "tapd_workspace_id": "67615724",
        }).json()
        self.assertEqual(r2["code"], 0)
        new_id = r2["data"]["id"]

        # 3. delete (soft)
        r3 = self._post_json("/api/log_inspector/businesses/delete/", {"id": new_id}).json()
        self.assertEqual(r3["code"], 0)
        self.assertTrue(DB_LogBusiness.objects.get(id=new_id).is_del)

    def test_runs_list_detail_and_trigger(self):
        r_list = self.client.get(f"/api/log_inspector/runs/?business_id={self.biz.id}").json()
        self.assertEqual(r_list["code"], 0)
        self.assertEqual(len(r_list["data"]["runs"]), 2)

        r_detail = self.client.get(f"/api/log_inspector/runs/detail/?run_id={self.run.id}").json()
        self.assertEqual(r_detail["code"], 0)
        self.assertEqual(r_detail["data"]["scope_counts"]["error"]["pending"], 1)

        fake_run = DB_LogInspectionRun(id=999, business=self.biz, status="running",
                                       window_start=self.run.window_start, window_end=self.run.window_end)
        with patch("api_app.log_inspector.log_views.trigger_async", return_value=fake_run) as mock_trig:
            r_trig = self._post_json("/api/log_inspector/runs/trigger/", {"business_id": self.biz.id, "window_days": 7}).json()
            self.assertEqual(r_trig["code"], 0)
            self.assertEqual(r_trig["data"]["run_id"], 999)
            mock_trig.assert_called_once()

    def test_candidates_history_tag_and_ignore_restore(self):
        r = self.client.get(
            f"/api/log_inspector/candidates/?run_id={self.run.id}&scope_type=error&review_status=pending"
        ).json()
        self.assertEqual(r["code"], 0)
        self.assertEqual(len(r["data"]["candidates"]), 1)
        hist = r["data"]["candidates"][0]["history_tag"]
        self.assertIsNotNone(hist)
        self.assertEqual(hist["review_status"], "submitted")
        self.assertEqual(hist["tapd_bug_id"], "11676157240010001")

        # 忽略
        r_ign = self._post_json("/api/log_inspector/candidates/ignore/", {
            "id": self.cand.id,
            "review_status": "ignored",
            "ignore_reason": "运维噪声",
        }).json()
        self.assertEqual(r_ign["code"], 0)
        self.cand.refresh_from_db()
        self.assertEqual(self.cand.review_status, "ignored")
        self.assertEqual(self.cand.ignore_reason, "运维噪声")

        # 恢复待处理
        r_res = self._post_json("/api/log_inspector/candidates/ignore/", {
            "id": self.cand.id,
            "review_status": "pending",
        }).json()
        self.assertEqual(r_res["code"], 0)
        self.cand.refresh_from_db()
        self.assertEqual(self.cand.review_status, "pending")

    def test_submit_tapd_creates_audit_log_and_updates_candidate(self):
        mock_client = MagicMock()
        mock_client.create_bug.return_value = {
            "status": 1,
            "data": {"Bug": {"id": "11676157240099999", "title": self.cand.title}},
        }
        with patch("api_app.log_inspector.log_tapd_service.TapdClient", return_value=mock_client):
            r = self._post_json("/api/log_inspector/candidates/submit_tapd/", {
                "workspace_id": "67615724",
                "submitted_by": "吴燕",
                "bugs": [{
                    "candidate_id": self.cand.id,
                    "title": self.cand.title,
                    "description": "<div>问题详情</div>",
                    "priority_label": "P1",
                    "current_owner": "张三",
                    "iteration_id": "iter_001",
                }],
            }).json()

        self.assertEqual(r["code"], 0)
        self.assertEqual(r["data"]["success_count"], 1)
        self.assertEqual(r["data"]["results"][0]["bug_id"], "11676157240099999")

        self.cand.refresh_from_db()
        self.assertEqual(self.cand.review_status, "submitted")
        self.assertEqual(self.cand.tapd_bug_id, "11676157240099999")

        audit = DB_LogTapdSubmitLog.objects.filter(candidate=self.cand).first()
        self.assertIsNotNone(audit)
        self.assertTrue(audit.is_success)
        self.assertEqual(audit.tapd_bug_id, "11676157240099999")
        self.assertEqual(audit.submitted_by, "吴燕")

    def test_tapd_short_iteration_id_and_404_detail(self):
        from api_app.log_inspector.log_tapd_service import TapdClient, _normalize_iteration_id

        self.assertEqual(_normalize_iteration_id("001000555", "67615724"), "1167615724001000555")
        self.assertEqual(_normalize_iteration_id("1000555", "67615724"), "1167615724001000555")
        self.assertEqual(_normalize_iteration_id("1167615724001000555", "67615724"), "1167615724001000555")
        self.assertEqual(_normalize_iteration_id("iter_001", "67615724"), "iter_001")

        mock_resp = MagicMock(status_code=404)
        mock_resp.json.return_value = {
            "status": 404,
            "data": "",
            "info": "The Iteration 001000555 not exist or not in workspace 67615724",
        }
        client = TapdClient("67615724", bearer_token="tok")
        with patch("api_app.log_inspector.log_tapd_service.requests.post", return_value=mock_resp):
            with self.assertRaises(RuntimeError) as ctx:
                client.create_bug(title="测试", iteration_id="1167615724001000999")
        self.assertIn("not exist or not in workspace 67615724", str(ctx.exception))

    def test_submit_tapd_uses_tester_token_and_sets_te_and_reporter(self):
        r_biz = self.client.get("/api/log_inspector/businesses/").json()
        self.assertEqual(r_biz["data"]["tapd_options"]["testers"], ["吴燕", "李力文"])
        self.assertEqual(r_biz["data"]["tapd_options"]["owners"], ["宛超"])

        mock_client = MagicMock()
        mock_client.create_bug.return_value = {
            "status": 1,
            "data": {"Bug": {"id": "11676157240088888", "title": self.cand.title}},
        }
        with patch.dict(
            "os.environ",
            {"TAPD_BEARER_TOKEN": "tok_wuyan", "TAPD_BEARER_TOKEN_LILIWEN": "tok_liliwen"},
        ), patch("api_app.log_inspector.log_tapd_service.TapdClient", return_value=mock_client) as mock_cls:
            r = self._post_json("/api/log_inspector/candidates/submit_tapd/", {
                "workspace_id": "67615724",
                "bugs": [{
                    "candidate_id": self.cand.id,
                    "title": self.cand.title,
                    "description": "<div>问题详情</div>",
                    "priority_label": "P1",
                    "tester": "李力文",
                    "current_owner": "宛超",
                    "iteration_id": "001000555",
                }],
            }).json()

        self.assertEqual(r["code"], 0)
        self.assertEqual(r["data"]["success_count"], 1)
        mock_cls.assert_called_once_with("67615724", bearer_token="tok_liliwen")
        sent_fields = mock_client.create_bug.call_args.kwargs
        self.assertEqual(sent_fields["te"], "李力文")
        self.assertEqual(sent_fields["reporter"], "李力文")
        self.assertEqual(sent_fields["current_owner"], "宛超")
        self.assertEqual(sent_fields["iteration_id"], "1167615724001000555")
        audit = DB_LogTapdSubmitLog.objects.filter(candidate=self.cand).order_by("-id").first()
        self.assertEqual(audit.submitted_by, "李力文")

        # 删除提单记录：重置为 pending、清空 tapd_bug_id 并清理审计日志
        r_clr = self._post_json("/api/log_inspector/candidates/clear_submit/", {"id": self.cand.id}).json()
        self.assertEqual(r_clr["code"], 0)
        self.cand.refresh_from_db()
        self.assertEqual(self.cand.review_status, "pending")
        self.assertEqual(self.cand.tapd_bug_id, "")
        self.assertEqual(DB_LogTapdSubmitLog.objects.filter(candidate=self.cand).count(), 0)

        # 验证历史标签携带 candidate_id，可删除历史提单记录
        r_list = self.client.get(f"/api/log_inspector/candidates/?run_id={self.run.id}&scope_type=error&review_status=pending").json()
        hist = r_list["data"]["candidates"][0]["history_tag"]
        self.assertIsNotNone(hist["candidate_id"])
        r_clr_hist = self._post_json("/api/log_inspector/candidates/clear_submit/", {"id": hist["candidate_id"]}).json()
        self.assertEqual(r_clr_hist["code"], 0)
        r_list2 = self.client.get(f"/api/log_inspector/candidates/?run_id={self.run.id}&scope_type=error&review_status=pending").json()
        self.assertIsNone(r_list2["data"]["candidates"][0]["history_tag"])

    def test_generate_curl_from_sls_log_and_sanitization(self):
        from api_app.log_inspector.analyzers.analyzer_base import build_sample_curl

        # 1. POST JSON（自动解包 AOP 数组、脱敏手机号、不输出真实 Token）
        post_curl = build_sample_curl({
            "HttpMethod": "POST",
            "RequestUrl": "https://exam-jh-service/qbank/jh/exam/exercises/submit",
            "URI": "/qbank/jh/exam/exercises/submit",
            "ContentType": "application/json",
            "InstId": "770337",
            "ServerId": "78",
            "Token": "real-secret-token-should-not-appear",
            "UserAgent": "IOS/5.6.89",
            "RequestBody": '[{"examCode":"abc","phone":"13812345678"}]',
        })
        self.assertIn("curl -X POST 'https://api1.lingshi.com/qbank/jh/exam/exercises/submit'", post_curl)
        self.assertIn("-H 'instid: 770337'", post_curl)
        self.assertIn("-H 'token: <TOKEN>'", post_curl)
        self.assertIn("--data-raw '{\"examCode\": \"abc\", \"phone\": \"138****5678\"}'", post_curl)
        self.assertNotIn("real-secret-token", post_curl)
        self.assertNotIn("13812345678", post_curl)

        # 2. GET 请求：不加 --data-raw，入参值附注释
        get_curl = build_sample_curl({
            "HttpMethod": "GET",
            "RequestUrl": "https://exam-es-service/qbank/es/exam/question/config",
            "RequestBody": "[802,21960111]",
        })
        self.assertIn("curl -X GET 'https://api1.lingshi.com/qbank/es/exam/question/config'", get_curl)
        self.assertNotIn("--data-raw", get_curl)
        self.assertIn("[802,21960111]", get_curl)

        # 3. 接口按 candidate_id 实时生成并写回 log_evidence.sample_curl
        self.cand.log_evidence = {"trace_id": "tr-curl-1", "api_url": "https://exam-jh-service/qbank/jh/exam/exercises/submit"}
        self.cand.save(update_fields=["log_evidence"])
        mock_sls = MagicMock()
        mock_sls.fetch_raw_logs_by_traces.return_value = {
            "tr-curl-1": {
                "HttpMethod": "POST",
                "RequestUrl": "https://exam-jh-service/qbank/jh/exam/exercises/submit",
                "InstId": "770337",
                "ServerId": "78",
                "RequestBody": '[{"taskId":123}]',
            }
        }
        with patch("api_app.log_inspector.log_views.SLSClient.from_business", return_value=mock_sls):
            r = self._post_json("/api/log_inspector/candidates/generate_curl/", {"id": self.cand.id}).json()
        self.assertEqual(r["code"], 0)
        self.assertIn("--data-raw '{\"taskId\": 123}'", r["data"]["curl"])
        self.cand.refresh_from_db()
        self.assertEqual(self.cand.log_evidence.get("sample_curl"), r["data"]["curl"])
