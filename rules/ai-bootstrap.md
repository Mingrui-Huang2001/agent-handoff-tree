# AI Bootstrap Guide（跨 AI 通用规则与技能接入指南）

> **Single Source of Truth**: This repository is the canonical source for global rules and reusable skills (currently authored and maintained with **Antigravity** as the primary client). Any new AI coding agent (Claude Code, Cursor, Codex, Windsurf, Gemini CLI, etc.) can read this file to self-configure and stay in sync.

## 1. 仓库资产地图（Source Map）

| 路径 | 职责 | 说明 |
|---|---|---|
| `rules/global-rule.md` / `global-rule.zh-CN.md` | 跨项目通用全局规则（公开） | 包含 Handoff Tree 接力协议、全平台 MP4 编码规范、浏览器主动代操作与收藏夹沉淀 |
| `local-only/personal-general.md`（若存在） | 本机个人通用规则（私有，不上传公开仓） | 个人语言偏好、敏感信息红线、本机仓库联动闭环 |
| `skills/<skill-name>/SKILL.md` | 按需加载的技能包 | 如 `handoff-tree`、`skill-trim`、`ghost-win`、`syl-snap` |
| `scripts/sync-local.ps1` | 本机脱敏校验与自动分发脚本 | 扫描公开区敏感词并同步规则与技能到本机已启用的 AI 客户端 |

## 2. 新 AI 首次接入步骤（Self-Setup Checklist）

当用户让你读取本文件以接入这套配置时，按以下 4 步执行：

1. **导入全局规则**：将 `rules/global-rule.md`（或中文版）与本地 `local-only/personal-general.md`（若存在）安装/映射到你自身的全局规则入口（例如 Antigravity `~/.gemini/config/plugins/*/rules/`、Claude Code `~/.claude/CLAUDE.md`、Cursor User Rules、Codex `~/.codex/AGENTS.md`）。
2. **接入技能目录**：将 `skills/` 下的技能软链或复制到你自身的 skills 目录（如需要额外 frontmatter 字段，仅在目标副本中补齐，不破坏源仓库格式）。
3. **注册本机同步（可选）**：若用户希望后续改动自动同步给你，在 `scripts/sync-local.ps1` 中追加你的目标目录，保持**单向由本仓库分发到各客户端**。
4. **验证红线**：确认遵守以下不可妥协的红线，并向用户汇报已完成映射的路径清单：
   - **隐私红线**：绝不读取 `PrivateVault/`、`.env`、密码本或明文证件/密钥；公开区敏感词扫描必须 0 命中。
   - **安全闸门**：涉及账号登录/2FA、人机校验（CAPTCHA）、付款/销毁资源、`git push` 到公开仓前，必须暂停交由用户确认。
   - **精简原则**：新增或修改规则/技能遵循 `skills/skill-trim/SKILL.md`，避免过度设计。
