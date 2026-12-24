# -*- coding: utf-8 -*-
"""TAPD 提单服务：调用 https://api.tapd.cn/bugs（Bearer Token）并落库 DB_LogTapdSubmitLog 审计。"""
import json
import requests

from api_app.models import DB_LogBugCandidate, DB_LogTapdSubmitLog

from .log_defaults import DEFAULT_TAPD_TESTERS
from .log_sanitize import sanitize_log_text
from .log_sls_client import _read_env_credential

TAPD_API_BASE = "https://api.tapd.cn"


def _parse_tester_tokens_override():
    """支持环境变量/.env 中通过 TAPD_TESTER_TOKENS 配置覆盖（JSON 或 姓名:token,姓名:token）。"""
    raw = _read_env_credential("TAPD_TESTER_TOKENS").strip()
    if not raw:
        return {}
    if raw.startswith("{"):
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                return {str(k).strip(): str(v).strip() for k, v in obj.items() if str(k).strip() and str(v).strip()}
        except ValueError:
            return {}
    mapping = {}
    for part in raw.split(","):
        if ":" in part:
            name, tok = part.split(":", 1)
            if name.strip() and tok.strip():
                mapping[name.strip()] = tok.strip()
    return mapping


def resolve_tapd_token_for_tester(tester_name=""):
    """根据测试人员姓名解析对应的 TAPD Bearer Token；未指定时回退默认 TAPD_BEARER_TOKEN。"""
    name = str(tester_name or "").strip()
    if name:
        overrides = _parse_tester_tokens_override()
        if name in overrides:
            return overrides[name]
        for item in DEFAULT_TAPD_TESTERS:
            if item["name"] == name:
                token = _read_env_credential(item["token_env"]).strip()
                if not token:
                    raise RuntimeError(f"未配置测试人员「{name}」对应的 TAPD Token（环境变量 {item['token_env']}）")
                return token
    token = _read_env_credential("TAPD_BEARER_TOKEN").strip()
    if not token:
        raise RuntimeError("TAPD 凭证未设置：请配置环境变量 TAPD_BEARER_TOKEN")
    return token


def _normalize_iteration_id(iteration_id, workspace_id):
    """兼容 TAPD 短迭代 ID（如 001000555 / 1000555），自动补全为 11 + workspace_id + 9位短ID。"""
    raw = str(iteration_id or "").strip()
    ws = str(workspace_id or "").strip()
    if raw and raw != "0" and raw.isdigit() and len(raw) <= 9 and ws.isdigit():
        return f"11{ws}{raw.zfill(9)}"
    return raw


def _parse_tapd_response(resp, action_label="TAPD 请求"):
    """先解析 JSON 里的 info 再判断状态码，避免 404/422 时把 TAPD 真实报错吞掉。"""
    data = None
    try:
        data = resp.json()
    except ValueError:
        data = None
    if isinstance(data, dict):
        if resp.status_code >= 400 or data.get("status") != 1:
            info = data.get("info") or data.get("message") or data
            raise RuntimeError(f"{action_label}失败（HTTP {resp.status_code}）：{info}")
        return data
    resp.raise_for_status()
    raise RuntimeError(f"{action_label}返回了非 JSON 响应（HTTP {resp.status_code}）")


class TapdClient:
    """TAPD OpenAPI Bearer Token 客户端。"""

    def __init__(self, workspace_id, bearer_token=None, timeout=20):
        self.workspace_id = str(workspace_id or "").strip()
        if not self.workspace_id:
            raise ValueError("TAPD workspace_id 不能为空")
        self.token = (bearer_token or _read_env_credential("TAPD_BEARER_TOKEN")).strip()
        if not self.token:
            raise RuntimeError("TAPD 凭证未设置：请配置环境变量 TAPD_BEARER_TOKEN")
        self.timeout = timeout

    def _headers(self):
        return {"Authorization": f"Bearer {self.token}"}

    def create_bug(self, **fields):
        payload = {k: v for k, v in fields.items() if v is not None and v != ""}
        payload.setdefault("workspace_id", self.workspace_id)
        if payload.get("iteration_id"):
            payload["iteration_id"] = _normalize_iteration_id(payload["iteration_id"], payload["workspace_id"])
        if not payload.get("title"):
            raise ValueError("提单标题 title 不能为空")
        resp = requests.post(
            f"{TAPD_API_BASE}/bugs",
            headers=self._headers(),
            data=payload,
            timeout=self.timeout,
        )
        return _parse_tapd_response(resp, "TAPD 提单")

    def get_iterations(self):
        resp = requests.get(
            f"{TAPD_API_BASE}/iterations",
            headers=self._headers(),
            params={"workspace_id": self.workspace_id},
            timeout=self.timeout,
        )
        data = _parse_tapd_response(resp, "TAPD 查询迭代")
        items = data.get("data") or []
        return [
            next(iter(x.values())) if isinstance(x, dict) and len(x) == 1 else x
            for x in items
        ]


def _extract_bug_id(resp):
    if not isinstance(resp, dict):
        return ""
    data = resp.get("data", resp)
    if isinstance(data, dict):
        bug_obj = data.get("Bug", data)
        if isinstance(bug_obj, dict) and bug_obj.get("id"):
            return str(bug_obj["id"])
    return ""


def submit_candidates_to_tapd(bugs, workspace_id="", submitted_by="", tapd_client=None):
    """批量提交候选 Bug 到 TAPD，逐条写 DB_LogTapdSubmitLog 并回写候选状态。"""
    if not isinstance(bugs, list) or not bugs:
        raise ValueError("未选择任何待提单 Bug")

    results = []
    client_cache = {}

    def _get_client(ws, tester=""):
        if tapd_client is not None:
            return tapd_client
        token = resolve_tapd_token_for_tester(tester)
        cache_key = (ws, token)
        if cache_key not in client_cache:
            client_cache[cache_key] = TapdClient(ws, bearer_token=token)
        return client_cache[cache_key]

    for item in bugs:
        cand_id = item.get("candidate_id") or item.get("id")
        candidate = None
        if cand_id:
            candidate = DB_LogBugCandidate.objects.select_related("business").filter(id=cand_id).first()

        biz = candidate.business if candidate else None
        ws = str(item.get("workspace_id") or workspace_id or (biz.tapd_workspace_id if biz else "")).strip()
        default_owner = ""
        if biz:
            default_owner = (biz.default_dev_owner or biz.default_qa_owner or "").strip()
        default_iter = (biz.tapd_iteration_id or "").strip() if biz else ""

        title = str(item.get("title") or (candidate.title if candidate else "")).strip()
        priority = str(item.get("priority_label") or item.get("priority") or (candidate.priority if candidate else "P2")).strip()
        current_owner = str(item.get("current_owner") or default_owner).strip()
        tester = str(item.get("tester") or item.get("te") or "").strip()
        iteration_id = _normalize_iteration_id(item.get("iteration_id") or default_iter, ws)
        description = str(item.get("description") or "").strip()
        effective_submitter = (tester or str(submitted_by or "").strip())[:50]

        fields = {
            "workspace_id": ws,
            "title": title,
            "description": description,
            "priority_label": priority,
            "priority": priority,
            "current_owner": current_owner,
            "iteration_id": iteration_id,
        }
        if tester:
            fields["te"] = tester
            fields["reporter"] = tester

        if not title:
            err = "标题为空"
            DB_LogTapdSubmitLog.objects.create(
                candidate=candidate,
                workspace_id=ws,
                submitted_by=effective_submitter,
                request_fields=fields,
                response_raw={},
                is_success=False,
                error_message=err,
            )
            results.append({
                "candidate_id": cand_id,
                "candidate_code": candidate.candidate_code if candidate else "",
                "ok": False,
                "bug_id": "",
                "title": title,
                "error": err,
            })
            continue

        if not ws:
            err = "缺少 TAPD workspace_id"
            DB_LogTapdSubmitLog.objects.create(
                candidate=candidate,
                workspace_id="",
                submitted_by=effective_submitter,
                request_fields=fields,
                response_raw={},
                is_success=False,
                error_message=err,
            )
            results.append({
                "candidate_id": cand_id,
                "candidate_code": candidate.candidate_code if candidate else "",
                "ok": False,
                "bug_id": "",
                "title": title,
                "error": err,
            })
            continue

        try:
            client = _get_client(ws, tester=tester)
            resp = client.create_bug(**fields)
            bug_id = _extract_bug_id(resp)
            ok = bool(bug_id)
            err_msg = "" if ok else "TAPD 响应未返回 Bug ID"

            DB_LogTapdSubmitLog.objects.create(
                candidate=candidate,
                workspace_id=ws,
                tapd_bug_id=bug_id,
                submitted_by=effective_submitter,
                request_fields=fields,
                response_raw=resp if isinstance(resp, dict) else {"raw": str(resp)},
                is_success=ok,
                error_message=err_msg,
            )
            if ok and candidate is not None:
                candidate.review_status = "submitted"
                candidate.tapd_bug_id = bug_id
                candidate.title = title[:300]
                candidate.priority = priority[:10]
                candidate.save(update_fields=["review_status", "tapd_bug_id", "title", "priority", "updated_at"])

            results.append({
                "candidate_id": cand_id,
                "candidate_code": candidate.candidate_code if candidate else "",
                "ok": ok,
                "bug_id": bug_id,
                "title": title,
                "error": err_msg or None,
            })
        except Exception as exc:
            err_msg = sanitize_log_text(str(exc) or type(exc).__name__, 600)
            DB_LogTapdSubmitLog.objects.create(
                candidate=candidate,
                workspace_id=ws,
                submitted_by=effective_submitter,
                request_fields=fields,
                response_raw={},
                is_success=False,
                error_message=err_msg,
            )
            results.append({
                "candidate_id": cand_id,
                "candidate_code": candidate.candidate_code if candidate else "",
                "ok": False,
                "bug_id": "",
                "title": title,
                "error": err_msg,
            })

    return results
