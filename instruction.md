# AgentKit 超详细使用手册（当前代码版本）

下面这份是按你这个仓库当前实现写的实操手册，覆盖：

1. 从安装到日常使用
2. 每个命令的参数、交互、执行过程
3. Claude/Codex 双支持下的推荐流程
4. 常见报错与排查

---

## 1. 工具定位与能力边界

`agentkit` 现在是一个“资源仓库管理 + 安装器”CLI，核心能力：

1. 收集资源：`agentkit add`
2. 列表/校验：`agentkit list`、`agentkit validate`、`agentkit doctor`
3. 安装到目标 Agent 目录：`agentkit install ...`
4. Git 同步资源仓库：`agentkit sync status|pull|push`

支持 Agent：

1. `codex`
2. `claude`

支持资源类型：

1. `skill`
2. `agent`
3. `mcp`
4. `command`
5. `hook`
6. `role`

---

## 2. 安装与运行前准备

### 2.1 环境要求

1. Node.js `>=18`
2. Python 3（建议 3.10+）
3. Git（若使用 `sync`）

### 2.2 本地开发模式安装（你现在最需要）

在仓库根目录执行：

```powershell
npm install -g .
```

验证：

```powershell
agentkit doctor
agentkit list
```

### 2.3 发布包安装模式

```powershell
npm install -g @lucashu/agentkit
```

---

## 3. 仓库结构约定（必须理解）

资源都放在：

1. `resources/skills/<id>/manifest.yaml`
2. `resources/agents/<id>/manifest.yaml`
3. `resources/mcp/<id>/manifest.yaml`
4. `resources/commands/<id>/manifest.yaml`
5. `resources/hooks/<id>/manifest.yaml`
6. `resources/roles/<id>/manifest.yaml`

Profile 放在：

1. `profiles/*.yaml`

每个资源的 `manifest.yaml` 最少包含：

```yaml
id: my-resource
name: My Resource
type: skill
description: what it does
supports:
  - codex
  - claude
```

---

## 4. 命令总览

```powershell
agentkit list
agentkit validate
agentkit doctor
agentkit add [--id ... --name ... --type ... --description ... --supports ... --file ... --source ...]
agentkit install [kind] [--agent ... --target ... --level ... --resource ... --profile ... --yes]
agentkit sync [status|pull|push] [--remote ... --branch ... --set-remote ... --message ... --yes]
```

---

## 5. 每个命令的“运行过程说明书”

### 5.1 `agentkit list`

用途：列出所有资源（按 manifest 读取）。

命令：

```powershell
agentkit list
```

执行过程：

1. 定位仓库根目录（优先当前目录，或由 npm 启动器回落到打包内置仓库）
2. 扫描 `resources/*/*/manifest.yaml`
3. 解析资源对象（id/type/supports/description）
4. 按列宽格式化输出

输出示例（格式大致）：

```text
python-reviewer  skill  codex,claude  Reviews Python code
```

### 5.2 `agentkit validate`

用途：校验仓库一致性。

命令：

```powershell
agentkit validate
```

执行过程：

1. 加载全部资源
2. 检查重复 `id`
3. 检查 `manifest.files` 声明文件是否存在
4. 检查 `manifest.templates` 声明模板是否存在
5. 无错误输出 `OK`；有错误逐条输出 `ERROR: ...` 并返回非零

典型错误：

1. `duplicate resource id: ...`
2. `<resource-id>: missing file ...`
3. `<resource-id>: missing template ...`

### 5.3 `agentkit doctor`

用途：健康检查（比 `validate` 更全一些信息展示）。

命令：

```powershell
agentkit doctor
```

执行过程：

1. 打印仓库路径
2. 打印资源数
3. 打印 profile 数
4. 打印可用 adapter（claude/codex）
5. 检查系统是否有 git
6. 执行 validate
7. 输出 `Validation: OK` 或错误列表

### 5.4 `agentkit add`（最核心之一）

用途：交互式或参数式新增资源。

#### 5.4.1 完全交互模式

```powershell
agentkit add
```

交互顺序：

1. 选择 `type`（skill/agent/mcp/command/hook/role）
2. 输入 `name`
3. 输入 `description`
4. 选择/输入 `supports`（一般选 `codex,claude`）

然后按类型分支：

1. `skill`
- 若未传 `--file` 且是交互，会继续让你选 `--source`（文件或目录）
- 可导入单文件 `SKILL.md`
- 可导入一个 skill 目录（包含 `SKILL.md`）
- 可导入 skill 系列目录（子目录各有 `SKILL.md`）
2. `mcp`
- 进入专用流程，询问：
  - MCP server name
  - command
  - args（逗号分隔）
  - required env vars（逗号分隔）
- 自动生成 `codex.toml.tpl`
- 自动写入 manifest 的 `templates` 与 `variables`
3. `hook`
- 进入专用流程，要求至少一个 hook 脚本文件路径
- 复制脚本并写 manifest
4. 其他类型（agent/command/role）
- 创建资源目录
- 复制 `--file` 指定文件（如果有）
- 写 `manifest.yaml`

#### 5.4.2 参数模式（推荐批量使用）

```powershell
agentkit add `
  --id my-skill `
  --name "My Skill" `
  --type skill `
  --description "desc" `
  --supports codex,claude `
  --file C:\path\to\SKILL.md
```

执行过程：

1. 参数齐全时跳过交互
2. 根据 `type` 定位资源目录
3. 若目录已存在，报错退出
4. 复制文件
5. 生成 manifest

#### 5.4.3 `--source` 导入机制（skill 专用）

```powershell
agentkit add --type skill --name "X" --description "Y" --supports codex --source C:\skills\firecrawl
```

规则：

1. `--source` 仅 skill 有效
2. source 是文件：导入单 skill 文件
3. source 是目录且含 `SKILL.md`：导入单个 skill 目录
4. source 是目录且子目录含多个 `SKILL.md`：批量导入 skill 系列

### 5.5 `agentkit install`（最核心之一）

用途：把资源安装到 Codex/Claude 的全局或项目目录。

命令形态：

```powershell
agentkit install [skill|agent|mcp|command|hook|role] ...
```

#### 5.5.1 纯交互安装（推荐日常）

```powershell
agentkit install skill
```

执行过程：

1. 读取资源列表；若传了 `kind` 则先按类型过滤
2. 交互选择资源（支持多选）
3. 选择 Agent：`codex` 或 `claude`
4. 选择 level：`global` 或 `project`
5. 计算 target 目录：
- codex + global -> `%USERPROFILE%\.codex`
- claude + global -> `%USERPROFILE%\.claude`
- codex + project -> `<当前项目>/.codex`
- claude + project -> `<当前项目>/.claude`
6. 构建 install plan
7. 检查模板变量缺失（如 MCP 的 `DATABASE_URI`）
8. 打印将写入的文件路径（`WRITE ...`）
9. 确认是否应用
10. 执行复制/渲染写入
11. 输出安装文件数

#### 5.5.2 非交互安装（CI/脚本）

```powershell
agentkit install `
  --agent codex `
  --level global `
  --resource my-skill `
  --yes
```

可重复 `--resource`、`--profile`：

```powershell
agentkit install --agent claude --level project --resource a --resource b --profile bootstrap --yes
```

#### 5.5.3 安装内部映射规则（Codex/Claude）

当前两者映射一致：

1. `skill` -> `<target>/skills/<resource-id>/...`
2. `agent` -> `<target>/agents/<resource-id>/...`
3. `command` -> `<target>/commands/<resource-id>/...`
4. `hook` -> `<target>/hooks/<resource-id>/...`
5. `role` -> `<target>/roles/<resource-id>/...`
6. `mcp`（如果 manifest 有模板项）-> `<target>/config.d/<resource-id>.toml`

Hook 还会额外生成：

1. `<target>/hooks/agentkit-hooks.json`

#### 5.5.4 MCP 变量检查机制

若 `manifest.variables` 声明变量，安装时从系统环境变量读取。

缺失时：

1. 输出 `Missing variables: ...`
2. 返回错误码并停止安装

### 5.6 `agentkit sync`（新补齐的远程同步能力）

用途：管理资源仓库与 git remote 的同步。

子命令：

1. `status`
2. `pull`
3. `push`

通用参数：

1. `--remote`（默认 `origin`）
2. `--branch`（默认当前分支）
3. `--set-remote <url>`（设置或更新 remote URL）
4. `--yes`（跳过确认）
5. `--message`（push 时 commit message）

#### 5.6.1 `sync status`

```powershell
agentkit sync status
```

执行过程：

1. 检查 git 是否存在
2. 检查当前目录是否 git 仓库
3. 如传 `--set-remote`，先 add/set remote URL
4. 先运行 `agentkit validate` 逻辑
5. 执行 `git status --short`

#### 5.6.2 `sync pull`

```powershell
agentkit sync pull
```

执行过程：

1. 前置检查同上
2. 检查 remote 是否存在
3. 确定 branch（当前分支或 `--branch`）
4. 执行：
- `git fetch <remote>`
- `git pull --rebase <remote> <branch>`

#### 5.6.3 `sync push`

```powershell
agentkit sync push
```

执行过程：

1. 前置检查同上
2. 检查 remote 是否存在
3. 打印 `git status --short`
4. 若无 `--yes`，询问确认
5. 执行 `git add .`
6. 检查是否有 staged changes
7. 有变更则 `git commit -m <message>`，默认 message 为：
- `chore(agentkit): update resources`
8. 无变更则打印 `No changes to commit`
9. 执行 `git push <remote> <branch>`

---

## 6. 典型日常工作流（你的目标场景）

### 6.1 新增资源并同步远程

```powershell
agentkit add
agentkit validate
agentkit sync push --set-remote git@github.com:you/agent-repo.git --yes
```

说明：

1. 第一次 `push` 可用 `--set-remote` 一次性配置 origin URL
2. 后续只需 `agentkit sync push --yes`

### 6.2 在另一台机器拉取并安装

```powershell
agentkit sync pull
agentkit install skill
```

说明：

1. 先拉最新资源
2. 再交互式选择安装到 codex/claude 的 global/project

### 6.3 项目级快速配置（Claude）

```powershell
cd C:\path\to\your-project
agentkit install skill --agent claude --level project --resource my-skill --yes
```

效果：

1. 写入到 `C:\path\to\your-project\.claude\...`

---

## 7. 返回码参考（实用）

常见返回状态：

1. `0`：成功
2. `1`：一般失败（校验失败、用户取消、git/remote 问题、资源已存在等）
3. `2`：install 时缺失环境变量

---

## 8. 常见问题与排查

1. `git is required for sync`
- 安装 Git 并保证 `git` 在 PATH
2. `Not a git repository`
- 在仓库根目录执行，或先 `git init`
3. `Remote not found: origin`
- 先：
  
  ```powershell
  agentkit sync --set-remote <your-remote-url>
  ```
4. `Missing variables: XXX`
- 先设置环境变量再 install
5. 资源重复 `id`
- 改 `manifest.yaml` 的 `id` 保证全局唯一
6. `Resource already exists`
- 目标资源目录已存在；换 id 或手动整理目录

---

## 9. 当前版本限制（你后续可继续做）

1. 还没有 `agentkit uninstall`
2. 还没有 `agentkit sync clone`
3. 还没有自动合并到某些主配置文件（目前走 `config.d` 分片）
4. README 当前文件编码显示异常，建议后续修复为 UTF-8 正常中文

---

## 10. 最短上手命令清单

```powershell
npm install -g .
agentkit doctor
agentkit add
agentkit sync --set-remote git@github.com:you/agent-repo.git
agentkit sync push --yes
agentkit sync pull
agentkit install skill
```
