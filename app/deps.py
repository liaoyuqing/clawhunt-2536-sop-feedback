"""鉴权与岗位依赖（本单为接口桩：以请求头携带的岗位做授权判定）。"""
from __future__ import annotations

from fastapi import Header, HTTPException, status

# 允许查看与处理反馈的岗位：模板负责岗位、知识管理员。
MANAGE_ROLES = {"template_owner", "knowledge_admin"}


def get_actor_role(x_actor_role: str = Header(default="", alias="X-Actor-Role")) -> str:
    return (x_actor_role or "").strip()


def require_manager_role(x_actor_role: str = Header(default="", alias="X-Actor-Role")) -> str:
    role = (x_actor_role or "").strip()
    if role not in MANAGE_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="仅模板负责岗位或知识管理员可处理 SOP 反馈",
        )
    return role


def get_actor_id(x_actor_id: str = Header(default="anonymous", alias="X-Actor-Id")) -> str:
    return (x_actor_id or "anonymous").strip() or "anonymous"
