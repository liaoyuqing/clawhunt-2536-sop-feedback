"""业务表模型：统一含 id(UUID)、org_id、site_id、created_at、created_by、updated_at、deleted_at（软删除）。"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(timezone.utc)


class AuditMixin:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    site_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, onupdate=_now
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class SopTemplate(Base, AuditMixin):
    __tablename__ = "sop_template"

    name: Mapped[str] = mapped_column(String(128), nullable=False)
    owner_role: Mapped[str] = mapped_column(String(64), nullable=False)  # 模板负责岗位


class SopTask(Base, AuditMixin):
    __tablename__ = "sop_task"

    template_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("sop_template.id"), nullable=False, index=True
    )
    step_no: Mapped[int] = mapped_column(Integer, nullable=False)
    step_name: Mapped[str] = mapped_column(String(128), nullable=False)


class SopFeedback(Base, AuditMixin):
    __tablename__ = "sop_feedback"

    template_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    task_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    step_no: Mapped[int] = mapped_column(Integer, nullable=False)
    type: Mapped[str] = mapped_column(String(32), nullable=False)  # unclear / not_applicable / better_way
    content: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    reply: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    target_version: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    for_next_version: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class SopVersionRelease(Base, AuditMixin):
    __tablename__ = "sop_version_release"

    version: Mapped[str] = mapped_column(String(32), nullable=False)
    release_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    draft: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class SopNotificationLog(Base, AuditMixin):
    """处理结果通知反馈人的接口桩落库记录。"""

    __tablename__ = "sop_notification_log"

    feedback_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    recipient: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    channel: Mapped[str] = mapped_column(String(32), nullable=False, default="stub")
