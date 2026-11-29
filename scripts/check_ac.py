"""逐条 AC 实测脚本：对每条 AC 执行真实 HTTP 调用，把期望值与实测值写入 docs/checks。

用法（在仓库根目录）：
    python scripts/check_ac.py
输出：
    docs/checks/ac-states.log    每条 AC 的固定字段实测记录
    docs/checks/ac-results.json 结构化实测结果
"""
from __future__ import annotations

import json
import sys
import os
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import models
from app.database import Base, get_db
from app.main import app

ORG = "org-demo-001"
SITE = "site-demo-001"
CONTENT_OK = "这个步骤的描述我看不懂，请补充更具体的操作指引。"
CONTENT_SHORT = "太短了"
MEMBER = {"X-Actor-Id": "member-u1", "X-Actor-Role": "member"}
OWNER = {"X-Actor-Id": "owner-u2", "X-Actor-Role": "template_owner"}


def main() -> int:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False},
        poolclass=StaticPool, future=True,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

    def _get_db():
        s = Session()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _get_db
    results: list[dict] = []
    with TestClient(app) as client:
        # 预置虚构模板与任务
        with Session() as s:
            tpl = models.SopTemplate(org_id=ORG, site_id=SITE, name="会员接待 SOP", owner_role="template_owner", created_by="sys")
            s.add(tpl)
            s.flush()
            task = models.SopTask(org_id=ORG, site_id=SITE, template_id=tpl.id, step_no=1, step_name="到店接待", created_by="sys")
            s.add(task)
            s.commit()
            template_id, task_id = tpl.id, task.id

        # AC1
        r1 = client.post(f"/api/sop/tasks/{task_id}/feedback", json={"type": "unclear", "content": CONTENT_SHORT}, headers=MEMBER)
        results.append(dict(ac="AC1", 状态项="content 少于 10 字返回 422", 期望值="HTTP 422", 实测值=f"HTTP {r1.status_code}", 通过=r1.status_code == 422))

        # AC2
        fb = client.post(f"/api/sop/tasks/{task_id}/feedback", json={"type": "not_applicable", "content": CONTENT_OK}, headers=MEMBER)
        fb_id = fb.json()["id"]
        r2 = client.patch(f"/api/sop/feedback/{fb_id}", json={"status": "rejected"}, headers=OWNER)
        results.append(dict(ac="AC2", 状态项="不采纳且未填回复返回 422", 期望值="HTTP 422", 实测值=f"HTTP {r2.status_code}", 通过=r2.status_code == 422))

        # AC3
        fb3 = client.post(f"/api/sop/tasks/{task_id}/feedback", json={"type": "better_way", "content": CONTENT_OK}, headers=MEMBER)
        fb3_id = fb3.json()["id"]
        client.patch(f"/api/sop/feedback/{fb3_id}", json={"status": "accepted", "reply": "已采纳，将优化该步骤。", "target_version": "v1.2.0"}, headers=OWNER)
        r3 = client.post(f"/api/sop/versions/v1.2.0/release", json={"org_id": ORG, "site_id": SITE}, headers=OWNER)
        notes = r3.json().get("release_notes", "")
        ok3 = r3.status_code == 200 and CONTENT_OK in notes and fb3_id in r3.json().get("included_feedback_ids", [])
        results.append(dict(ac="AC3", 状态项="标记进入下个版本的反馈出现在发布时的 release_notes 草稿", 期望值=f"HTTP 200 且草稿含反馈内容({CONTENT_OK})", 实测值=f"HTTP {r3.status_code}，草稿含反馈内容={CONTENT_OK in notes}", 通过=ok3))

        # AC4
        r4 = client.patch(f"/api/sop/feedback/{fb_id}", json={"status": "accepted", "reply": "x", "target_version": "v1.2.0"}, headers=MEMBER)
        results.append(dict(ac="AC4", 状态项="非模板负责岗位处理反馈返回 403", 期望值="HTTP 403", 实测值=f"HTTP {r4.status_code}", 通过=r4.status_code == 403))


    # ---------- 反向对照：证明安全/校验控制会变红（不是无条件放行） ----------
    # RC1 空白凑长度：去空白后不足 10 字仍 422
    rc1 = client.post(f"/api/sop/tasks/{task_id}/feedback", json={"type": "unclear", "content": "  a   b   c  "}, headers=MEMBER)
    results.append(dict(ac="RC1", 状态项="空白凑长度(去空白后<10字)仍返回 422", 期望值="HTTP 422", 实测值=f"HTTP {rc1.status_code}", 通过=rc1.status_code == 422))
    # RC2 网关校验：开启 GATEWAY_REQUIRED 后无签名 401
    os.environ["GATEWAY_REQUIRED"] = "true"
    os.environ["GATEWAY_SHARED_SECRET"] = "s3cr3t-demo"
    rc2 = client.patch("/api/sop/feedback/whatever", json={"status": "accepted", "reply": "x"}, headers=OWNER)
    results.append(dict(ac="RC2", 状态项="开启网关校验后缺少签名的处理请求返回 401", 期望值="HTTP 401", 实测值=f"HTTP {rc2.status_code}", 通过=rc2.status_code == 401))
    rc2b = client.patch("/api/sop/feedback/whatever", json={"status": "accepted", "reply": "x"}, headers={**OWNER, "X-Gateway-Signature": "s3cr3t-demo"})
    results.append(dict(ac="RC2b", 状态项="带正确网关签名后通过鉴权进入业务层(反馈不存在→404)", 期望值="HTTP 404", 实测值=f"HTTP {rc2b.status_code}", 通过=rc2b.status_code == 404))
    os.environ.pop("GATEWAY_REQUIRED", None)
    os.environ.pop("GATEWAY_SHARED_SECRET", None)
    # RC3 跨组织越权：X-Actor-Org 与资源组织不一致 403
    rc3 = client.get("/api/sop/feedback", params={"org_id": ORG, "site_id": SITE}, headers={**OWNER, "X-Actor-Org": "org-other-999"})
    results.append(dict(ac="RC3", 状态项="跨组织(X-Actor-Org 不一致)访问反馈列表返回 403", 期望值="HTTP 403", 实测值=f"HTTP {rc3.status_code}", 通过=rc3.status_code == 403))
    # RC4 匿名访问反馈列表 403（不可未授权读取）
    rc4 = client.get("/api/sop/feedback", params={"org_id": ORG, "site_id": SITE})
    results.append(dict(ac="RC4", 状态项="无岗位头的匿名请求访问反馈列表返回 403", 期望值="HTTP 403", 实测值=f"HTTP {rc4.status_code}", 通过=rc4.status_code == 403))
    # RC5 匿名处理反馈 403
    rc5 = client.patch(f"/api/sop/feedback/{fb_id}", json={"status": "accepted", "reply": "x"})
    results.append(dict(ac="RC5", 状态项="无岗位头的匿名请求处理反馈返回 403", 期望值="HTTP 403", 实测值=f"HTTP {rc5.status_code}", 通过=rc5.status_code == 403))
    app.dependency_overrides.clear()
    engine.dispose()

    os.makedirs(os.path.join(ROOT, "docs", "checks"), exist_ok=True)
    ts = datetime.now(timezone.utc).isoformat()
    with open(os.path.join(ROOT, "docs", "checks", "ac-results.json"), "w", encoding="utf-8") as f:
        json.dump({"generated_at": ts, "db": "sqlite in-memory（测试用）", "results": results}, f, ensure_ascii=False, indent=2)

    lines = [f"# AC 实测记录（生成时间 {ts}）", ""]
    lines.append("| AC | 状态项 | 期望值 | 实测值 | 证据文件 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for r in results:
        ev = "docs/checks/ac-results.json"
        lines.append(f"| {r['ac']} | {r['状态项']} | {r['期望值']} | {r['实测值']} | {ev} |")
    with open(os.path.join(ROOT, "docs", "checks", "ac-states.log"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    for r in results:
        print(f"{r['ac']}: 期望={r['期望值']} 实测={r['实测值']} 通过={r['通过']}")
    return 0 if all(r["通过"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())