"""应用入口：FastAPI + SQLAlchemy 2。"""
from __future__ import annotations

from fastapi import FastAPI

from .database import Base, engine
from .routers import sop

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="会员空间平台 · SOP 步骤反馈接口",
    version="1.0.0",
    description="SOP 步骤反馈（不清楚 / 不适用 / 有更好做法）与发布汇总接口。",
)
app.include_router(sop.router)


@app.get("/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok"}
