"""鉴权与岗位依赖。

本单为接口桩实现：生产环境由可信网关在校验请求后注入岗位与签名，应用侧不直接信任客户端自填头。
信任边界（防越权）：
1. 网关签名：生产开启 GATEWAY_REQUIRED=true 时，必须携带 X-Gateway-Signature 且与 GATEWAY_SHARED_SECRET
   （仅从环境变量读取）一致，否则 401；未开启时按桩信任请求头，仅用于本地/测试。
2. 组织绑定：X-Actor-Org 若提供，必须与目标资源 org_id 一致，否则 403，防止跨组织越权。
3. 岗位白名单：仅 template_owner / knowledge_admin 可查看与处理反馈，其余岗位 403。
"""
from __future__ import annotations

import os

from fastapi import Header, HTTPException, status

# 允许查看与处理反馈的岗位：模板负责岗位、知识管理员。
MANAGE_ROLES = {"template_owner", "knowledge_admin"}


def _gateway_required() -> bool:
    return os.environ.get("GATEWAY_REQUIRED", "").strip().lower() in {"1", "true", "yes", "on"}


def verify_gateway(x_gateway_signature: str = Header(default="", alias="X-Gateway-Signature")) -> None:
    """校验请求来自可信网关；生产必须开启，测试/本地可关闭。"""
    if not _gateway_required():
        return
    secret = os.environ.get("GATEWAY_SHARED_SECRET", "")
    if not secret or (x_gateway_signature or "") != secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="网关签名校验失败：请通过可信网关访问",
        )


def get_actor_role(
    x_actor_role: str = Header(default="", alias="X-Actor-Role"),
    _: None = None,
) -> str:
    return (x_actor_role or "").strip()


def require_manager_role(
    x_actor_role: str = Header(default="", alias="X-Actor-Role"),
    x_gateway_signature: str = Header(default="", alias="X-Gateway-Signature"),
) -> str:
    verify_gateway(x_gateway_signature)
    role = (x_actor_role or "").strip()
    if role not in MANAGE_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="仅模板负责岗位或知识管理员可处理 SOP 反馈",
        )
    return role


def assert_org_scope(actor_org: str, resource_org: str) -> None:
    """组织绑定：若声明了 X-Actor-Org，必须与资源 org_id 一致。"""
    actor_org = (actor_org or "").strip()
    if actor_org and actor_org != resource_org:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权跨组织访问该资源",
        )


def get_actor_id(x_actor_id: str = Header(default="anonymous", alias="X-Actor-Id")) -> str:
    return (x_actor_id or "anonymous").strip() or "anonymous"