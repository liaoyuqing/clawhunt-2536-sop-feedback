# 会员空间平台 · SOP 步骤反馈接口（单号 2536 / S3-SOP-015）

对 SOP 工作台的步骤反馈提供“不清楚 / 不适用 / 有更好做法”三类反馈的提交、查询、处理，
并在发布新版本时把“标记进入下个版本”的已采纳反馈自动汇总进 release_notes 草稿。

## 技术栈
- Python 3.11+ / FastAPI / SQLAlchemy 2 / Pydantic v2
- 生产数据库 PostgreSQL 16（pgvector）；本单测试使用内存 SQLite，无需外部服务
- 处理结果通知使用**接口桩**（SopNotificationLog 落库，不向境外发送任何数据）

## 目录结构
- `app/models.py` 业务表：统一含 id(UUID)、org_id、site_id、created_at、created_by、updated_at、deleted_at（软删除）
- `app/schemas.py` 请求/响应模型与校验（content 不少于 10 字、rejected 必填 reply）
- `app/routers/sop.py` 三个交付接口 + 发布汇总接口
- `app/services.py` 反馈处理与 release_notes 汇总逻辑
- `tests/test_sop_feedback.py` AC1-AC4 及辅助行为测试
- `docs/openapi-fragment.yaml` OpenAPI 文档片段
- `docs/checks/` 机器可读证据（AC 实测记录 + pytest 输出）
- `scripts/check_ac.py` 逐条 AC 实测脚本

## 接口
| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | /api/sop/tasks/{task_id}/feedback | 提交反馈，type ∈ {unclear, not_applicable, better_way}，content ≥ 10 字 |
| GET | /api/sop/feedback | 按 template_id、task_id、type、status 筛选；模板负责岗位与知识管理员可见 |
| PATCH | /api/sop/feedback/{feedback_id} | 处理反馈，status ∈ {accepted, rejected}；rejected 必填 reply；accepted 可标记 target_version |
| POST | /api/sop/versions/{version}/release | 发布新版本，自动汇总已采纳且标记进入该版本的反馈到 release_notes 草稿 |
| GET | /api/sop/versions/{version}/release | 回读 release_notes 草稿 |

## 鉴权与信任边界（防越权）
- 岗位白名单：template_owner / knowledge_admin 可处理与查看反馈，其他岗位返回 403。
- 网关信任：生产开启环境变量 `GATEWAY_REQUIRED=true` 时，必须携带与 `GATEWAY_SHARED_SECRET`（仅从环境变量读取）一致的 `X-Gateway-Signature`，否则 401；应用不无条件信任客户端自填岗位头。
- 组织绑定：若请求声明 `X-Actor-Org`，必须与目标资源 org_id 一致，否则 403，防止跨组织越权。
- 本地/测试期可关闭网关校验，仅用于演示；接入统一网关时由网关注入岗位与签名。

## 安装与运行
```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

## 测试（逐条复现）
```bash
# 全量测试
python -m pytest -v
# 逐条 AC 实测，生成 docs/checks 证据
python scripts/check_ac.py
```

预期输出：19 passed；scripts/check_ac.py 打印每条 AC 的期望值、实测值与通过标志，并写入
docs/checks/ac-states.log、docs/checks/ac-results.json。

## 验收标准对照
| AC | 内容 | 证据 |
| --- | --- | --- |
| AC1 | content 少于 10 字返回 422 | tests/test_sop_feedback.py::test_ac1_content_short_returns_422；docs/checks/ac-states.log |
| AC2 | 不采纳且未填回复返回 422 | tests/test_sop_feedback.py::test_ac2_reject_without_reply_returns_422；docs/checks/ac-states.log |
| AC3 | 标记进入下个版本的反馈出现在发布时的 release_notes 草稿 | tests/test_sop_feedback.py::test_ac3_next_version_feedback_in_release_notes；docs/checks/ac-states.log |
| AC4 | 非模板负责岗位处理反馈返回 403 | tests/test_sop_feedback.py::test_ac4_member_cannot_patch_feedback；docs/checks/ac-states.log |

反向对照（证明控制会变红，不是无条件放行）：RC1 空白凑长度仍 422、RC2 开启网关校验后无签名 401、RC2b 带正确签名进入业务层、RC3 跨组织 403、RC4/RC5 匿名访问/处理 403，详见 docs/checks/ac-states.log 与 ac-results.json。

## 说明与边界
- 依赖接口桩：岗位授权（X-Actor-Role）与处理结果通知（SopNotificationLog）为桩实现；接入统一鉴权与消息中心时替换 app/deps.py 与 app/services.py 中的对应调用即可。
- 仅使用虚构测试数据（org-demo-001 / site-demo-001 / member-u1 等），不涉及任何真实个人信息或企业信息。