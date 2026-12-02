# 小学科学 AI 教师工作台

**Primary School Science AI Teacher Workbench**

以小学科学为首个应用场景的 AI 实验教学工作台：把教材资料、可编辑 PPTX、评价量表、实验记录单诊断和课后讲评串成同一个教学流程。内置初中物理配置包，用同一套界面和后端扩展学科。

项目强调**可核对证据、教师确认、可编辑产物和版本恢复**。AI 判断和视觉抽检都可能出错，不代表课标认证或自动评分。

[GitHub](https://github.com/taojunliang1/Primary-School-Science-AI-Teacher-Workbench) · [Gitee](https://gitee.com/tao_jl/primary-school-science-ai-teacher-workbench)

**2026-12-03 更新：**跨学科备课、实验记录单 AI 诊断、讲评页回写与成长反馈卡；同步包含 AI 调用恢复、长课件稳定性与内容质量修复。

[图文操作指南](docs/teacher-guide.md) · [本次更新汇总](docs/2026-12-03-版本同步与更新汇总.md) · [实施评估与回退说明](docs/2026-12-03-跨学科与实验诊断闭环实施评估.md) · [部署说明](deploy/README.md)

![当前 AI 教师工作台首页](docs/screenshots/12-home-current.png)

## 从备课到课后反馈

```mermaid
flowchart LR
    A[选择学科与课题] --> B[教材资料与教学目标]
    B --> C[AI 生成可编辑 PPTX]
    C --> D[预览检查 / 单页精修 / 版本历史]
    B --> E[AI 起草评价量表]
    E --> F[教师核对确认]
    F --> G[上传实验记录单照片]
    G --> H[AI 转录与逐项证据诊断]
    H --> I[教师核对原图并确认]
    I --> J[讲评页写入课件新版本]
    I --> K[导出成长反馈卡]
    J --> D
```

1. 进入 **AI 备课中心 → 备课包与课件精修**，选择学科、年级，填写目标和参考资料并保存。可载入学科示例，也可提取教材文档或识读教材照片。
2. 设置页数和模型，生成 PPTX；核对图解、文字、教师讲稿和画面复审结果。支持逐页修改、AI 精修及历史版本恢复。
3. 进入 **AI 教研与学情 → 实验评价量表**，选择同一课题，让 AI 起草量表；核对原文依据后保存。
4. 在页面下方 **实验记录单 · AI 诊断** 上传 1–2 张照片，使用小组代号。点击诊断后才会将图片发送给配置的视觉模型。
5. 对照原图检查转录、证据引文、判定和追问，修正后点击确认。无清晰证据的维度保留“证据不足”，不计算学生总分。
6. 将讲评页追加到本课 PPTX 的新版本，或预览、下载 PNG / SVG 成长反馈卡。原课件历史仍可恢复。

以下新增功能截图使用明确标注的**合成验收样例**，不包含真实学生作业。

![备课包的学科配置](docs/screenshots/07-subjects.png)

![实验记录单与逐项证据诊断](docs/screenshots/08-diagnosis.png)

确认诊断后，可将讲评写入课件新版本，并在同一区域预览或下载成长反馈卡。完整按钮位置、前置条件及常见提示见 [教师操作指南](docs/teacher-guide.md)。

![已确认诊断与讲评反馈操作](docs/screenshots/15-diagnosis-actions.png)

<details>
<summary>查看成长反馈卡示例</summary>

![已确认的成长反馈卡](docs/screenshots/09-feedback-card.png)

</details>

### 一次真实课件质量检查

Flash 生成的 6 页物理课件能够下载，但检查发现电路标签遮挡。此次采用新增的标准串并联预设修订，并同步核对开关状态、正文与讲稿；原文件保留。这组对照属于人工核查后的受约束修订，生成时未开启自动视觉复审。

| 原始生成 | 标准预设修订 |
| --- | --- |
| ![修订前电路标签遮挡](docs/screenshots/10-circuit-before.png) | ![修订后标准可编辑电路](docs/screenshots/11-circuit-after.png) |

学科包现已引导相关课题优先使用标准预设。导出成功仅证明文件可用，教学图解和科学解释仍需要核对。

## 当前能力与边界

| 模块 | 已实现 |
| --- | --- |
| AI 教学工作台 | 可编辑周课表、课程与备课包关联、按账号存储的待办、当日课程及任务统计 |
| AI 备课中心 | 后端持久化备课包，文档提取、教材照片识读、器材清单与待办联动 |
| 可编辑课件 | 分段编写与审稿、可编辑文字/形状/图解、教师备注、PPTX 下载、浏览器画面抽检、单页修改与版本回退 |
| 跨学科配置 | 小学科学与初中物理两套配置；角色、年级、安全要求、图解目录和评价维度参与生成 |
| 实验评价量表 | 根据当前目标与资料起草 3–4 项标准，核对原文依据、确认保存，资料变化后提醒重新核对 |
| 实验记录诊断 | 图片转录、逐项证据与追问、教师确认、诊断历史、私有图片读取与删除 |
| 讲评与反馈 | 追加一页证据对照讲评并保存新课件版本；生成含下一步行动的 PNG / SVG 成长反馈卡 |
| AI 对话 | DeepSeek 流式对话、模型选择、图片输入、工具执行进度、Markdown / 公式 / 表格、文件下载 |
| 原有教学筹备 | 科学课件模板、六步探究编辑、案例/论文/心得文献库；这些本地编辑页面继续保留 |
| 部署与工程 | JWT、MySQL / Alembic、Docker Compose、Linux Chromium 与中文字体、CI 配置 |

**数据存储边界：**登录账号的待办、课表、备课包、课件历史、量表及诊断保存在服务端；原有文献库、探究编辑、部分模板草稿和聊天历史仍使用浏览器本地存储。换浏览器前请导出需要保留的本地内容。

**尚未实现：**支付订阅、商业算力账本、账号级 BYOK 密钥托管、多租户团队空间、学生端、完整班级作业系统、3D 实验、Redis / Celery 任务持久化。当前没有公网 Demo。现有视觉调用预算只是保护措施，不是收费系统。

## 技术与目录

Vue 3 Composition API + JavaScript + Element Plus + Vite + Axios；Python FastAPI + SQLAlchemy + Alembic + MySQL；模型在后端调用，不把 API Key 发送到前端。网站不依赖桌面 DeepSeek Harness 进程。

```mermaid
flowchart TB
    UI[Vue 教师工作台] -->|JWT / REST / SSE| API[FastAPI]
    API --> DB[(MySQL 教学数据与版本)]
    API --> Model[DeepSeek 文本与视觉 API]
    API --> Subjects[学科 JSON 配置]
    API --> Engine[结构化课件与可编辑 PPTX 引擎]
    Engine --> Browser[Chromium 离线预览与视觉抽检]
    API --> Files[按账号隔离的课件 / 图片 / 诊断照片]
```

```text
backend/
  subjects/                学科配置包及扩展说明
  courseware.py            AI 课件规划、编写、审稿与修订
  skill_runtime/           图解、SVG 预览、PPTX 导出
  prep.py / rubrics.py     备课包、课件版本与评价量表
  diagnosis.py             实验照片诊断、确认与讲评回写
  feedback_card.py         成长反馈卡排版与图片导出
  migrations/              数据库迁移（当前 0006）
src/components/            工作台各功能页面
src/data/                  API 调用与前端数据逻辑
deploy/                    容器初始化、私密配置与反向代理示例
docs/                      操作说明、截图、实施记录与回退说明
```

添加学科请阅读 [学科配置包说明](backend/subjects/README.md)。图解和教学内容仍需按实际学科验证，新增 JSON 不等于自动完成该学科的质量验收。

## 本地启动

已有本机环境时，在项目根目录执行：

```powershell
.\start-workbench.ps1
```

打开 <http://127.0.0.1:8000/>。更新前端后执行 `npm run build`；更新后端后重启服务；更新数据库结构前先备份，再执行：

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
```

首次安装请按 [后端说明](backend/README.md) 配置 Python、MySQL、私密 `.env` 和教师账号，再执行 `npm ci`、`npm run build`。开发时可单独运行 `npm run dev`，访问 <http://127.0.0.1:5173/>；它需要同时运行 FastAPI。

Vue 页面不能通过双击 `index.html` 打开，必须由 Vite 或构建后的 HTTP 服务提供。

## Docker 部署配置

安装并启动 Docker Engine / Docker Desktop，然后执行：

```bash
python deploy/configure.py
docker compose --env-file .env.docker up --build -d
```

首次命令交互设置新容器的教师密码与可选 DeepSeek API Key，自动生成数据库密码和 JWT 密钥；不会覆盖本机 `.env`。容器启动时执行迁移，只有账号不存在时才创建账号，后续启动不会重置密码。

浏览器打开 <http://127.0.0.1:8080/>。默认只绑定本机，关闭自动登录，数据库不开放宿主端口。数据与生成文件写入持久卷。此方式建立独立数据库，不会自动导入本机原有数据。

Windows 插件识别问题、升级、备份及公网部署准备见 [部署指南](deploy/README.md)。没有配置模型密钥时，管理功能仍可用，AI 功能会提示配置。

## 开发检查

```bash
pip install -r backend/requirements-dev.txt
python -m pytest backend/tests -q
npm ci
node --test tests/*.test.mjs
npm run build
```

Linux 运行成长卡 PNG 测试需要中文字体，例如 `fonts-noto-cjk`；课件浏览器预览还需要 Chromium。Docker 镜像和 CI 分别安装相应依赖。自动化测试使用隔离数据库和模拟模型，真实模型与容器验收结果另见实施记录。

`.env*`、`.runtime/`、生成文件、数据库备份、`node_modules/`、`dist/` 不提交到仓库。不要把真实学生照片或模型密钥放进示例与截图。

## 许可证与后续方向

本仓库继续使用 [GPL-3.0](LICENSE)，本次未更换协议。允许商业使用不等于可以忽略许可证要求；未来如拆分核心引擎或提供托管服务，需要先核对代码权属、依赖许可和服务边界。

后续优先验证真实课堂的诊断可靠性、教师修正成本及每份课件的成本，再设计团队协作和商业额度。原始首页基线标签 `v0.1.0-frontend-baseline` 与历次改造文档保留，具体回退请区分源码、数据库和生成文件。
