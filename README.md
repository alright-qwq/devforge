# DevForge

> 面向个人开发者的 AI 智能开发伙伴。
> 你的第二双眼睛、你的规划参谋、你的随叫随到调试助手 —— 一切都在终端里。

## 解决了什么问题

独立开发者面临的困境，团队开发者很难体会：

- **没有代码审查** -- bug 和设计缺陷悄悄溜进生产环境才被发现
- **没有技术讨论对象** -- 功能范围不断膨胀，缺少清晰边界
- **文档永远滞后** -- 反正只有自己看，写文档永远是"以后再说"
- **孤立调试** -- 凌晨两点对着报错发呆，没有一个可以"小黄鸭调试法"的对象
- **上下文碎片化** -- 在多个项目间切换，每次都要重新加载大脑

DevForge 给你一支住在项目目录里的 AI Agent 团队，它们深入理解你的代码库，跨会话记住上下文。

## 设计哲学

- **Agent，不是补全。** DevForge 的 Agent 会主动探索代码库 —— 读文件、搜代码、跑 git 命令 —— 然后才给出答案。这比静态 RAG 靠谱得多。
- **本地优先。** 所有数据都在 `.devforge/` 目录里。没有云同步，没有账号，没有厂商锁定。
- **自带 Key。** 直接使用你的 Anthropic API Key。成本可控，模型可选。
- **结构化输出。** Agent 产出的是结构化、可执行的报告，不是一堵文字墙。

## 安装

```bash
pip install -e .
# 或者进入项目目录:
cd devforge && pip install .
```

**依赖：** Python 3.10+，一个 Anthropic API Key。

## 快速上手

```bash
# 1. 设置 API Key（一次性）
export ANTHROPIC_API_KEY=sk-ant-...
# 或者: devforge config --set-api-key YOUR_KEY

# 2. 在项目中初始化
cd my-project
devforge init

# 3. 开始使用
devforge review                    # 审查未提交的改动
devforge plan "添加接口限流功能"    # 为功能制定实现计划
devforge docs src/                 # 生成文档
```

## 命令详解

### `devforge init`

在项目目录中初始化 DevForge。自动扫描项目，识别技术栈、配置文件和测试目录。

```bash
devforge init
devforge init --api-key sk-ant-... --model claude-opus-4-6
```

### `devforge review`

**代码审查 Agent** 检查你的代码中的 bug、安全漏洞、性能问题和可维护性问题。

```bash
devforge review                           # 审查所有未提交改动
devforge review --focus security          # 聚焦安全检查
devforge review --file src/auth.py        # 审查特定文件
```

**输出：** 按严重程度分级的结构化报告：Critical（严重）/ Warning（警告）/ Suggestion（建议）。

### `devforge plan`

**项目规划 Agent** 将功能或任务分解为有序的、可执行的实现计划。

```bash
devforge plan "添加 JWT 鉴权与 refresh token 机制"
devforge plan "重构数据库访问层" --detail deep
devforge plan "搭建 CI 流水线" --detail brief
```

**输出：** 架构概览、带文件路径的编号任务列表、复杂度估算、依赖关系图、风险点和测试策略。

### `devforge docs`

**文档生成 Agent** 读取源码，生成文档。

```bash
devforge docs src/api/                    # 模块级 API 文档
devforge docs src/routes/ --format api    # REST 接口文档
devforge docs . --format readme          # 项目 README
```

### `devforge debug`

**调试诊断 Agent** 分析错误并给出具体修复方案。

```bash
devforge debug "TypeError: Cannot read properties of undefined at UserService.ts:42"
devforge debug "数据库迁移后出现连接超时"
```

**输出：** 根因分析、分步骤修复方案（含文件路径和行号）、预防措施。

### `devforge status`

项目仪表盘 —— 技术栈、git 状态、任务看板一览。

```bash
devforge status
```

### `devforge chat`

与任意 Agent 进行交互式对话。历史记录跨会话持久化。

```bash
devforge chat --agent reviewer
devforge chat --agent troubleshooter --message "为什么我的 API 一直返回 500？"
```

对话中可用指令：`/clear` 重置历史，`/exit` 退出。

### `devforge config`

管理 API Key 和模型设置。

```bash
devforge config --show
devforge config --set-api-key sk-ant-...
devforge config --model claude-opus-4-6
```

## Agent 介绍

| Agent | 角色定位 | 适用场景 |
|---|---|---|
| `reviewer` | 高级代码审查员 | 提交前审查、上线前检查 |
| `planner` | 技术项目经理 | 启动新功能前 |
| `docwriter` | 技术文档写手 | 写完一个模块后、开源前 |
| `troubleshooter` | 调试搭档 | 遇到报错、异常行为、测试失败 |

### Agent 如何工作

每个 Agent 遵循 **思考 -> 行动 -> 观察 -> 回答** 的循环：

1. 你给它一个任务
2. 它决定需要调用哪些工具（`read_file`、`search_code`、`get_git_diff` 等）
3. 它调用这些工具主动探索代码库
4. 它观察工具返回的结果，判断是否需要进一步探索
5. 它给出结构化的最终回答

Agent 可以调用 8 种工具：读取文件、搜索代码、探索项目结构、git 操作、安全的 shell 命令 —— 全部限制在项目目录内。

### 多 Agent 并行

你可以在自己的脚本中调用编排器，实现多 Agent 并行工作：

```python
from devforge.orchestrator import Orchestrator
from devforge.config import Config

orch = Orchestrator(Config.load())
results = orch.run_parallel([
    ("reviewer", "审查 src/auth.py"),
    ("planner", "规划 auth 模块的重构方案"),
])
```

## 项目结构

```
your-project/
├── .devforge/              # DevForge 数据目录（建议加入 .gitignore）
│   ├── config.json         # 项目级配置
│   ├── devforge.db         # SQLite 数据库（消息、任务、决策记录）
│   └── ...
├── src/
└── ...
```

全局配置位于 `~/.devforge/config.json`（API Key、默认模型）。

## 支持的项目类型

DevForge 自动识别：**Python**、**Node.js / TypeScript**、**Rust**、**Go**、**Ruby**、**PHP**、**Java / Kotlin**、**Elixir**、**C/C++**、**Docker**。

实际上任何项目类型都能用 —— 自动识别只是让 Agent 在初始阶段有更好的上下文。Agent 会动态探索代码库，不依赖预置的项目类型配置。

## 配置参考

| 配置项 | 环境变量 | 配置文件 | 默认值 |
|---|---|---|---|
| API Key | `ANTHROPIC_API_KEY` | `~/.devforge/config.json` | -- |
| 模型 | `DEWFORGE_MODEL` | `.devforge/config.json` | `claude-sonnet-4-6` |

优先级：环境变量 > 项目级配置 > 全局配置。

## 常见问题

**Q: 这和 Claude Code / Cursor / Copilot 有什么区别？**

A: 那些是交互式编码助手。DevForge 是一支专业 Agent 团队，产出结构化交付物（代码审查报告、实现计划、文档）。它们会在回答前自主探索你的代码库。两者配合使用效果最佳 —— DevForge 做规划和审查，IDE 助手写代码。

**Q: 费用如何？**

A: 你直接向 Anthropic 支付 API 调用费用。一次典型的代码审查使用 Claude Sonnet 约 $0.05-0.15。规划一个功能约 $0.10-0.30。你可以为每个项目选择不同的模型来控制成本。

**Q: 我的代码会被发送到哪里？**

A: 代码通过 Anthropic API 进行处理。DevForge 没有服务器（也没有），不会额外存储你的代码。API 调用受 Anthropic 数据使用政策约束。

**Q: 能在 CI/CD 中使用吗？**

A: 可以。`devforge review` 可以直接跑在流水线里 —— 把 `ANTHROPIC_API_KEY` 设为 CI secret 即可。

## 许可证

MIT
