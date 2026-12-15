---
name: handoff-tree
description: Coordinate multiple AI coding agents across nested folders and Git repos without overwriting each other. Reconcile cross-folder change notices (.sync-bus.md), bundle cross-folder deliverables and workspace checkpoints, refactor folder structures with legacy skill/runtime pruning, purge orphaned conversations and dead IDE caches, and search cold chat history on demand.
---

# Handoff Tree (Multi-Agent & Nested-Folder Relay)

Load this skill when:
1. Running a workspace-wide sync, checkpoint, deliverable rollup, or post-meeting staging reconcile across nested folders (e.g., *"sync all projects"*, *"bundle weekly deliverables"*, *"reconcile desktop"*, *"同步全盘"*, *"打包本周汇报"*, *"整理桌面"*);
2. A folder has multiple `[pending]` notices in `.sync-bus.md` or a notice conflicts with current docs/code;
3. Cleaning/archiving `.sync-bus.md` or running a sync health check (*"检查协作运行情况"*);
4. Refactoring/renaming folder hierarchies (e.g., normalizing localized folders to concise English layouts) or purging orphaned AI conversations & dead IDE workspace caches (*"清理幽灵对话"*, *"清理死缓存"*, *"clean orphan chats"*);
5. Searching past agent chat transcripts by explicit user request.

Companion files inside this skill folder:
- Templates: [`templates/.agent-handoff.md`](templates/.agent-handoff.md), [`templates/.sync-bus.md`](templates/.sync-bus.md)
- Always-on global rules: [`references/global-rule.md`](references/global-rule.md), [`references/global-rule.zh-CN.md`](references/global-rule.zh-CN.md)
- Walkthrough example: [`examples/nested-workspace-walkthrough.md`](examples/nested-workspace-walkthrough.md)
- Health-check, orphan-GC & mirror-backup helpers: [`scripts/check-health.ps1`](scripts/check-health.ps1), [`scripts/clean_orphans.py`](scripts/clean_orphans.py), [`scripts/mirror_backup.py`](scripts/mirror_backup.py)

---

## 1. Workspace-Wide Sync (Low Token, High Signal)

1. **Read `.sync-bus.md`, never blind-scan folders.** Read `[pending]` entries in `<ROOT>/.sync-bus.md`.
2. **Group & verify authority.** Group by `To:` target and check each tag:
   - `[directive]` / `[导师要求]`: authoritative requirement;
   - `[verified]` / `[已核变更]`: confirmed fact or interface change;
   - `[proposal]` / `[待定建议]`: unapproved idea—never propagate as a settled decision.
3. **Read deeper only on conflicts.**
   - Routine notices: read only the target folder's summary entry file and update the root dashboard / target inbox note.
   - Conflicts: follow `Ref:` / `指针:` to read the exact source section and propose concrete trade-offs to the user.
4. **Consume & archive.** Append handled targets to `Done:`. Once all `To:` targets appear in `Done:`, move the entry to `<ROOT>/.sync-bus-archive.md` so active `.sync-bus.md` stays ≤ 30 lines.

## 2. Checkpoint & Deliverable Rollup (Copy-Only Hub)

1. **Subfolder capture**: Whenever work in a subfolder produces external deliverables (including interim/milestone files) or polished outbound descriptions/messages, record the exact relative file paths and accompanying 1-line note (or draft path) under `Deliverables / Outbound` in local `.agent-handoff.md`.
2. **Root bundle & checkpoint**: When triggered at `<ROOT>` (e.g., end-of-sprint or weekly hand-in), create a dated rollup folder at the workspace's designated reporting hub:
   - **Copy** finalized deliverables from active subfolders into the bundle (skip temporary preview artifacts; never move or alter subfolder originals so each subfolder remains the single source of truth).
   - **Assemble outbound summary/messages** by stitching each subfolder's recorded outbound notes and verifying that every referenced filename matches the copied files.
   - **Write a workspace checkpoint** recording current stage, formal/interim outputs, and deferred tasks across folders, while reconciling `.sync-bus.md` and the root dashboard in the same pass.
3. **Staging / desktop reconcile (post-meeting return loop)**: When triggered to clean up a temporary presentation or staging folder (e.g., Desktop), skip shortcuts, system files, and unrelated personal items; compare workspace-related files by SHA-256 hash and content diff, and **present a confirmation table before taking any destructive or move action**:
   - **Exact copies (identical SHA-256)**: move to Recycle Bin / Trash upon approval.
   - **Modified / annotated files or meeting notes**: archive into the target subfolder without overwriting locked originals, and distill feedback into next-sprint tasks / starter prompts logged in the root backlog and `.sync-bus.md`.
   - **New files**: move to the matching subfolder (or propose creating an appropriate subfolder) upon approval.

## 3. Cross-Folder Notice Format & Targeted Action Pull

Write to `.sync-bus.md` **only** when a **confirmed, settled** change materially affects other folders (never for local bug/typo fixes, and never for unconfirmed drafts—keep pending-confirmation drafts in the source folder's `.agent-handoff.md` until confirmed):

- Keep `Change:` to a 1-sentence high-signal summary and put details in `Ref:`.
- If a change affects ≥ 3 targets with independent schedules, split it into per-target (or closely coupled) short entries so each target can consume and archive without blocking others.
- **Zero-copy targeted action sheets**: When a single weekly/sprint action sheet holds starter prompts for multiple subfolders, keep them in one human-readable file and tag each section heading with `[target: <relative-path>]` (e.g., `### [target: subproject-a] Weekly focus`). Point `.sync-bus.md`'s `Ref:` to that sheet so opening any subfolder and saying *"continue"* pulls **only** the matching `[target: ...]` section (strictly ignoring other folders' sections) and marks `Done:` upon completion.
- **Zero-config nested workspaces**: Even in brand-new parent folders without `.sync-bus.md`, each independent subproject maintains its own `.agent-handoff.md` (created automatically on first edit or settled plan). Opening the parent folder shallow-scans existing `.agent-handoff.md` cards 1–2 levels down (never source code) so *"continue"* works seamlessly both top-down and bottom-up.
- **Path refactors / folder moves**: When moving or renaming shared folders/files across the tree, immediately update all active path references across affected folders (skipping immutable historical transcripts/archives), record the `Old -> New` mapping and reason in local `.agent-handoff.md`, and append a concise `[verified]` notice in `.sync-bus.md` so downstream agents know why paths changed.

```markdown
- [pending] YYYY-MM-DD | <Agent> | [directive|verified|proposal]
  From: `<source-folder>` -> To: `<target-folder-1>`, `<target-folder-2>`
  Change: <1-sentence substantive change> | Impact: <action needed or conflict risk> | Ref: `<exact file path>`
  Done: <consumed targets>
```

## 4. Sync Health Check (Read-Only Audit)

When asked to check collaboration health (*"检查协作运行情况"*), run `scripts/check-health.ps1 -Root <ROOT>` (or inspect manually) without modifying files:
1. **Stale handoffs**: `.agent-handoff.md` older than latest `git log` commit or modified project files.
2. **Broken locks**: any *Locked* item reverted or refactored without user approval.
3. **Low-signal notices**: `.sync-bus.md` entries missing `Impact`/`Ref` or stuck `[pending]` > 7 days.
4. **Misplaced files**: any `.agent-handoff.md` accidentally created inside source, docs, or release subfolders.
5. **User notes**: check `local-only/FEEDBACK.md` if present, then report `Problem -> Which agent/rule -> Suggested tweak`.

## 5. Cold-Tier Chat Lookup (Only When Explicitly Asked)

Never read raw chat logs by default. When requested, search summaries first (Devin `%APPDATA%\Devin\cli\summaries\`, Antigravity `~/.gemini/antigravity/conversation_summaries.db`), then extract only matching keyword snippets.

## 6. Deep Folder Refactor, Dynamic `_outputs/`, & Orphan Cache GC

1. **Relative-path portability, fractal hub topology, & controlled vocabulary (rename-proof design)**:
   - Inside any subproject, docs and scripts must resolve sibling/ancestor resources via depth-accurate relative paths (`../`, `../../_docs/...`, `Path(__file__).resolve().parents[...]`) rather than hardcoding absolute drive paths or the subproject's own directory name—guaranteeing that opening any subfolder standalone (without the root workspace open) still resolves ancestor `_docs/` guides and hub `README.md` files without error. Cross-project notes should cite stable project IDs routed through the root/category `README.md` hub instead of deep-linking internal subfolder paths.
   - Apply a **uniform fractal hub topology from root to leaf**: use `README.md` as the dashboard/entry at every level (including workspace root), `_docs/` pinned at row 1 for cross-cutting guides (isolating any personal language/terminology study notebook such as `_docs/vocabulary.md` as **AI-exempt** during domain writing/coding tasks), and `<nn><singular-noun>` zero-hyphen names across all top-level domain categories.
   - Maintain a **strict one-word-one-meaning vocabulary** across all sibling categories (e.g., `_docs/` + `advisor.md` / `vocabulary.md`, `_outputs/` + `message.md` + `study/`, `docs/{status,direction,style,milestones}`, `local/ledger.md`, `models/` + `vectors/`, `src/`, `work/{rounds,weeks,runs,drafts,practice}`, and meeting/sprint hubs `action.md`, `YYYYMM/rollup.md`, `YYYYMMDD/{raw,prep,minutes}`) so an agent never confuses terms across domains.
2. **Deep structural refactor (never a cosmetic outer rename alone)**:
   - Use **singular category nouns + zero hyphens** for top-level domain folders, `_docs/` pinned at row 1 for genuinely shared cross-project templates/rules/scripts (return project-specific references and domain-heavy models from meeting `raw/` folders to each project's own `inputs/`), and `<id><word>` (or `<id><word1>-<word2>`) for subprojects.
   - Enforce **`_outputs/` as a dynamic active-sprint workbench + permanent milestone truth vault**: keep only current finalized outbound deliverables and `message.md` at the top of `_outputs/`, place active-sprint companion self-study/reference notes in `_outputs/study/` (physically isolated from outbound attachments), and retire superseded sprints into pure 8-digit date folders (`work/weeks/YYYYMMDD/` or `work/rounds/` without verbose prefix noise). Permanently anchor locked specifications/definitions in `docs/milestones/` and generator scripts in `src/` so retired sprint folders remain pure historical snapshots rather than single points of failure. Keep completed/published projects in place so cross-project links never break; strip abandoned non-projects out of the numbering sequence.
   - **Mandatory legacy & runtime slimming**: audit and remove expired/bloated early skills, stale JSON state schemas, and embedded heavy runtimes (portable Python/Node, virtualenvs, portable CAD/GUI apps) to the OS Recycle Bin / external runtime roots (keeping only lightweight `requirements*.txt` / lock manifests).
   - Run a workspace-wide markdown/script link check (`0` broken links required) after updating active references.
3. **One-command Orphan Conversation & Dead IDE Cache GC**:
   - Renaming or deleting workspace folders leaves orphaned AI conversations (`~/.gemini/antigravity/brain/<id>`, `conversations/<id>.db`), stale project registry files (`~/.gemini/config/projects/*.json`), and dead IDE `workspaceStorage` folders (`%APPDATA%/{Code,Antigravity}/User/workspaceStorage`).
   - Whenever completing a folder rename refactor, or whenever the user triggers cleanup (*"清理幽灵对话"*, *"清理死缓存"*, *"清理失效路径对话"*, *"clean orphans"*), run:
     - Preview: `python "<this-skill-dir>/scripts/clean_orphans.py" --dry-run`
     - Execute: `python "<this-skill-dir>/scripts/clean_orphans.py" --apply --protect-id <current-conversation-id>`
   - Safety: `clean_orphans.py` automatically protects the active conversation and skips unmounted external drives.
4. **Move-Aware Incremental 1:1 Mirror Backup (`mirror_backup.py`)**:
   - Whenever backing up a workspace to an external drive (*"备份工作区"*, *"增量镜像备份"*, *"mirror backup"*), use `scripts/mirror_backup.py` instead of blind drag-overwrite or plain `robocopy /MIR`:
     - Unchanged files at the same path -> skipped (`0` I/O).
     - Moved or renamed files (even across major folder restructures) -> matched by byte size + multi-window / SHA-256 fingerprint and relocated **in-place** on the backup drive (`0` bytes re-copied over USB).
     - New/modified files -> copied preserving timestamps; deleted files/folders -> pruned so the backup stays an exact 1:1 mirror without bloating.
     - Preview first: `python "<this-skill-dir>/scripts/mirror_backup.py" --source "<src>" --dest "<dst>" --dry-run`
     - Execute: `python "<this-skill-dir>/scripts/mirror_backup.py" --source "<src>" --dest "<dst>" --apply`
