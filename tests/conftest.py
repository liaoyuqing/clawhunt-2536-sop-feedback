"""pytest 夹具：内存 SQLite + 覆盖 get_db 依赖的 TestClient。"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.database import Base, get_db
from app.main import app

ORG = "org-demo-001"
SITE = "site-demo-001"
OWNER_ROLE = "template_owner"
ADMIN_ROLE = "knowledge_admin"
MEMBER_ROLE = "member"


@pytest.fixture()
def db_engine():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def db_session(db_engine):
    Session = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, future=True)
    session = Session()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db_engine):
    Session = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, future=True)

    def _get_db():
        session = Session()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def seeded_task(db_session):
    """预置一个 SOP 模板与任务（虚构测试数据）。"""
    tpl = models.SopTemplate(
        org_id=ORG, site_id=SITE, name="会员接待 SOP", owner_role=OWNER_ROLE, created_by="sys",
    )
    db_session.add(tpl)
    db_session.flush()  # 先落库模板，拿到模板 id
    task = models.SopTask(
        org_id=ORG, site_id=SITE, template_id=tpl.id, step_no=1, step_name="到店接待", created_by="sys",
    )
    db_session.add(task)
    db_session.commit()
    return {"template_id": tpl.id, "task_id": task.id, "org_id": ORG, "site_id": SITE}


HEADERS_MEMBER = {"X-Actor-Id": "member-u1", "X-Actor-Role": MEMBER_ROLE}
HEADERS_OWNER = {"X-Actor-Id": "owner-u2", "X-Actor-Role": OWNER_ROLE}
HEADERS_ADMIN = {"X-Actor-Id": "admin-u3", "X-Actor-Role": ADMIN_ROLE}
