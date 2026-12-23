# 后端运行说明

从项目根目录执行以下操作。实际运行使用 MySQL；SQLite 仅用于开发或隔离测试。

1. 在 MySQL 8 中创建空数据库 `science_workbench`，编码用 `utf8mb4`，为项目创建专用账号并授予该库的权限。不要使用 MySQL 管理员账号连接应用。
2. 将根目录的 `.env.example` 复制为 `.env`，填写 `DATABASE_URL` 和随机生成的 `JWT_SECRET`，保持 `AUTO_LOGIN=false`。数据库密码包含特殊字符时，在 URL 中进行百分号编码。环境文件不提交到 Git。
3. 安装依赖、迁移数据库、创建一个教师账号并启动：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m backend.create_user teacher --name "张老师"
.\.venv\Scripts\python.exe -m uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8000
```

初始教师密码由创建账号命令交互读取，没有预置通用密码。后续教师、家长、学生通过教师发出的有效邀请注册独立账号，或用身份匹配的已有账号接受邀请；不提供无邀请自由注册。邀请有有效期、只能使用一次，也可撤销。JWT 登录有效期为 8 小时；退出会清除当前标签页的登录状态。

家校协同必须关闭自动登录。协作与家校接口始终要求真实 JWT，不会回退为默认教师身份。家长和学生只能访问已关联学生的作业、已发布反馈、错题和练习，不能访问教师待办、个人备课、AI 对话或他人的照片。协作空间的所有者管理教师成员，编辑者可维护共享文件、作业和题库，查看者只能读取。移除成员或家庭关联后，后续请求即失去相应访问权限。

启动 Vite 后在 `http://127.0.0.1:5173/` 登录。若已经执行 `npm run build`，也可以直接从 FastAPI 的 `http://127.0.0.1:8000/` 打开构建后的网页。两种地址的浏览器本地数据分开存放。

接口文档：`http://127.0.0.1:8000/docs`。先调用 `POST /api/v1/auth/login` 获取 JWT，再在文档的 **Authorize** 中填入 `access_token`。

| 路径（前缀 `/api/v1`） | 用途 |
| --- | --- |
| `GET /health` | 检查 API 能否连接数据库 |
| `POST /auth/login`、`GET /auth/account` | 三类独立账号登录、查看身份；登录结果含 `user.role` |
| `GET /auth/me` | 查看当前教师账号；不向家长、学生开放 |
| `GET /todos?date=YYYY-MM-DD`、`POST /todos` | 按日期读取、创建待办 |
| `GET /todos/{id}`、`PATCH /todos/{id}`、`DELETE /todos/{id}` | 读取、修改、删除单条待办 |
| `POST /todos/complete?date=...`、`DELETE /todos/completed?date=...` | 批量完成、清除指定日期已完成待办 |
| `POST /todos/import` | 导入浏览器旧待办，保留浏览器原记录 |
| `GET /chat/skills` | 查看当前账号可用的本机技能和 ppt-master 是否就绪 |
| `POST /chat/stream` | 实时接收回复、工具进度及下载信息 |
| `POST /chat/completions` | 一次性返回完整回复和工具结果 |
| `GET /chat/artifacts/{id}` | 下载当前账号由技能生成的 PPTX |
| `GET /subjects` | 小学科学/初中物理学科配置目录 |
| `GET /prep/lessons`、`POST /prep/lessons` | 按账号管理带 subjectId 的备课包 |
| `GET /prep/lessons/{id}/versions` | 当前课题的课件历史版本 |
| `GET /prep/lessons/{id}/rubric`、`PUT /prep/lessons/{id}/rubric` | 查看、核对并保存本课量表 |
| `POST /prep/lessons/{id}/diagnoses` | 依据已确认量表进行照片诊断，最多 2 张 |
| `PUT /prep/lessons/{id}/diagnoses/{diagnosisId}` | 教师核对转录、证据、判定后确认 |
| `POST /prep/lessons/{id}/diagnoses/{diagnosisId}/append` | 将讲评页追加为课件新版本 |
| `GET /prep/lessons/{id}/diagnoses/{diagnosisId}/feedback.png` | 下载已确认诊断的成长反馈卡，另支持 SVG |
| `GET/POST /collaboration/workspaces` | 查看、创建教师协作空间 |
| `/collaboration/workspaces/{id}/members`、`/collaboration/workspaces/{id}/invitations` | 管理教师成员与邀请 |
| `POST /collaboration/invitations/register`、`POST /collaboration/invitations/accept` | 凭有效邀请注册或接受邀请，不接收未获邀请的注册 |
| `/collaboration/workspaces/{id}/files`、`/collaboration/files/{id}` | 共享文件、不可变历史版本、版本恢复、留言与鉴权下载 |
| `/school/workspaces/{id}/classes`、`/school/classes/{id}/students` | 班级与学生名单、分组信息 |
| `POST /school/students/{id}/invitations` | 为指定学生邀请独立家长或学生账号 |
| `/school/classes/{id}/assignments`、`POST /school/assignments/{id}/publish` | 编写题目、参考答案和知识点，发布作业 |
| `GET /school/family/students`、`GET /school/students/{id}/assignments` | 家庭端查看本人关联学生及已发布作业 |
| `/school/students/{studentId}/assignments/{assignmentId}/submissions` | 查询历史提交，主动提交文字或照片，重交生成新记录 |
| `POST /school/submissions/{id}/ai-review`、`PUT /school/submissions/{id}/review` | AI 逐题证据草稿、教师核对修正并发布反馈 |
| `POST /school/feedback/{id}/ack`、`/school/submissions/{id}/comments` | 家庭确认已读、围绕本次作业留言 |
| `GET /school/classes/{id}/analysis`、`POST /school/classes/{id}/analysis/ai` | 班级知识点去重统计及基于聚合证据的 AI 讲评建议 |
| `GET /school/students/{id}/analysis` | 单个学生的知识点与跨作业频次，家庭端不返回同学或班级建议 |
| `GET /school/classes/{id}/mistakes`、`GET /school/students/{id}/mistakes` | 班级或个人错题，支持按周、月、全部或自选日期查询 |
| `GET /school/classes/{id}/mistakes/archives`、`POST /school/classes/{id}/mistakes/ai` | 班级周月归档、按当前汇总依据生成 AI 讲评建议 |
| `POST /practice/classes/{id}/generate`、`GET/POST /practice/classes/{id}/bank` | 生成变式题草稿、查询班级题库与作答统计、教师确认入库 |
| `DELETE /practice/classes/{id}/bank/{questionId}` | 下架练习题，保留已交卷记录 |
| `GET /practice/students/{id}`、`POST /practice/students/{id}/sessions` | 家庭查看可练知识点、待完成练习与最近 30 轮记录，按知识点和题型随机抽题 |
| `POST /practice/students/{id}/sessions/{sessionId}/submit` | 提交整轮选项，服务端核对答案并返回逐题解析 |

当前迁移版本为 **0010**。0007 引入账号角色、教师空间和共享文件版本，0008 引入班级空间关联、家庭关系、作业提交和反馈历史。`0009_mistake_reports` 增加错题报告归档与 AI 讲评建议，`0010` 增加练习题、练习轮次和逐题作答记录。升级前备份数据库及完整文件目录，在项目根目录执行 `python -m alembic upgrade head`，再用 `python -m alembic current` 核对版本。

### 错题报告与练习

默认服务在启动时及其后每小时检查已结束的自然周与自然月，按北京时间补齐有可判断作答记录的班级报告。归档不调用模型。教师主动请求 AI 分析时只发送汇总数据，服务端会核对报告依据。出题使用教师原题和相关教学信息，草稿经教师核对入库后才可抽取。

学生和关联家长分别持有自己的未交卷练习，每轮有效期为 2 小时。抽题响应不含正确选项和解析。交卷时校验本人身份、学生关联、题目状态和答案完整性。过期、已被替换、重复交卷或包含下架题目时，刷新记录后再操作。

### 家校作业与教师确认

教师在协作空间内创建班级、学生，并为家长或学生发出邀请。学生账号只关联本人，家长可以关联多个获邀孩子。作业包含题目、参考答案及稳定的知识点 ID；发布后保持题目快照不变，修改内容应新建作业。家庭端不返回参考答案字段，也不能查看未发布作业。

每次提交支持文字和最多 2 张 JPEG/PNG/WebP 照片，每张最多 5 MB、2000 万像素。后端解码、缩放并去除 EXIF，照片仅通过鉴权接口读取。选择附件不会自动调用模型；提交者明确同意 AI 处理后，教师还需主动触发 AI 批改。未同意时可人工核对发布。

AI 必须按题号提供可核对原文：引文来自提交文字或指定照片转录，看不清或缺少证据标为 `insufficient`，不凭空判错、不给总分或排名。结果先存教师草稿，教师编辑并发布后家庭端才可见。准备新的草稿时，先前已发布反馈继续保留；重交生成独立尝试，不覆盖旧照片或反馈。家长可确认已读、在该次作业下留言。统计只使用每份作业、每名学生的最新提交及教师已发布结果，同一学生在同一知识点不因重复题目、重交而重复计数；未核对和证据不足单独列出。

作业、批改和共享文件更新使用版本校验，过期修改返回 409。模型请求期间释放数据库事务，结果返回后再次核对身份、权限及最新提交，避免成员被移除或学生重交后保存过期结果。共享协作是版本化文件和留言，不是实时同时编辑器。

班级 AI 讲评建议只接收匿名聚合统计，属于待教师核对的教学建议，不会自动成为学生正式评价或向家长发布。“证据不足”只说明本次材料不足，不能据此推断练习量、能力、态度或家庭原因；未提交、未核对也不能当作不会。建议应先补充证据，或在教师确认器材、安全及控制条件后实施活动，不把未观察的现象或未经支持的实验条件写成事实。提示约束不能保证模型绝不失误，教师仍需对照原始记录核实；接口返回 `reviewNotice` 提醒使用边界。

在项目根目录的本地 `.env` 设置 `DEEPSEEK_API_KEY`，重启 FastAPI。在首页登录后进入「AI 对话」发送文字，即可使用 DeepSeek。会话历史保存在浏览器，请求发送近期文字和本轮选中的图片。Flash 支持图片分析；PDF/DOCX 会通过后端提取文字，TXT/CSV 读取文字后作为本轮参考资料发送给模型，每份文档最多 5 MB。长文档只发送预算内摘录并显示范围提示，刷新后丢失原文件的附件需重新选择；XLSX 请先转为 CSV。密钥由后端读取，FastAPI 需要能直接通过 HTTPS 访问 `api.deepseek.com`。

### 技能调用与 ppt-master

FastAPI 直接连接 DeepSeek，并调用项目内置工具。运行网站只需项目的 Python 环境和原有后端配置。

- `search_images` 从 Bing 图片搜索获取配图和来源提示。
- `draw_image` 默认绘制本地示意图。可在 `.env` 配置 `IMAGE_API_KEY`、`IMAGE_API_BASE` 和 `IMAGE_MODEL`，使用兼容的图片生成服务。
- 明确要求生成课件时，后端用所选 DeepSeek 模型逐页策划、编写结构化内容和审稿，检查页数、板书密度、图解标注和教师备注后才导出可编辑的 16:9 PPTX。支持可编辑原理图、过程、对照、实验、重点数值和课堂迁移等版式。开启「联网搜索」后，观察页可以查找公开配图；找图失败时保留观察文字并在回复中说明。
- `search_web` 仅在聊天界面勾选「联网搜索」时可用。成功请求按 DeepSeek 搜索用量计费。

### 文件存储、备份与回退

可用 `SKILL_ARTIFACT_DIR` 和 `SKILL_MEDIA_DIR` 自定义存放目录，默认结构如下：

| 目录 | 保存内容 |
| --- | --- |
| `backend/artifacts/<教师ID>/` | PPTX、元数据及可编辑源 JSON；历史版本会引用这些文件 |
| `backend/artifacts/.diagnosis-photos/` | 教师个人实验记录诊断照片，不与家校作业自动共享 |
| `backend/artifacts/.homework-photos/` | 家校作业的私有规范化照片，提交记录引用其存储 ID |
| `backend/artifacts/.collaboration-files/` | 按空间与随机存储 ID 保存的不可变共享文件版本 |
| `backend/media/` | 课堂配图及相关素材 |

**备份整个 artifact 根目录，包含所有以点开头的子目录和其他运行文件。不要只复制 PPTX、教师数字目录，或使用遗漏隐藏目录的通配符。** 同时备份完整 media 目录、同一时间点的 MySQL 逻辑备份、对应源码版本与私下保存的环境配置。暂停业务写入后再取得一致快照；只备份数据库无法恢复照片和共享版本，只有文件也无法恢复账号与权限关系。浏览器保存的会话等本地数据不包含在数据库备份内。

不得将 **0010 数据库直接交给旧代码运行**。旧代码可能不了解家庭角色及访问边界。回退应在独立数据库和独立文件目录中恢复改造前的配套备份，再使用对应旧源码验证。保留现有系统及新数据供后续迁移。0010 和 0009 会阻止删除已有练习和报告的表，0008 在已有家庭账号、空间班级或家校业务记录时拒绝破坏性降级，0007 也会阻止含家庭账号的角色字段降级。这些保护不能代替完整备份。容器备份与部署步骤见 [部署说明](../deploy/README.md)。

运行接口测试：

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest backend/tests
```

默认测试使用临时 SQLite。设置 `WORKBENCH_TEST_DATABASE_URL` 可在 MySQL 中运行同一套测试，必须指向专用、空的 `*_test` 数据库。测试会在该库运行迁移和回滚。
