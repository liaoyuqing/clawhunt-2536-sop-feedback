"""AC1-AC4 与辅助行为的自动化测试。"""
from __future__ import annotations

from tests.conftest import HEADERS_ADMIN, HEADERS_MEMBER, HEADERS_OWNER

CONTENT_OK = "这个步骤的描述我看不懂，请补充更具体的操作指引。"  # 超过 10 字
CONTENT_SHORT = "太短了"  # 3 字，少于 10 字


def _create_feedback(client, task_id, payload, headers=HEADERS_MEMBER):
    return client.post(f"/api/sop/tasks/{task_id}/feedback", json=payload, headers=headers)


# ---------- AC1：content 少于 10 字返回 422 ----------
def test_ac1_content_short_returns_422(client, seeded_task):
    resp = _create_feedback(client, seeded_task["task_id"], {"type": "unclear", "content": CONTENT_SHORT})
    assert resp.status_code == 422, resp.text
    errors = resp.json().get("detail", [])
    assert any(e.get("loc", [])[-1] == "content" for e in errors)


def test_ac1_content_exactly_10_chars_is_accepted(client, seeded_task):
    resp = _create_feedback(client, seeded_task["task_id"], {"type": "unclear", "content": "正好十个字符的内容啊"})
    assert resp.status_code == 201, resp.text


def test_ac1_content_missing_returns_422(client, seeded_task):
    resp = _create_feedback(client, seeded_task["task_id"], {"type": "unclear"})
    assert resp.status_code == 422, resp.text


# ---------- AC2：不采纳且未填回复返回 422 ----------
def test_ac2_reject_without_reply_returns_422(client, seeded_task):
    fb = _create_feedback(client, seeded_task["task_id"], {"type": "not_applicable", "content": CONTENT_OK})
    assert fb.status_code == 201, fb.text
    fb_id = fb.json()["id"]

    resp = client.patch(f"/api/sop/feedback/{fb_id}", json={"status": "rejected"}, headers=HEADERS_OWNER)
    assert resp.status_code == 422, resp.text

    resp_blank = client.patch(
        f"/api/sop/feedback/{fb_id}", json={"status": "rejected", "reply": "   "}, headers=HEADERS_OWNER
    )
    assert resp_blank.status_code == 422, resp_blank.text


def test_ac2_reject_with_reply_is_accepted(client, seeded_task):
    fb = _create_feedback(client, seeded_task["task_id"], {"type": "not_applicable", "content": CONTENT_OK})
    fb_id = fb.json()["id"]
    resp = client.patch(
        f"/api/sop/feedback/{fb_id}",
        json={"status": "rejected", "reply": "该步骤在当前业务流程中不适用，暂不调整。"},
        headers=HEADERS_OWNER,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "rejected"


# ---------- AC3：标记进入下个版本的反馈出现在发布时的 release_notes 草稿 ----------
def test_ac3_next_version_feedback_in_release_notes(client, seeded_task):
    fb = _create_feedback(client, seeded_task["task_id"], {"type": "better_way", "content": CONTENT_OK})
    assert fb.status_code == 201, fb.text
    fb_id = fb.json()["id"]

    patch = client.patch(
        f"/api/sop/feedback/{fb_id}",
        json={"status": "accepted", "reply": "已采纳，将优化该步骤。", "target_version": "v1.2.0"},
        headers=HEADERS_OWNER,
    )
    assert patch.status_code == 200, patch.text
    assert patch.json()["for_next_version"] is True
    assert patch.json()["target_version"] == "v1.2.0"

    release = client.post(
        f"/api/sop/versions/v1.2.0/release",
        json={"org_id": seeded_task["org_id"], "site_id": seeded_task["site_id"]},
        headers=HEADERS_OWNER,
    )
    assert release.status_code == 200, release.text
    body = release.json()
    assert body["draft"] == "draft"
    assert fb_id in body["included_feedback_ids"]
    assert CONTENT_OK in body["release_notes"]
    assert "v1.2.0" in body["release_notes"]

    # 草稿可回读，且内容与发布时一致
    read = client.get(
        f"/api/sop/versions/v1.2.0/release",
        params={"org_id": seeded_task["org_id"], "site_id": seeded_task["site_id"]},
        headers=HEADERS_ADMIN,
    )
    assert read.status_code == 200, read.text
    assert CONTENT_OK in read.json()["release_notes"]


def test_ac3_feedback_not_marked_not_included(client, seeded_task):
    fb = _create_feedback(client, seeded_task["task_id"], {"type": "unclear", "content": CONTENT_OK})
    fb_id = fb.json()["id"]
    # 采纳但不标记目标版本
    client.patch(
        f"/api/sop/feedback/{fb_id}", json={"status": "accepted", "reply": "已处理。"}, headers=HEADERS_OWNER
    )
    release = client.post(
        f"/api/sop/versions/v1.2.0/release",
        json={"org_id": seeded_task["org_id"], "site_id": seeded_task["site_id"]},
        headers=HEADERS_OWNER,
    )
    assert release.status_code == 200, release.text
    assert fb_id not in release.json()["included_feedback_ids"]
    assert CONTENT_OK not in release.json()["release_notes"]


# ---------- AC4：非模板负责岗位处理反馈返回 403 ----------
def test_ac4_member_cannot_patch_feedback(client, seeded_task):
    fb = _create_feedback(client, seeded_task["task_id"], {"type": "unclear", "content": CONTENT_OK})
    fb_id = fb.json()["id"]
    resp = client.patch(
        f"/api/sop/feedback/{fb_id}", json={"status": "accepted", "reply": "x", "target_version": "v1.2.0"},
        headers=HEADERS_MEMBER,
    )
    assert resp.status_code == 403, resp.text


def test_ac4_member_cannot_list_feedback(client, seeded_task):
    resp = client.get(
        "/api/sop/feedback",
        params={"org_id": seeded_task["org_id"], "site_id": seeded_task["site_id"]},
        headers=HEADERS_MEMBER,
    )
    assert resp.status_code == 403, resp.text


def test_ac4_owner_and_admin_can_process(client, seeded_task):
    fb = _create_feedback(client, seeded_task["task_id"], {"type": "unclear", "content": CONTENT_OK})
    fb_id = fb.json()["id"]
    for headers in (HEADERS_OWNER, HEADERS_ADMIN):
        resp = client.patch(
            f"/api/sop/feedback/{fb_id}",
            json={"status": "accepted", "reply": "已处理。", "target_version": "v1.2.0"},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text


# ---------- 辅助行为：筛选、通知桩、软删除 ----------
def test_get_feedback_filters_by_type_and_status(client, seeded_task):
    a = _create_feedback(client, seeded_task["task_id"], {"type": "unclear", "content": CONTENT_OK})
    b = _create_feedback(client, seeded_task["task_id"], {"type": "better_way", "content": CONTENT_OK})
    assert a.status_code == 201 and b.status_code == 201
    client.patch(f"/api/sop/feedback/{b.json()['id']}", json={"status": "accepted", "reply": "好", "target_version": "v1.2.0"}, headers=HEADERS_OWNER)

    by_type = client.get(
        "/api/sop/feedback",
        params={"org_id": seeded_task["org_id"], "site_id": seeded_task["site_id"], "type": "unclear"},
        headers=HEADERS_OWNER,
    )
    assert by_type.status_code == 200
    assert by_type.json()["total"] == 1
    assert by_type.json()["items"][0]["type"] == "unclear"

    by_status = client.get(
        "/api/sop/feedback",
        params={"org_id": seeded_task["org_id"], "site_id": seeded_task["site_id"], "status": "accepted"},
        headers=HEADERS_OWNER,
    )
    assert by_status.status_code == 200
    assert by_status.json()["total"] == 1
    assert by_status.json()["items"][0]["id"] == b.json()["id"]


def test_notification_stub_records_result_for_feedback_author(client, seeded_task, db_session):
    from app import models

    fb = _create_feedback(client, seeded_task["task_id"], {"type": "unclear", "content": CONTENT_OK})
    fb_id = fb.json()["id"]
    client.patch(
        f"/api/sop/feedback/{fb_id}", json={"status": "accepted", "reply": "已处理。", "target_version": "v1.2.0"},
        headers=HEADERS_OWNER,
    )
    log = db_session.query(models.SopNotificationLog).filter_by(feedback_id=fb_id).one()
    assert log.recipient == "member-u1"
    assert log.status == "accepted"
    assert log.channel == "stub"


def test_invalid_feedback_type_returns_422(client, seeded_task):
    resp = _create_feedback(client, seeded_task["task_id"], {"type": "unknown", "content": CONTENT_OK})
    assert resp.status_code == 422, resp.text


def test_missing_task_returns_404(client, seeded_task):
    resp = _create_feedback(client, "not-a-task", {"type": "unclear", "content": CONTENT_OK})
    assert resp.status_code == 404, resp.text

# ---------- 反向对照：空白凑长度、网关签名、跨组织越权 ----------
def test_ac1_whitespace_padding_returns_422(client, seeded_task):
    """用空格/换行凑到 10+ 字符但去空白后不足 10 字，仍应 422。"""
    resp = _create_feedback(client, seeded_task["task_id"], {"type": "unclear", "content": "  a   b   c  "})
    assert resp.status_code == 422, resp.text


def test_gateway_required_rejects_unsigned_request(client, seeded_task, monkeypatch):
    """开启网关校验后，缺少/错误签名返回 401，证明不是无条件信任客户端岗位头。"""
    monkeypatch.setenv("GATEWAY_REQUIRED", "true")
    monkeypatch.setenv("GATEWAY_SHARED_SECRET", "s3cr3t-demo")
    resp = client.patch(
        f"/api/sop/feedback/whatever", json={"status": "accepted", "reply": "x"}, headers=HEADERS_OWNER
    )
    assert resp.status_code == 401, resp.text
    ok = client.patch(
        f"/api/sop/feedback/whatever",
        json={"status": "accepted", "reply": "x"},
        headers={**HEADERS_OWNER, "X-Gateway-Signature": "s3cr3t-demo"},
    )
    assert ok.status_code == 404, ok.text  # 通过网关校验后进入业务层，反馈不存在


def test_cross_org_actor_is_forbidden(client, seeded_task):
    """声明了其它组织 X-Actor-Org 的请求返回 403，防止跨组织越权。"""
    resp = client.get(
        "/api/sop/feedback",
        params={"org_id": seeded_task["org_id"], "site_id": seeded_task["site_id"]},
        headers={**HEADERS_OWNER, "X-Actor-Org": "org-other-999"},
    )
    assert resp.status_code == 403, resp.text

# ---------- 反向对照：匿名/无岗位头访问必须 403（不可未授权读取） ----------
def test_anonymous_cannot_list_feedback(client, seeded_task):
    """不带任何岗位头的匿名请求访问反馈列表返回 403。"""
    resp = client.get(
        "/api/sop/feedback",
        params={"org_id": seeded_task["org_id"], "site_id": seeded_task["site_id"]},
    )
    assert resp.status_code == 403, resp.text


def test_anonymous_cannot_patch_feedback(client, seeded_task):
    """不带岗位头的匿名用户不能处理反馈。"""
    fb = _create_feedback(client, seeded_task["task_id"], {"type": "unclear", "content": CONTENT_OK})
    resp = client.patch(f"/api/sop/feedback/{fb.json()['id']}", json={"status": "accepted", "reply": "x"})
    assert resp.status_code == 403, resp.text