"""反馈与发布业务逻辑。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models


def create_feedback(
    db: Session, org_id: str, site_id: str, template_id: str, task_id: str, step_no: int,
    type_: str, content: str, created_by: str,
) -> models.SopFeedback:
    fb = models.SopFeedback(
        org_id=org_id, site_id=site_id, template_id=template_id, task_id=task_id, step_no=step_no,
        type=type_, content=content, status="pending", created_by=created_by,
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return fb


def apply_feedback_decision(
    db: Session, feedback: models.SopFeedback, status_: str, reply: str | None,
    target_version: str | None, operator: str,
) -> models.SopFeedback:
    feedback.status = status_
    feedback.reply = reply
    feedback.target_version = target_version
    # 只有被采纳且显式标记了目标版本，才算“进入下个版本”。
    feedback.for_next_version = bool(status_ == "accepted" and target_version)
    feedback.updated_at = models._now()
    db.add(feedback)
    db.flush()
    # 通知接口桩：记录给反馈人的结果通知。
    if feedback.created_by and feedback.created_by != operator:
        db.add(models.SopNotificationLog(
            org_id=feedback.org_id, site_id=feedback.site_id, feedback_id=feedback.id,
            recipient=feedback.created_by, kind="feedback_result", status=status_,
            created_by=operator, channel="stub",
        ))
    db.commit()
    db.refresh(feedback)
    return feedback


def list_feedback(
    db: Session, org_id: str, site_id: str, template_id: str | None = None,
    task_id: str | None = None, type_: str | None = None, status_: str | None = None,
) -> list[models.SopFeedback]:
    stmt = (
        select(models.SopFeedback)
        .where(models.SopFeedback.org_id == org_id)
        .where(models.SopFeedback.site_id == site_id)
        .where(models.SopFeedback.deleted_at.is_(None))
    )
    if template_id:
        stmt = stmt.where(models.SopFeedback.template_id == template_id)
    if task_id:
        stmt = stmt.where(models.SopFeedback.task_id == task_id)
    if type_:
        stmt = stmt.where(models.SopFeedback.type == type_)
    if status_:
        stmt = stmt.where(models.SopFeedback.status == status_)
    stmt = stmt.order_by(models.SopFeedback.created_at.desc(), models.SopFeedback.id.desc())
    return list(db.execute(stmt).scalars().all())


def build_release_notes(
    db: Session, version: str, org_id: str, site_id: str, operator: str,
) -> models.SopVersionRelease:
    """发布新版本时，把“已采纳且标记进入该版本”的反馈汇总进 release_notes 草稿。"""
    rows = (
        db.execute(
            select(models.SopFeedback)
            .where(models.SopFeedback.org_id == org_id)
            .where(models.SopFeedback.site_id == site_id)
            .where(models.SopFeedback.deleted_at.is_(None))
            .where(models.SopFeedback.status == "accepted")
            .where(models.SopFeedback.for_next_version.is_(True))
            .where(models.SopFeedback.target_version == version)
            .order_by(models.SopFeedback.created_at.asc(), models.SopFeedback.id.asc())
        )
        .scalars()
        .all()
    )
    lines = [f"## 版本 {version} 反馈采纳记录", ""]
    for i, fb in enumerate(rows, start=1):
        lines.append(f"{i}. 步骤 {fb.step_no}（{fb.type}）：{fb.content}（反馈人 {fb.created_by}，回复：{fb.reply}）")
    notes = "\n".join(lines) if rows else f"## 版本 {version} 反馈采纳记录\n\n（本版本无已采纳并标记进入的反馈）"

    existing = db.execute(
        select(models.SopVersionRelease)
        .where(models.SopVersionRelease.org_id == org_id)
        .where(models.SopVersionRelease.site_id == site_id)
        .where(models.SopVersionRelease.version == version)
        .where(models.SopVersionRelease.deleted_at.is_(None))
    ).scalars().first()
    if existing is not None:
        existing.release_notes = notes
        existing.draft = "draft"
        existing.updated_at = models._now()
        release = existing
    else:
        release = models.SopVersionRelease(
            version=version, org_id=org_id, site_id=site_id, draft="draft",
            release_notes=notes, created_by=operator,
        )
        db.add(release)
    db.commit()
    db.refresh(release)
    return release
