"""请求/响应模型（Pydantic v2）。"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

FeedbackType = Literal["unclear", "not_applicable", "better_way"]
FeedbackStatus = Literal["pending", "accepted", "rejected"]


class FeedbackCreate(BaseModel):
    type: FeedbackType = Field(..., description="反馈类型：unclear / not_applicable / better_way")
    content: str = Field(..., min_length=10, description="反馈内容，不少于 10 字")

    @field_validator("content")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class FeedbackCreated(BaseModel):
    id: str
    org_id: str
    site_id: str
    template_id: str
    task_id: str
    step_no: int
    type: str
    content: str
    status: str
    created_at: str

    model_config = {"from_attributes": True}


class FeedbackUpdate(BaseModel):
    status: FeedbackStatus = Field(..., description="accepted 或 rejected")
    reply: Optional[str] = Field(None, description="处理回复；status=rejected 时必填")
    target_version: Optional[str] = Field(None, description="采纳后标记进入的版本号")

    @model_validator(mode="after")
    def _reject_requires_reply(self) -> "FeedbackUpdate":
        if self.status == "rejected" and (self.reply is None or self.reply.strip() == ""):
            raise ValueError("status=rejected 时必须填写 reply")
        return self


class FeedbackPatched(BaseModel):
    id: str
    status: str
    reply: Optional[str]
    target_version: Optional[str]
    for_next_version: bool
    updated_at: str

    model_config = {"from_attributes": True}


class FeedbackListItem(BaseModel):
    id: str
    org_id: str
    site_id: str
    template_id: str
    task_id: str
    step_no: int
    type: str
    content: str
    status: str
    reply: Optional[str]
    target_version: Optional[str]
    for_next_version: bool
    created_at: str
    updated_at: str

    model_config = {"from_attributes": True}


class FeedbackListResponse(BaseModel):
    total: int
    items: list[FeedbackListItem]


class ReleaseNotesOut(BaseModel):
    version: str
    org_id: str
    site_id: str
    draft: str
    release_notes: str
    included_feedback_ids: list[str]

    model_config = {"from_attributes": True}


class ReleaseRequest(BaseModel):
    org_id: str
    site_id: str
