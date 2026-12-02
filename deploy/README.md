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

容器内 MySQL 不发布宿主端口；网页默认仅绑定 `127.0.0.1`。`AUTO_LOGIN=false` 已固定于部署配置，禁止将本机便利登录当作公开 Demo 的登录方式。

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
| mysql_data | 教师账户、课题、课件版本、量表、诊断、课表和待办 |
| workbench_files | PPTX、课件源数据、配图、诊断照片、视觉预算文件 |

应用启动先等待数据库，再执行 Alembic 到当前版本（0006），然后按需创建初始教师。健康检查同时检查 API 和数据库。容器不包含宿主机 `.env`、学生照片、历史课件或 `.runtime` 备份。

Chromium 只渲染本项目从 PPTX 重建的离线 SVG，并限制资源加载；没有执行模型返回的任意网页。容器中显式使用 `SLIDE_PREVIEW_NO_SANDBOX=true` 兼容 Docker 非特权运行，宿主机默认不启用这个选项。后续若接收外部任意 HTML，应另外隔离渲染服务，不能沿用该信任前提。

## 更新与查看日志

先备份数据库和生成文件，再更新源码并运行：

```bash
docker compose --env-file .env.docker up --build -d
docker compose --env-file .env.docker logs --tail 80 app
```

修改 `.env.docker` 的模型密钥后需要重新创建应用容器：

```bash
docker compose --env-file .env.docker up -d --force-recreate app
```

运行 `stop` 可暂停，`start` 可恢复；普通 `down` 不删除命名卷。**不要使用 `down -v` 来升级或解决启动问题**，它会删除该部署的数据库和文件卷。

## 备份与恢复原则

1. 暂停业务写入，记录当前 Git 提交、数据库迁移版本以及 Compose 项目名称。
2. 将 MySQL 做逻辑备份，并备份 `workbench_files` 卷；只备份数据库不能恢复 PPTX 和照片。
3. 私下保存 `.env.docker`，存放位置应限制读取；Git 仓库不承担密钥和运行数据备份。
4. 恢复到一个独立 Compose 项目/空数据库验证，再切换访问地址；不要直接用旧文件覆盖正在运行的网站。
5. 数据库回退必须与源码版本配套。0006 的降级会删除诊断表和学科字段；有跨学科同名课题时会拒绝降级，避免静默丢失。

本轮已有 Windows 原网站的源码 ZIP 与 MySQL SQL 快照，具体路径见 [本次实施记录](../docs/2026-12-03-跨学科与实验诊断闭环实施评估.md)。容器部署不是该本机备份的自动恢复工具。

## 公网部署准备

取得服务器和域名后再处理公网部署。当前 `nginx-workbench.conf.example` 是 HTTPS 反向代理模板：需要替换域名和证书路径，保持后端绑定本机；流式接口关闭代理缓冲并设置较长超时。没有有效证书时不要直接照抄启动 HTTPS 服务。

公网体验还需落实：访客账户与权限、全模型调用配额、滥用限制、数据保留/删除规则、日志脱敏、备份恢复演练和真实负载验证。当前本地视觉预算不覆盖全部模型调用，也不具备支付或充值账本语义。

此仓库仍使用 GPL-3.0；部署与托管服务不会自动改变源代码许可证。参见 [Docker Compose 应用模型](https://docs.docker.com/compose/intro/compose-application-model/) 了解服务、配置和持久卷的关系。
