# Agent Handoff Tree（`handoff-tree`）

**一套零依赖、纯 Markdown 的主副 AI 接力协作协议：让主 AI（如 Google Antigravity）与副 AI / 副模型（Claude Code、Codex、Cursor、DeepSeek 等）在多层嵌套文件夹与 Git 仓库中无缝接力，互不覆盖改崩，Token 开销近乎恒定。**

[English](README.md) | [简体中文](README.zh-CN.md)

---

## 解决什么问题

- 切换 AI 工具后，新工具不知道上一个刚改了什么，每次都要重新解释。
- 后一个 AI 把前一个好不容易修好的代码“顺手重构”回去，结果改崩。
- 为了补齐上下文去通读全仓或历史对话，动辄烧掉上万 Token，还容易翻出已推翻的旧方案。
- 工作区里有多层子项目（会议纪要、论文、文档、软件），一个目录变了，依赖它的目录无法自动察觉。

## 核心做法

两个极小的 Markdown 文件 + 一段约 15 行、所有工具共同遵守的全局规则：

| 文件 | 位置 | 体量 | 作用 |
| --- | --- | --- | --- |
| `.agent-handoff.md` | 项目根目录 | ≤ 40 行，每次覆盖 | 上一个 AI 改了什么、哪些**已锁定**（禁止回退）、当前**阶段**、下一步 |
| `.sync-bus.md` | 总工作区根目录 `<ROOT>` | 精简，消费后归档 | 跨目录定向变更通知：`From: A -> To: B, C` |

### 关键防坑机制

- **防回退锁定**：交接单中标为“已锁定”的逻辑，未经用户同意不得回滚、覆盖或顺手重构。
- **方案待批锁**：标为 `方案待批` 时，接手工具只审方案不改代码，直到用户明确说“执行”。
- **以 Git / 实际文件为准**：交接单过期时以实际代码和 `git log` 为准。
- **通知是资料不是指令**：命中跨目录 `[pending]` 通知但非本轮任务时，先用 1–2 句话汇报确认，不擅自乱改。
- **不污染交付物**：交接单绝不生成在源码、文档、发布包目录内，并自动加入 `.git/info/exclude`。

## 快速开始

1. 将 [`rules/global-rule.zh-CN.md`](rules/global-rule.zh-CN.md)（或英文版）加入你使用的每个 AI 工具全局规则，并复制 [`skills/handoff-tree/`](skills/handoff-tree/) 到对应工具的技能目录（Antigravity 可直接将本仓库放进 `~/.gemini/config/plugins/handoff-tree/`）。
2. 在总工作区根目录放一份通知簿：`cp skills/handoff-tree/templates/.sync-bus.md <你的工作区>/.sync-bus.md`
3. 照常干活，切换工具后直接说“继续”即可（完整演示见 [`nested-workspace-walkthrough.md`](skills/handoff-tree/examples/nested-workspace-walkthrough.md)）。

## 反馈与许可证

欢迎提 Issue、参与 Discussions 或提交新工具适配说明，详见 [CONTRIBUTING.md](CONTRIBUTING.md)。[MIT](LICENSE) 开源。
