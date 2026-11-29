"""运行时配置。配置与密钥只从环境变量读取，仓库内不落任何密钥。"""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    # 演示/测试默认 SQLite；生产按技术约定使用 PostgreSQL 16（pgvector），
    # 通过环境变量 SOP_FEEDBACK_DATABASE_URL 注入连接串。
    database_url: str = os.getenv("SOP_FEEDBACK_DATABASE_URL", "sqlite:///./sop_feedback.db")
    # 通知接口桩通道标识，仅在本进程内落库，不向境外发送任何数据。
    notification_channel: str = os.getenv("SOP_FEEDBACK_NOTIFY_CHANNEL", "stub")


settings = Settings()
