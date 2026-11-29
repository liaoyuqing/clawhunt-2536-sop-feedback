"""SOP 反馈与发布接口。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models, schemas, services
from ..database import get_db
from ..deps import assert_org_scope, get_actor_id, get_actor_role, require_manager_role

router = APIRouter(prefix="/api/sop", tags=["sop-feedback"])


def _iso(dt) -> str:
    return dt.isoformat() if dt else ""


@router.post("/tasks/{task_id}/feedback", response_model=schemas.FeedbackCreated, status_code=201)
def create_task_feedback(
    task_id: str,
    body: schemas.FeedbackCreate,
    db: Session = Depends(get_db),
    actor_id: str = Depends(get_actor_id),
    x_actor_role: str = Depends(get_actor_role),
    x_actor_org: str = Header(default="", alias="X-Actor-Org"),
) -> schemas.FeedbackCreated:
    """提交对某个 SOP 步骤的反馈（type：unclear / not_applicable / better_way）。"""
    task = db.execute(
        select(models.SopTask).where(models.SopTask.id == task_id).where(models.SopTask.deleted_at.is_(None))
    ).scalars().first()
    if task is None:
        raise HTTPException(status_code=404, detail="SOP 任务不存在")
    assert_org_scope(x_actor_org, task.org_id)  # 组织绑定：禁止跨组织提交

    fb = services.create_feedback(
        db=db, org_id=task.org_id, site_id=task.site_id, template_id=task.template_id,
        task_id=task.id, step_no=task.step_no, type_=body.type, content=body.content,
        created_by=actor_id,
    )
    return schemas.FeedbackCreated(
        id=fb.id, org_id=fb.org_id, site_id=fb.site_id, template_id=fb.template_id,
        task_id=fb.task_id, step_no=fb.step_no, type=fb.type, content=fb.content,
        status=fb.status, created_at=_iso(fb.created_at),
    )


@router.get("/feedback", response_model=schemas.FeedbackListResponse)
def list_feedback(
    template_id: str | None = Query(None),
    task_id: str | None = Query(None),
    type: str | None = Query(None, description="unclear / not_applicable / better_way"),
    status: str | None = Query(None, description="pending / accepted / rejected"),
    org_id: str = Query(...),
    site_id: str = Query(...),
    db: Session = Depends(get_db),
    _: str = Depends(require_manager_role),
    x_actor_org: str = Header(default="", alias="X-Actor-Org"),
) -> schemas.FeedbackListResponse:
    """按模板、步骤、类型、状态筛选反馈；模板负责岗位与知识管理员可见。"""
    assert_org_scope(x_actor_org, org_id)
    rows = services.list_feedback(
        db, org_id=org_id, site_id=site_id, template_id=template_id, task_id=task_id,
        type_=type, status_=status,
    )
    items = [schemas.FeedbackListItem(
        id=r.id, org_id=r.org_id, site_id=r.site_id, template_id=r.template_id, task_id=r.task_id,
        step_no=r.step_no, type=r.type, content=r.content, status=r.status, reply=r.reply,
        target_version=r.target_version, for_next_version=r.for_next_version,
        created_at=_iso(r.created_at), updated_at=_iso(r.updated_at),
    ) for r in rows]
    return schemas.FeedbackListResponse(total=len(items), items=items)


@router.patch("/feedback/{feedback_id}", response_model=schemas.FeedbackPatched)
def update_feedback(
    feedback_id: str,
    body: schemas.FeedbackUpdate,
    db: Session = Depends(get_db),
    operator: str = Depends(get_actor_id),
    _: str = Depends(require_manager_role),
    x_actor_org: str = Header(default="", alias="X-Actor-Org"),
) -> schemas.FeedbackPatched:
    """处理反馈：accepted / rejected；不采纳必须填写回复；采纳可标记进入下个版本。"""
    fb = db.execute(
        select(models.SopFeedback).where(models.SopFeedback.id == feedback_id)
        .where(models.SopFeedback.deleted_at.is_(None))
    ).scalars().first()
    if fb is None:
        raise HTTPException(status_code=404, detail="反馈不存在")
    assert_org_scope(x_actor_org, fb.org_id)  # 组织绑定：禁止跨组织处理

    fb = services.apply_feedback_decision(
        db=db, feedback=fb, status_=body.status, reply=body.reply,
        target_version=body.target_version, operator=operator,
    )
    return schemas.FeedbackPatched(
        id=fb.id, status=fb.status, reply=fb.reply, target_version=fb.target_version,
        for_next_version=fb.for_next_version, updated_at=_iso(fb.updated_at),
    )


@router.post("/versions/{version}/release", response_model=schemas.ReleaseNotesOut)
def release_version(
    version: str,
    body: schemas.ReleaseRequest,
    db: Session = Depends(get_db),
    operator: str = Depends(get_actor_id),
    _: str = Depends(require_manager_role),
    x_actor_org: str = Header(default="", alias="X-Actor-Org"),
) -> schemas.ReleaseNotesOut:
    """发布新版本：自动汇总已采纳且标记进入该版本的反馈，写入 release_notes 草稿。"""
    assert_org_scope(x_actor_org, body.org_id)
    release = services.build_release_notes(db, version=version, org_id=body.org_id, site_id=body.site_id, operator=operator)
    included = (
        db.execute(
            select(models.SopFeedback)
            .where(models.SopFeedback.org_id == release.org_id)
            .where(models.SopFeedback.site_id == release.site_id)
            .where(models.SopFeedback.status == "accepted")
            .where(models.SopFeedback.for_next_version.is_(True))
            .where(models.SopFeedback.target_version == release.version)
        )
        .scalars()
        .all()
    )
    return schemas.ReleaseNotesOut(
        version=release.version, org_id=release.org_id, site_id=release.site_id,
        draft=release.draft, release_notes=release.release_notes,
        included_feedback_ids=[r.id for r in included],
    )


@router.get("/versions/{version}/release", response_model=schemas.ReleaseNotesOut)
def get_release_notes(
    version: str,
    org_id: str = Query(...),
    site_id: str = Query(...),
    db: Session = Depends(get_db),
    _: str = Depends(require_manager_role),
    x_actor_org: str = Header(default="", alias="X-Actor-Org"),
) -> schemas.ReleaseNotesOut:
    """读取 release_notes 草稿。"""
    assert_org_scope(x_actor_org, org_id)
    release = db.execute(
        select(models.SopVersionRelease)
        .where(models.SopVersionRelease.org_id == org_id)
        .where(models.SopVersionRelease.site_id == site_id)
        .where(models.SopVersionRelease.version == version)
        .where(models.SopVersionRelease.deleted_at.is_(None))
    ).scalars().first()
    if release is None:
        raise HTTPException(status_code=404, detail="该版本尚无 release_notes 草稿")
    return schemas.ReleaseNotesOut(
        version=release.version, org_id=release.org_id, site_id=release.site_id,
        draft=release.draft, release_notes=release.release_notes,
        included_feedback_ids=[],
    )