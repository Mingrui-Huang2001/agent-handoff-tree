# Walkthrough: Primary AI (Antigravity) + Secondary AI Across Nested Folders

Suppose `<ROOT>` contains both non-Git research folders and a Git software project:

```text
workspace/
├── .sync-bus.md
├── 01_paper_vibration/          (plain folder, no Git)
├── 03_meetings/2026-11-18/      (plain folder, read-only raw recordings)
└── 05_software/mesh-generator/  (Git repository)
    ├── .agent-handoff.md        (listed in .git/info/exclude)
    ├── AGENTS.md
    └── src/
```

## 1. Cross-branch notice (`03_meetings` -> `05_software/mesh-generator`)

You summarize a meeting in **Antigravity** inside `03_meetings/2026-11-18`. Because a new modeling requirement affects `mesh-generator`, the Primary AI appends 1 entry to `workspace/.sync-bus.md`:

```markdown
- [pending] 2026-11-28 | Antigravity | [directive]
  From: `03_meetings/2026-11-18` -> To: `05_software/mesh-generator`
  Change: Add optional 4mm ring-joint gap | Impact: Update geometry builder & UI schema | Ref: `03_meetings/2026-11-18/minutes.md`
  Done:
```

## 2. Automatic pickup + Stage Gate in `mesh-generator`

Next day, a **Secondary AI** opens `05_software/mesh-generator` and you ask for a design plan.
1. The Secondary AI filters `workspace/.sync-bus.md` for `05_software/mesh-generator`, spots the notice immediately without you reminding it, drafts the plan, and writes `.agent-handoff.md` with `Stage: plan-pending`.
2. You switch to **Antigravity** in VS Code and say *"Check how this looks"*.
3. Antigravity reads `.agent-handoff.md`, sees `Stage: plan-pending`, and **reviews the plan without prematurely editing `src/`**.

## 3. Lock prevents accidental rollback

Once you say *"Execute"*, Antigravity implements the gap option, discovers headless browser tests hang on native `window.alert()`, fixes it with inline banners, commits, and writes `.agent-handoff.md`:

```markdown
- **Agent**: Antigravity | **Time**: 2026-11-28 21:30
- **Stage**: `implementing`
- **Scope**: `05_software/mesh-generator` | **Git**: `main @ 9f3c2a1`

## Transient changes
- `src/geometry.py`, `src/ui.js`: added 4mm ring-joint gap toggle; Marked `.sync-bus.md` notice Done.

## Locked (do not revert or refactor without user consent)
- `src/ui.js` inline toast banner: NEVER replace with `alert()`/`confirm()` (blocks headless browser test runner).

## Next
- Add export unit test for `ring_gap=4.0` in `tests/test_export.py`.

## Last verification
- `pytest tests/test_geometry.py -k gap` passed (3/3). Full suite not run yet.
```

When a **Secondary AI** (or a fresh session) later opens the project and you type *"Continue"*, it reads those 18 lines + `git log -n 3 --oneline`, writes `tests/test_export.py`, and **leaves the inline banner untouched**.
