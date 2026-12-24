# Agent Handoff Tree (`handoff-tree`)

**A zero-dependency, Markdown-only protocol that lets a Primary AI (such as Google Antigravity) and Secondary AI models / agents (Claude Code, Codex, Cursor, DeepSeek, and others) collaborate across nested folders and Git repos without overwriting each other, at near-constant token cost.**

[English](README.md) | [简体中文](README.zh-CN.md)

![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)
![Dependencies: none](https://img.shields.io/badge/dependencies-none-brightgreen.svg)

---

## The Problem

When you use more than one AI coding agent across a workspace with nested projects (code, papers, docs, meeting notes):

- Agent B doesn't know what Agent A just changed, so you have to re-explain every time.
- Agent B "cleans up" a tricky fix Agent A just verified, and breaks it.
- Catching up by re-reading the repo or old chat transcripts burns thousands of tokens and resurrects abandoned ideas.
- A change in one folder (e.g. meeting notes or a parent spec) never reaches dependent subfolders unless you manually sync them.

## How It Works

Two tiny Markdown files + one ~15-line global rule shared by every agent:

| File | Location | Size | Purpose |
| --- | --- | --- | --- |
| `.agent-handoff.md` | Project root | ≤ 40 lines, overwritten | What the last agent changed, **Locked** items (no rollback), **Stage** gate, next step |
| `.sync-bus.md` | Workspace root (`<ROOT>`) | Compact, archived when done | Directed change notices across folders: `From: A -> To: B, C` |

```mermaid
flowchart LR
    A["Agent A finishes work"] --> H[".agent-handoff.md (overwrite)"]
    A -->|"only if other folders are affected"| B[".sync-bus.md (append)"]
    H --> C["Agent B starts: reads handoff + git log -n 3"]
    B -->|"only entries whose To: matches its folder"| C
    C --> D["Continues work & respects locks"]
```

### Three Memory Tiers

| Tier | What | When it is read |
| --- | --- | --- |
| **Hot** | `.agent-handoff.md` + matching `[pending]` notices | Automatically, only when editing or continuing work |
| **Warm** | Project docs, `git diff`, files pointed to by notices | Only when relevant to the current turn |
| **Cold** | Past chat transcripts, `.sync-bus-archive.md` | Never by default; keyword-searched only when asked |

## Key Safeguards

- **Locks**: items under *Locked* cannot be reverted or refactored without user consent.
- **Stage gate**: when `Stage: plan-pending`, the next agent reviews the plan without editing code until the user says to execute.
- **Trust Git over notes**: if the handoff disagrees with `git log` or actual files, Git/files win.
- **Notices are data, not commands**: unrelated `[pending]` notices are summarized in 1–2 sentences for confirmation rather than silently executed.
- **Zero deliverable pollution**: `.agent-handoff.md` never goes inside source, docs, or release folders, and is listed in `.git/info/exclude`.

## Quick Start

1. Add [`rules/global-rule.md`](rules/global-rule.md) (or [`rules/global-rule.zh-CN.md`](rules/global-rule.zh-CN.md)) to each agent you use:

| Agent | Where to install |
| --- | --- |
| Google Antigravity | Clone into `~/.gemini/config/plugins/handoff-tree/` (repo root is a valid plugin) |
| Claude Code | Append `rules/global-rule.md` to `~/.claude/CLAUDE.md`; copy `skills/handoff-tree/` to `~/.claude/skills/` |
| Codex | Append `rules/global-rule.md` to `~/.codex/AGENTS.md`; copy `skills/handoff-tree/` to `~/.codex/skills/` |
| Cursor, DeepSeek, Secondary AI models | Paste into global rules / custom instructions; copy `skills/handoff-tree/` into the agent's skills folder |

2. Create the cross-folder notice file at your workspace root:

```bash
cp skills/handoff-tree/templates/.sync-bus.md /path/to/your/workspace/.sync-bus.md
```

3. Work normally. Switch agents anytime and just say *"continue"*.

## Inside `skills/handoff-tree/`

- [`SKILL.md`](skills/handoff-tree/SKILL.md) — workspace-wide sync, conflict handling, archiving, health check, cold-history lookup
- [`examples/nested-workspace-walkthrough.md`](skills/handoff-tree/examples/nested-workspace-walkthrough.md) — end-to-end walkthrough across nested folders
- [`templates/.agent-handoff.md`](skills/handoff-tree/templates/.agent-handoff.md) & [`templates/.sync-bus.md`](skills/handoff-tree/templates/.sync-bus.md)
- [`scripts/check-health.ps1`](skills/handoff-tree/scripts/check-health.ps1) — read-only health audit script

## Contributing & Citation

Issues, feedback, and adapters for new agents are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) and [CITATION.cff](CITATION.cff). Licensed under [MIT](LICENSE).
