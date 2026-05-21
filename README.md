# Agent Repo 使用教程

`agent-repo` 是一个用于集中收集、管理、同步和一键安装 Agent 配置资源的私有仓库。

它适合解决这类问题：

- 每新建一个项目目录，都要重复配置 `skills`、`agents`、`mcp`、`commands`、`hooks`、`roles`。
- 在网上或本机发现好用的资源后，缺少统一收集方式。
- 换电脑、重装 Agent、创建新项目时，希望快速恢复常用配置。
- 希望把个人 Agent 工作流版本化，并同步到 GitHub 私有仓库。

当前第一版支持：

- `Codex`
- `Claude`

资源类型包括：

- `skills`
- `agents`
- `mcp`
- `commands`
- `hooks`
- `roles`
- `profiles`

---

## 一、核心概念

这个仓库不是简单复制整个 `.codex` 或 `.claude` 目录，而是采用：

```text
资源仓库 + manifest 元数据 + profile 组合 + adapter 安装器
```

这样做有几个好处：

- 可以只安装某一个 `skill`、某一个 `mcp` 或某一个 `hook`。
- 可以把多个资源组合成一个 `profile`，一条命令安装一组常用配置。
- 不会把真实 token、数据库连接串、本机绝对路径直接提交到 GitHub。
- 后续可以继续增加新的 Agent 适配器，比如 Gemini、Cursor、Claude Code 变体等。

---

## 二、目录结构

当前仓库主要结构如下：

```text
agent-repo/
├── agentkit/                  # Python CLI 工具源码
│   ├── adapters/              # Codex / Claude 安装适配器
│   ├── cli.py                 # 命令行入口
│   ├── repository.py          # 资源发现、校验、profile 展开
│   └── simple_yaml.py         # 内置简易 YAML 解析器
├── bin/
│   └── agentkit.js             # npm 全局命令入口
├── profiles/                  # 资源组合配置
│   └── bootstrap.yaml
├── resources/                 # 所有可复用资源
│   ├── skills/
│   ├── agents/
│   ├── mcp/
│   ├── commands/
│   ├── hooks/
│   └── roles/
├── schemas/                   # manifest 编写说明
│   └── manifest.schema.md
├── tests/                     # 自动化测试
├── .env.example               # 环境变量示例，不能放真实密钥
├── .gitignore
├── package.json               # npm 包配置
└── README.md
```

每个资源都有自己的目录和 `manifest.yaml`：

```text
resources/skills/sample-skill/
├── manifest.yaml
└── SKILL.md
```

---

## 三、安装前准备

### 1. 全局安装 CLI（推荐）

发布到 npm 后，可以在任意目录安装：

```powershell
npm install -g @lucashu/agentkit
```

安装后直接运行：

```powershell
agentkit list
agentkit doctor
agentkit install skill
```

全局命令会默认使用 npm 包内置的资源仓库，因此不需要先进入项目目录。

如果你要操作自己的资源仓库，可以显式指定：

```powershell
cd C:\path\to\agent-repo
agentkit list
```

本地开发也使用 npm 入口。在仓库根目录执行：

```powershell
npm install -g .
agentkit list
```

修改本地代码后，重新执行一次安装即可让全局 `agentkit` 命令使用最新源码：

```powershell
npm install -g .
```

如果使用的是 npm 上发布的版本，更新全局安装可以用：

```powershell
npm upgrade -g @lucashu/agentkit
```

`npm update -g @lucashu/agentkit` 是等价写法。

如果后续包名改成未加 scope 的 `agentkit`，对应命令才是：

```powershell
npm upgrade -g agentkit
```

### 2. 确认运行环境

`agentkit` 的 npm 包是命令入口，内部仍然调用 Python 模块，所以本机需要 Python，但日常和本地开发都不直接使用底层 Python 命令：

```powershell
python --version
```

建议使用 Python 3.10 或更高版本。

当前工具没有外部依赖，不需要先安装 `PyYAML`、`click` 等库。

### 3. 本地开发：进入仓库目录

```powershell
cd C:\Users\Administrator\Desktop\agent-repo
```

### 4. 本地开发：验证 npm CLI 是否可用

```powershell
npm install -g .
agentkit list
```

如果能看到类似输出，说明工具可以运行：

```text
sample-skill    skill   codex,claude    Minimal example skill for bootstrapping the repository
sample-reviewer agent   codex,claude    Minimal reusable code review agent prompt
```

---

## 四、常用命令总览

### 查看所有资源

```powershell
agentkit list
```

输出内容包括：

- 资源 ID
- 资源类型
- 支持的 Agent
- 描述

### 校验仓库

```powershell
agentkit validate
```

如果一切正常，会输出：

```text
OK
```

这个命令会检查：

- 是否有重复资源 ID
- `manifest.yaml` 是否缺少关键字段
- `files` 声明的文件是否真实存在
- `templates` 声明的模板是否真实存在

### 查看仓库健康状态

```powershell
agentkit doctor
```

示例输出：

```text
Repository: C:\Users\Administrator\Desktop\agent-repo
Resources: 6
Profiles: 1
Adapters: claude, codex
Git: available
Validation: OK
```

### 添加资源

```powershell
agentkit add
```

不传参数时会进入交互式向导。

也可以使用参数一次性添加：

```powershell
agentkit add `
  --id python-reviewer `
  --name "Python Reviewer" `
  --type skill `
  --description "Review Python code quality" `
  --supports codex,claude `
  --file C:\path\to\SKILL.md
```

### 安装资源

交互式安装 skill：

```powershell
agentkit install skill
```

工具会依次让你选择：

1. 要安装的 skill：使用上下箭头移动，按空格选择一个或多个 skill，按 Enter 进入下一步
2. 安装到哪个 Agent：`codex` 或 `claude`
3. 安装级别：`global` 或 `project`
4. 是否应用安装计划

安装位置规则：

| Agent | Level | 安装根目录 |
| --- | --- | --- |
| `codex` | `global` | `$env:USERPROFILE\.codex` |
| `claude` | `global` | `$env:USERPROFILE\.claude` |
| `codex` | `project` | 当前项目目录下的 `.codex` |
| `claude` | `project` | 当前项目目录下的 `.claude` |

具体文件仍由 adapter 写入根目录下的子目录，例如 skill 会作为完整目录写入 `<target>/skills/<resource-id>/`。

例如在项目目录 `my-app` 中选择 `claude + project` 安装 `firecrawl`，最终路径是：

```text
my-app/.claude/skills/firecrawl/
```

安装单个资源到 Codex：

```powershell
agentkit install `
  --agent codex `
  --target "$env:USERPROFILE\.codex" `
  --resource sample-skill `
  --yes
```

安装单个资源到 Claude：

```powershell
agentkit install `
  --agent claude `
  --target "$env:USERPROFILE\.claude" `
  --resource sample-reviewer `
  --yes
```

### 安装 profile

```powershell
agentkit install `
  --agent codex `
  --target "$env:USERPROFILE\.codex" `
  --profile bootstrap `
  --yes
```

`profile` 是一组资源的集合，适合把常用配置打包成“快捷安装方案”。

### 交互式选择资源安装

如果不传 `--resource` 和 `--profile`，工具会列出资源让你选择：

```powershell
agentkit install `
  --agent codex `
  --target "$env:USERPROFILE\.codex"
```

在真实终端中，资源、Agent 和 level 都会以键盘菜单展示：

- 上下箭头移动光标。
- 选择资源时按空格勾选一个或多个资源。
- 按 Enter 确认并进入下一步。

如果命令运行在脚本、管道或自动化测试中，工具会回退到编号或资源 ID 输入，方便兼容自动化场景。

### 同步前检查 Git 状态

```powershell
agentkit validate
git status --short
```

当前版本的 `sync` 会做两件事：

1. 运行仓库校验。
2. 显示 `git status --short`。

它不会自动提交或推送，避免误把未检查内容同步到远程。

---

## 五、资源类型说明

### 1. Skills

目录：

```text
resources/skills/
```

用途：

- 存放可复用的 Agent 技能说明。
- 例如代码审查、网页抓取、文档生成、调试流程、翻译流程等。

示例：

```text
resources/skills/sample-skill/
├── manifest.yaml
└── SKILL.md
```

安装到 Codex 时，会复制到：

```text
<target>/skills/
```

安装到 Claude 时，会复制到：

```text
<target>/skills/
```

注意：skill 会保留资源目录结构。例如 `firecrawl` 会安装为：

```text
<target>/skills/firecrawl/
├── SKILL.md
└── rules/
```

### 2. Agents

目录：

```text
resources/agents/
```

用途：

- 存放可复用的子 Agent、角色 Agent 或专门任务 Agent。
- 例如 `code-reviewer`、`researcher`、`frontend-designer`。

示例：

```text
resources/agents/sample-reviewer/
├── manifest.yaml
└── reviewer.md
```

### 3. MCP

目录：

```text
resources/mcp/
```

用途：

- 存放 MCP Server 的配置模板。
- 例如 PostgreSQL、filesystem、browser、GitHub、Notion 等 MCP。

MCP 通常包含敏感信息，所以不要把真实连接串写进模板。应该使用变量：

```toml
[mcp_servers.postgres.env]
DATABASE_URI = "${DATABASE_URI}"
```

然后在 `manifest.yaml` 中声明：

```yaml
variables:
  - DATABASE_URI
```

安装时，如果环境变量不存在，工具会拒绝安装并提示缺少变量。

### 4. Commands

目录：

```text
resources/commands/
```

用途：

- 存放 slash commands 或常用命令模板。
- 例如 `/sync`、`/review`、`/release`。

当前示例 `sample-sync` 只支持 Claude。

### 5. Hooks

目录：

```text
resources/hooks/
```

用途：

- 存放 hook 脚本或 hook 配置片段。
- 例如工具调用前检查、任务结束通知、权限请求记录等。

注意：

- hook 脚本可能执行本机命令，安装前应该检查内容。
- 不要把本机私有路径和真实密钥写死到 hook 中。

### 6. Roles

目录：

```text
resources/roles/
```

用途：

- 存放可复用角色提示词。
- 例如架构师、审稿人、产品经理、研究员等。

---

## 六、manifest.yaml 编写教程

每个资源都必须有一个 `manifest.yaml`。

最小示例：

```yaml
id: sample-skill
name: Sample Skill
type: skill
description: Minimal example skill
supports:
  - codex
  - claude
files:
  - SKILL.md
```

### 必填字段

| 字段 | 说明 |
| --- | --- |
| `id` | 全仓库唯一的资源 ID，建议使用小写字母、数字和短横线 |
| `name` | 展示名称 |
| `type` | 资源类型：`skill`、`agent`、`mcp`、`command`、`hook`、`role` |
| `description` | 简短说明 |
| `supports` | 支持哪些 Agent，例如 `codex`、`claude` |

### 常用可选字段

| 字段 | 说明 |
| --- | --- |
| `tags` | 标签，后续可用于过滤和交互选择 |
| `files` | 安装时要复制的文件 |
| `templates` | 安装时要渲染的配置模板 |
| `variables` | 模板依赖的环境变量 |
| `source` | 来源 URL 或来源说明 |
| `version` | 资源版本 |

### 带模板的 MCP 示例

```yaml
id: sample-postgres-mcp
name: Sample Postgres MCP
type: mcp
description: Template-only Postgres MCP configuration for Codex
supports:
  - codex
tags:
  - database
  - example
variables:
  - DATABASE_URI
templates:
  codex_config: codex.toml.tpl
```

对应模板：

```toml
[mcp_servers.postgres]
command = "postgres-mcp"
args = ["--access-mode=unrestricted"]
enabled = true

[mcp_servers.postgres.env]
DATABASE_URI = "${DATABASE_URI}"
```

---

## 七、Profile 使用教程

`profile` 用来把多个资源组合成一组配置。

例如：

```yaml
id: bootstrap
name: Bootstrap
resources:
  - sample-skill
  - sample-reviewer
  - sample-postgres-mcp
```

安装：

```powershell
agentkit install `
  --agent codex `
  --target "$env:USERPROFILE\.codex" `
  --profile bootstrap `
  --yes
```

建议你根据工作流创建多个 profile：

```text
profiles/
├── bootstrap.yaml      # 新机器基础配置
├── frontend.yaml       # 前端项目常用配置
├── backend.yaml        # 后端项目常用配置
├── research.yaml       # 搜索、抓取、研究相关配置
└── writing.yaml        # 写作、翻译、发布相关配置
```

---

## 八、敏感信息处理

原则：

```text
仓库只存模板，不存真实密钥。
```

不要提交：

- API Key
- GitHub Token
- 数据库密码
- MCP 真实连接串
- 本机私有绝对路径
- 公司内部系统凭证

推荐做法：

1. 在模板里使用 `${VAR}`。
2. 在 `manifest.yaml` 的 `variables` 中声明变量名。
3. 在 `.env.example` 中给出示例。
4. 在本机环境变量里设置真实值。

PowerShell 设置临时环境变量：

```powershell
$env:DATABASE_URI="postgresql://user:password@localhost:5432/database"
```

然后再安装：

```powershell
agentkit install `
  --agent codex `
  --target "$env:USERPROFILE\.codex" `
  --resource sample-postgres-mcp `
  --yes
```

如果没有设置变量，会看到类似提示：

```text
Missing variables: DATABASE_URI
```

---

## 九、Codex 安装说明

Codex 默认目标目录通常是：

```powershell
$env:USERPROFILE\.codex
```

安装 skill：

```powershell
agentkit install `
  --agent codex `
  --target "$env:USERPROFILE\.codex" `
  --resource sample-skill `
  --yes
```

安装 profile：

```powershell
$env:DATABASE_URI="postgresql://user:password@localhost:5432/database"

agentkit install `
  --agent codex `
  --target "$env:USERPROFILE\.codex" `
  --profile bootstrap `
  --yes
```

当前 Codex adapter 的行为：

| 资源类型 | 安装位置 |
| --- | --- |
| `skill` | `<target>/skills/<resource-id>/` |
| `agent` | `<target>/agents/` |
| `command` | `<target>/commands/` |
| `hook` | `<target>/hooks/` |
| `role` | `<target>/roles/` |
| `mcp` | `<target>/config.d/<resource-id>.toml` |

注意：

- 当前版本不会直接修改 `.codex/config.toml`。
- MCP 会生成独立的 `config.d/*.toml` 片段，方便你检查和手动合并。
- 后续可以增强为自动合并配置。

---

## 十、Claude 安装说明

Claude 默认目标目录通常是：

```powershell
$env:USERPROFILE\.claude
```

安装 agent：

```powershell
agentkit install `
  --agent claude `
  --target "$env:USERPROFILE\.claude" `
  --resource sample-reviewer `
  --yes
```

安装 command：

```powershell
agentkit install `
  --agent claude `
  --target "$env:USERPROFILE\.claude" `
  --resource sample-sync `
  --yes
```

当前 Claude adapter 的行为：

| 资源类型 | 安装位置 |
| --- | --- |
| `skill` | `<target>/skills/<resource-id>/` |
| `agent` | `<target>/agents/` |
| `command` | `<target>/commands/` |
| `hook` | `<target>/hooks/` |
| `role` | `<target>/roles/` |

---

## 十一、日常工作流推荐

### 工作流 1：发现一个好用 skill 后收集

1. 把 skill 文件保存到某个临时位置。
2. 运行：

```powershell
agentkit add `
  --id my-new-skill `
  --name "My New Skill" `
  --type skill `
  --description "Describe what this skill does" `
  --supports codex,claude `
  --file C:\path\to\SKILL.md
```

3. 校验：

```powershell
agentkit validate
```

4. 查看：

```powershell
agentkit list
```

5. 提交到 Git：

```powershell
git add .
git commit -m "add my new skill"
git push
```

### 工作流 2：新项目快速配置 Codex

```powershell
cd C:\Users\Administrator\Desktop\agent-repo

agentkit install `
  --agent codex `
  --target "$env:USERPROFILE\.codex" `
  --profile bootstrap `
  --yes
```

### 工作流 3：只安装某个 MCP

```powershell
$env:DATABASE_URI="postgresql://user:password@localhost:5432/database"

agentkit install `
  --agent codex `
  --target "$env:USERPROFILE\.codex" `
  --resource sample-postgres-mcp `
  --yes
```

### 工作流 4：换电脑后恢复配置

1. 克隆私有仓库：

```powershell
git clone git@github.com:<your-name>/<your-private-repo>.git
cd <your-private-repo>
```

2. 检查仓库：

```powershell
agentkit doctor
```

3. 设置必要环境变量。

4. 安装 profile：

```powershell
agentkit install `
  --agent codex `
  --target "$env:USERPROFILE\.codex" `
  --profile bootstrap `
  --yes
```

---

## 十二、同步到 GitHub 私有仓库

当前目录已经可以作为 Git 仓库使用。

如果还没有远程仓库，可以在 GitHub 创建一个私有仓库，然后执行：

```powershell
git remote add origin git@github.com:<your-name>/<repo-name>.git
git branch -M main
git add .
git commit -m "initial agent resource repository"
git push -u origin main
```

以后日常同步：

```powershell
agentkit validate
git status --short
git add .
git commit -m "update agent resources"
git push
```

也可以先运行：

```powershell
agentkit validate
git status --short
```

它会帮你做校验并显示 Git 状态。

---

## 十三、测试

运行全部测试：

```powershell
python -m unittest discover -s tests -v
```

当前测试覆盖：

- manifest 加载
- manifest 校验
- 重复资源 ID 检测
- profile 展开
- Codex MCP 模板变量检查
- Claude 文件安装
- CLI `list`
- CLI `add`
- CLI `doctor`

---

## 十四、常见问题

### 1. 为什么不直接同步整个 `.codex` 目录？

因为 `.codex` 目录里通常包含：

- 登录态
- 本机缓存
- SQLite 数据库
- 项目信任列表
- 绝对路径
- MCP 密钥或数据库连接串

这些内容不适合直接提交到 GitHub。

本仓库只收集可复用资源和模板，安装时再生成目标 Agent 需要的文件。

### 2. 安装 MCP 时提示缺少变量怎么办？

先设置环境变量。

例如：

```powershell
$env:DATABASE_URI="postgresql://user:password@localhost:5432/database"
```

再重新执行安装命令。

### 3. 支持自动写入 Codex 的 `config.toml` 吗？

当前版本不会直接修改主配置文件，只生成：

```text
<target>/config.d/<resource-id>.toml
```

这样更安全，方便你检查后手动合并。

后续可以增加自动合并功能，但需要更严格的备份、diff 和回滚机制。

### 4. 可以只安装一个 skill 吗？

可以。

```powershell
agentkit install `
  --agent codex `
  --target "$env:USERPROFILE\.codex" `
  --resource sample-skill `
  --yes
```

### 5. 可以一次安装多个资源吗？

可以，多次传入 `--resource`：

```powershell
agentkit install `
  --agent codex `
  --target "$env:USERPROFILE\.codex" `
  --resource sample-skill `
  --resource sample-reviewer `
  --yes
```

也可以使用 profile。

### 6. 如何删除已经安装的资源？

当前版本还没有 `uninstall` 命令。

可以手动删除目标目录里的对应文件。后续建议增加：

```powershell
agentkit uninstall --agent codex --resource sample-skill
```

### 7. 如何支持新的 Agent？

新增一个 adapter 即可。

建议结构：

```text
agentkit/adapters/new_agent.py
```

然后在：

```text
agentkit/adapters/__init__.py
```

注册新 adapter。

每个 adapter 至少需要实现：

- 判断资源是否支持该 Agent。
- 生成安装计划。
- 把资源复制或渲染到目标目录。

---

## 十五、后续建议

建议下一步增强：

- 增加 `uninstall` 命令。
- 增加安装前备份目录。
- 增加安装计划 diff。
- 增加真正的交互式多选菜单。
- 增加 URL 导入 GitHub 资源。
- 增加扫描本机 `.codex` / `.claude` 配置并导入的能力。
- 增加自动合并 Codex `config.toml` 的安全模式。
- 增加 secret scan，防止误提交密钥。

---

## 十六、最短使用路径

如果你只想快速开始，按下面几步走：

```powershell
agentkit doctor
agentkit list
agentkit install skill
```

如果要安装包含 MCP 的 `bootstrap` profile：

```powershell
$env:DATABASE_URI="postgresql://user:password@localhost:5432/database"
agentkit install --agent codex --target "$env:USERPROFILE\.codex" --profile bootstrap --yes
```
