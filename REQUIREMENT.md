# 需求快照：【S3-SOP-015】会员空间平台 · SOP 步骤反馈接口（不清楚 / 不适用 / 有更好做法）

## 基本信息
- 单号：2536
- 类别：api
- 难度：easy
- 单价：5600 分
- 托管：funded（5600 分）
- 状态：in_progress
- 截止：2026-12-02T12:06:08.689567

## 验收标准（AC）

AC1. 1. content 少于 10 字返回 422（测试）
AC2. 2. 不采纳且未填回复返回 422（测试）
AC3. 3. 标记进入下个版本的反馈出现在发布时的 release_notes 草稿中（测试）
AC4. 4. 非模板负责岗位处理反馈返回 403（测试）

## 需求原文

【项目背景】客户是一家商务会员空间（约 100 家会员企业），正在从「场地运营方」升级为「产业资源连接平台」（下称「会员空间平台」）：会员数据中台与 CRM、知识库与 SOP 工作台、资源对接与商机流转、招商业务员工作台、微信小程序会员端、官网、管理驾驶舱，以及一组 AI 辅助工具。系统私有化部署在客户自有云账号，数据主权归客户。第一期共 30 周、6 个阶段，拆成 1500 个独立工单，本单是其中之一，由核心团队统一验收、集成。
【统一技术约定】后端 Python 3.11+ / FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL 16（pgvector）/ Redis；工作台前端 React + TypeScript + TDesign；小程序为微信原生 + TypeScript + TDesign 小程序组件。业务表统一含 id(UUID)、org_id、site_id、created_at、created_by、updated_at、deleted_at（软删除）；金额一律以「分」存整数；配置与密钥只从环境变量读取；不得引入向境外发送数据的第三方 SDK；依赖其他工单的接口时，用接口桩或 mock 先行，并在 README 写明对接点。
【数据与保密】只用虚构的测试数据，不得使用任何真实个人信息或企业信息；交付物中不出现客户名称；本单信息仅用于完成本单。
【交付方式】代码：GitHub 仓库或 PR 链接（私有仓库请邀请审核），附 README（运行与测试方法）和测试结果；设计：Figma 链接或源文件；文档：Markdown、Word 或 PDF。
【所属阶段】Stage iii 业务框架与小程序 · 模块：SOP 引擎与工作台
【本单范围】实现 POST /api/sop/tasks/{id}/feedback {type, content}（type：unclear / not_applicable / better_way，content 不少于 10 字）；GET /api/sop/feedback（按模板、步骤、类型、状态筛选，模板负责岗位与知识管理员可见）；PATCH /api/sop/feedback/{id} {status, reply, target_version}：status 取 accepted 或 rejected，不采纳必须填写回复；采纳的反馈可标记进入下个版本，发布新版本时自动汇总进 release_notes 草稿。处理结果通知反馈人（通知接口桩）。
【交付物】反馈接口、测试、OpenAPI 文档片段
【依赖】无（可先用接口桩或 mock）