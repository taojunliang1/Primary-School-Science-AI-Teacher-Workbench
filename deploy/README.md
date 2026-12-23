# 本地容器与部署配置

当前交付支持本地运行与部署准备。没有创建公网服务器、域名、支付账户或公开体验账号。Docker 版本建立独立数据库，不会自动迁移 Windows 本机网站的数据。

## 首次启动

需要已运行的 Docker Engine / Docker Desktop、Compose v2，以及用于生成私密配置的 Python 3。首次构建会下载 Node/Python/MySQL 镜像、Chromium、中文字体和依赖，受网络速度影响。

在项目根目录执行：

```bash
python deploy/configure.py
docker compose --env-file .env.docker up --build -d
docker compose --env-file .env.docker ps
```

配置程序交互读取教师密码（12–128 字符）和可选 DeepSeek API Key，随机生成数据库密码与 JWT_SECRET；文件已存在时拒绝覆盖。私密文件 `.env.docker` 被 Git 忽略，不要将它发到聊天、截图或提交到仓库。API Key 留空时可体验管理功能，AI 操作会提示尚未配置。

打开 <http://127.0.0.1:8080/>，默认用户名 `teacher`，密码为刚刚设置的密码。已有账户不会因重启而改密码。

容器内 MySQL 不发布宿主端口；网页默认仅绑定 `127.0.0.1`。`AUTO_LOGIN=false` 已固定于部署配置；本机 `.env` 也应保持关闭。家长、学生和教师使用独立账号，不能通过自动登录共享默认教师身份。

初始教师登录后创建协作空间、班级与学生，按需邀请其他教师、家长或学生。邀请式注册要求有效、未使用且未撤销的邀请码，不提供自由注册。其他教师可以被授予编辑或只读权限。家长仅能访问关联孩子的作业、已发布反馈、错题和练习记录，学生账号只关联本人。协作与家校 API 始终要求 JWT，家长和学生不能使用教师专属 API。不要把初始教师账号作为全员体验账号。

## Windows Docker Desktop 插件兼容

如果 `docker compose` 提示未找到命令，但 Docker Desktop 已安装，可用项目包装脚本。它只在插件发现失败时创建被忽略的项目临时配置，不覆盖用户的 Docker 设置：

```powershell
.\deploy\compose.ps1 --env-file .env.docker up --build -d
.\deploy\compose.ps1 --env-file .env.docker ps
```

后文的 `docker compose` 可替换为 `.\deploy\compose.ps1`。包装脚本使用 Docker Desktop 默认安装位置；非默认安装请修复 PATH/CLI 插件配置。

## 运行结构

| 服务或卷 | 内容 |
| --- | --- |
| app | 构建后的 Vue 页面、FastAPI、结构化课件引擎、无头 Chromium、中文字体；以非 root 用户运行 |
| db | MySQL 8.4，独立应用账号及 UTF-8 编码 |
| mysql_data | 独立角色账号、邀请与成员关系、班级学生、作业与历次提交、批改与反馈、错题报告、同类题库、练习记录，以及原有备课、诊断、课表和待办 |
| workbench_files | `/data/artifacts` 和 `/data/media`：PPTX、课件源数据、配图、诊断照片、家校作业照片、共享文件全部版本及视觉预算文件 |

应用启动先等待数据库，再执行 Alembic 到当前版本（**0010**），然后按需创建初始教师。0007 引入角色、邀请、教师协作空间与共享版本，0008 增加班级空间关联、家庭关系、作业和反馈。从 0008 升级时自动依次应用 `0009_mistake_reports` 和 `0010`，新增错题报告、讲评建议、题库与练习记录。健康检查同时检查 API 和数据库。容器镜像不包含宿主机 `.env`、学生照片、历史课件或 `.runtime` 备份。

默认应用容器启动时和其后每小时检查班级周报、月报，按北京时间补齐已结束且有可判断作答记录的周期。归档无需额外服务，也不会自动调用模型。

文件卷内部除教师编号目录外，还包含 `/data/artifacts/.diagnosis-photos/`、`.homework-photos/` 和 `.collaboration-files/` 等点前缀目录。它们分别保存个人诊断、家校作业的照片及共享文件版本；下载均由后端按账号关系鉴权，不能将这些目录直接挂为 Nginx 静态资源。协作文件最大 20 MB，家校作业一次最多 2 张、每张最多 5 MB 的照片；代理需允许 Base64 编码后的请求体，现有反向代理模板预留了相应空间。

AI 批改先保存教师草稿，家庭只看到教师发布的反馈；班级 AI 讲评建议也需教师核对，不是自动形成的正式结论。聚合统计不包含学生原答，不能用“证据不足”推断练习量、能力或家庭原因。上线验收应检查这一人工确认流程及家庭端的草稿隔离。

Chromium 只渲染本项目从 PPTX 重建的离线 SVG，并限制资源加载；没有执行模型返回的任意网页。容器中显式使用 `SLIDE_PREVIEW_NO_SANDBOX=true` 兼容 Docker 非特权运行，宿主机默认不启用这个选项。后续若接收外部任意 HTML，应另外隔离渲染服务，不能沿用该信任前提。

## 更新与查看日志

先备份数据库和生成文件，再更新源码并运行：

```bash
docker compose --env-file .env.docker up --build -d
docker compose --env-file .env.docker logs --tail 80 app
docker compose --env-file .env.docker exec db mysql -u science_app -p science_workbench -e "SELECT version_num FROM alembic_version"
```

最后一条命令会提示输入容器数据库密码，使用本机 `.env.docker` 中的 `MYSQL_PASSWORD`。确认迁移版本为 `0010` 后，在教师端“AI 错题与练习”检查历史反馈和题库，在家庭入口 `/#family` 核对关联学生的错题及练习记录。

修改 `.env.docker` 的模型密钥后需要重新创建应用容器：

```bash
docker compose --env-file .env.docker up -d --force-recreate app
```

运行 `stop` 可暂停，`start` 可恢复；普通 `down` 不删除命名卷。**不要使用 `down -v` 来升级或解决启动问题**，它会删除该部署的数据库和文件卷。

## 备份与恢复原则

1. 暂停业务写入，记录当前 Git 提交、数据库迁移版本以及 Compose 项目名称。
2. 将 MySQL 做逻辑备份，并备份**完整 `workbench_files` 卷**，包括整个 artifact 根目录、所有点前缀目录和 media 素材目录。不要只打包 `*.pptx`、教师数字目录或遗漏隐藏目录的 `*` 通配结果。只备份数据库不能恢复 PPTX、照片和共享文件；只备份文件不能恢复家庭关联、邀请权限和版本引用。
3. 私下保存 `.env.docker`，存放位置应限制读取；Git 仓库不承担密钥和运行数据备份。
4. 恢复到一个独立 Compose 项目/空数据库验证，再切换访问地址；不要直接用旧文件覆盖正在运行的网站。
5. 回退时用改造前的 SQL、完整文件目录和对应旧源码组成独立环境，再验证登录、权限、下载和数据一致性。**不能将 0010 数据库直接配旧镜像或旧代码运行**。旧版本可能不认识家长、学生角色，存在越权风险。0010 和 0009 会阻止删除已有练习和报告的表，0008 会在已有家庭账号、空间班级或家校记录时拒绝删除，0007 会拒绝删除含家庭账号的角色字段，0006 对跨学科同名课题也有保护。MySQL 的部分结构变更可独立提交，这些保护不能替代配套备份和另库恢复。

恢复核对须覆盖至少一个教师空间的文件历史下载、一个家庭关联学生的照片和已发布反馈，并确认另一家庭不能访问。旧系统不含新协作功能，回退后产生的新提交不会自动合并回来；切换前保留现有数据库与文件卷，明确后续数据迁移安排。

本轮已有 Windows 原网站的源码 ZIP 与 MySQL SQL 快照，具体路径见 [家校协同实施存档](../docs/2026-12-03-家校协同与教师协作实施存档.md)；此前诊断改造另见 [原实施记录](../docs/2026-12-03-跨学科与实验诊断闭环实施评估.md)。容器部署不是这些本机备份的自动恢复工具。

## 公网部署准备

取得服务器和域名后再处理公网部署。当前 `nginx-workbench.conf.example` 是 HTTPS 反向代理模板：需要替换域名和证书路径，保持后端绑定本机；流式接口关闭代理缓冲并设置较长超时。没有有效证书时不要直接照抄启动 HTTPS 服务。

当前已实现邀请账号、教师空间成员权限和家庭关联隔离，但没有匿名访客 Demo。公网体验还需落实：独立的演示数据与体验策略、全模型调用配额、滥用限制、数据保留/删除规则、日志脱敏、备份恢复演练和真实负载验证。日志与监控不要记录邀请码、JWT、照片 Base64 或学生作业原文。当前本地视觉预算不覆盖全部模型调用，也不具备支付或充值账本语义。

此仓库仍使用 GPL-3.0；部署与托管服务不会自动改变源代码许可证。参见 [Docker Compose 应用模型](https://docs.docker.com/compose/intro/compose-application-model/) 了解服务、配置和持久卷的关系。
