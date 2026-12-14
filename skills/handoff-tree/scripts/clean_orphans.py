#!/usr/bin/env python3
r"""
Orphan Conversation & Dead Workspace Cache Garbage Collector (handoff-tree)

Detects and purges orphaned AI conversations, stale project configs, and dead IDE
workspaceStorage caches left behind after folder renames, refactors, or deletions:
  1. Antigravity (~/.gemini/antigravity/): conversations (and their subagent children)
     whose bound workspace folder / project folder no longer exists on disk, plus
     disk-only orphan brain/ or conversations/*.db shards not belonging to any valid workspace.
  2. Antigravity Project Registry (~/.gemini/config/projects/*.json): project metadata
     pointing to deleted/renamed directories.
  3. VS Code / Antigravity workspaceStorage (%APPDATA%/{Code,Antigravity,antigravity-hans}/User/workspaceStorage):
     per-workspace state caches whose workspace.json folder URI no longer exists.

Safety guarantees:
  - Never touches the active conversation (ANTIGRAVITY_CONVERSATION_ID or --protect-id).
  - Skips paths on unmounted drives (e.g., an unplugged USB drive E:\ is NOT treated as deleted).
  - Supports --dry-run (default preview) and --apply (execute cleanup).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sqlite3
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

SAFE_ID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")

GEMINI_DIR = Path.home() / ".gemini"
AGY_DIR = GEMINI_DIR / "antigravity"
PROJECTS_DIR = GEMINI_DIR / "config" / "projects"
SUMMARIES_DB = AGY_DIR / "conversation_summaries.db"
CONVS_DIR = AGY_DIR / "conversations"
BRAIN_DIR = AGY_DIR / "brain"
ANNOTATIONS_DIR = AGY_DIR / "annotations"
CHAPTER_DIR = AGY_DIR / "chapter_titles"
PRESENCE_DIR = AGY_DIR / "presence"


def decode_file_uri(uri: str) -> str:
    if not uri:
        return ""
    raw = uri[8:] if uri.startswith("file:///") else uri
    path = urllib.parse.unquote(raw)
    if os.name == "nt":
        path = path.lstrip("/").replace("/", "\\")
    return path


def is_local_path_dead(path_str: str) -> bool:
    """True only if the drive/root is mounted AND the target path no longer exists."""
    if not path_str:
        return False
    if os.name == "nt":
        if len(path_str) >= 2 and path_str[1] == ":":
            drive_root = path_str[:2] + "\\"
            if not os.path.exists(drive_root):
                return False  # Unmounted external drive -> keep safe
            return not os.path.exists(path_str)
        return False
    return path_str.startswith("/") and not os.path.exists(path_str)


def dir_or_file_size(p: Path) -> int:
    if not p.exists():
        return 0
    if p.is_file():
        try:
            return p.stat().st_size
        except OSError:
            return 0
    total = 0
    for root, _, files in os.walk(p):
        for f in files:
            try:
                total += (Path(root) / f).stat().st_size
            except OSError:
                pass
    return total


def ls_delete_conversation(cid: str) -> bool:
    addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    token = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    if not addr or not token:
        return False
    url = f"http://{addr}/product.v1.ConversationService/DeleteConversation"
    req = urllib.request.Request(
        url,
        data=json.dumps({"conversationId": cid}).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": token,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=3.0):
            return True
    except Exception:
        return False


def scan_dead_projects() -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    all_projects: dict[str, dict[str, Any]] = {}
    dead_projects: list[dict[str, Any]] = []
    if not PROJECTS_DIR.exists():
        return all_projects, dead_projects
    for p in sorted(PROJECTS_DIR.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
            pid = str(data.get("id") or p.stem)
            name = str(data.get("name") or pid)
            res = data.get("projectResources", {}).get("resources", [])
            folder = decode_file_uri(str(res[0].get("folderUri", ""))) if isinstance(res, list) and res else ""
            dead = is_local_path_dead(folder)
            info = {"id": pid, "name": name, "folder": folder, "jsonPath": p, "dead": dead}
            all_projects[pid] = info
            if dead:
                dead_projects.append(info)
        except Exception:
            continue
    return all_projects, dead_projects


def conv_disk_targets(cid: str) -> list[Path]:
    targets = [
        CONVS_DIR / f"{cid}.db",
        CONVS_DIR / f"{cid}.db-shm",
        CONVS_DIR / f"{cid}.db-wal",
        BRAIN_DIR / cid,
        ANNOTATIONS_DIR / f"{cid}.pbtxt",
        PRESENCE_DIR / f"{cid}.lock",
    ]
    if CHAPTER_DIR.exists():
        targets.extend(CHAPTER_DIR.glob(f"{cid}*"))
    return [t for t in targets if t.exists()]


def scan_orphan_conversations(
    all_projects: dict[str, dict[str, Any]],
    protected_ids: set[str],
) -> list[dict[str, Any]]:
    orphans: dict[str, dict[str, Any]] = {}
    parent_map: dict[str, str] = {}
    rows_by_id: dict[str, dict[str, Any]] = {}

    if SUMMARIES_DB.exists():
        con = sqlite3.connect(f"file:{SUMMARIES_DB.as_posix()}?mode=ro", uri=True, timeout=3.0)
        con.row_factory = sqlite3.Row
        try:
            for row in con.execute(
                "SELECT conversation_id, title, workspace_uris, project_id, parent_conversation_id "
                "FROM conversation_summaries"
            ):
                cid = str(row["conversation_id"] or "").strip()
                if not SAFE_ID_RE.match(cid):
                    continue
                d = dict(row)
                rows_by_id[cid] = d
                if d.get("parent_conversation_id"):
                    parent_map[cid] = str(d["parent_conversation_id"])
            try:
                for cid, pid in con.execute("SELECT conversation_id, parent_id FROM conversation_parents"):
                    if cid and pid:
                        parent_map[str(cid)] = str(pid)
            except sqlite3.OperationalError:
                pass
        finally:
            con.close()

    # Pass 1: Direct workspace / project path check
    for cid, d in rows_by_id.items():
        if cid in protected_ids:
            continue
        uris_raw = d.get("workspace_uris") or ""
        paths: list[str] = []
        try:
            arr = json.loads(uris_raw) if uris_raw else []
            if isinstance(arr, list):
                paths = [decode_file_uri(str(u)) for u in arr if u]
        except Exception:
            pass

        pid = str(d.get("project_id") or "")
        proj_info = all_projects.get(pid)
        if not paths and proj_info and proj_info.get("folder"):
            paths = [proj_info["folder"]]

        local_paths = [p for p in paths if p]
        if local_paths and all(is_local_path_dead(p) for p in local_paths):
            targets = conv_disk_targets(cid)
            sz = sum(dir_or_file_size(t) for t in targets)
            orphans[cid] = {
                "id": cid,
                "title": d.get("title") or "",
                "deadPath": local_paths[0],
                "reason": "dead_workspace_path",
                "sizeBytes": sz,
            }

    # Pass 1b: Live Antigravity Language Server check (catches sidebar conversations bound to dead projects)
    addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    token = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    if addr and token:
        try:
            req = urllib.request.Request(
                f"http://{addr}/product.v1.ConversationService/ListConversations",
                data=json.dumps({"pageSize": 100, "includeArchived": True}).encode("utf-8"),
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "Connect-Protocol-Version": "1",
                    "x-antigravity-csrf-token": token,
                },
            )
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                live_data = json.loads(resp.read().decode("utf-8"))
            for c in live_data.get("conversations", []):
                cid = str(c.get("id") or "").strip()
                if not SAFE_ID_RE.match(cid) or cid in protected_ids or cid in orphans:
                    continue
                meta = c.get("metadata") or {}
                if meta.get("parentConversationId"):
                    parent_map[cid] = str(meta["parentConversationId"])
                pid = str(meta.get("projectId") or "")
                proj_info = all_projects.get(pid)
                if proj_info and proj_info.get("dead"):
                    targets = conv_disk_targets(cid)
                    sz = sum(dir_or_file_size(t) for t in targets)
                    title = (c.get("annotations") or {}).get("title") or (c.get("state") or {}).get("summary") or ""
                    orphans[cid] = {
                        "id": cid,
                        "title": title,
                        "deadPath": proj_info["folder"],
                        "reason": "live_ls_dead_project",
                        "sizeBytes": sz,
                    }
        except Exception:
            pass

    # Pass 2: Subagent / child conversations whose root parent is an orphan
    changed = True
    while changed:
        changed = False
        for cid, parent_id in parent_map.items():
            if cid in protected_ids or cid in orphans:
                continue
            if parent_id in orphans:
                targets = conv_disk_targets(cid)
                sz = sum(dir_or_file_size(t) for t in targets)
                orphans[cid] = {
                    "id": cid,
                    "title": (rows_by_id.get(cid) or {}).get("title") or "(subagent)",
                    "deadPath": orphans[parent_id]["deadPath"],
                    "reason": f"child_of_orphan:{parent_id[:8]}",
                    "sizeBytes": sz,
                }
                changed = True

    return sorted(orphans.values(), key=lambda x: -x["sizeBytes"])


def scan_dead_ide_workspaces() -> list[dict[str, Any]]:
    dead_ws: list[dict[str, Any]] = []
    appdata = os.environ.get("APPDATA", "")
    if not appdata:
        return dead_ws
    for app in ("Code", "Antigravity", "antigravity-hans", "Cursor"):
        ws_root = Path(appdata) / app / "User" / "workspaceStorage"
        if not ws_root.exists():
            continue
        for sub in sorted(ws_root.iterdir()):
            if not sub.is_dir():
                continue
            wj = sub / "workspace.json"
            if not wj.is_file():
                continue
            try:
                data = json.loads(wj.read_text(encoding="utf-8", errors="replace"))
                uri = str(data.get("folder") or data.get("workspace") or "")
                folder = decode_file_uri(uri)
                if is_local_path_dead(folder):
                    dead_ws.append(
                        {
                            "app": app,
                            "cacheDir": sub,
                            "deadPath": folder,
                            "sizeBytes": dir_or_file_size(sub),
                        }
                    )
            except Exception:
                continue
    return sorted(dead_ws, key=lambda x: -x["sizeBytes"])


def apply_cleanup(
    orphan_convs: list[dict[str, Any]],
    dead_projects: list[dict[str, Any]],
    dead_ws: list[dict[str, Any]],
) -> dict[str, Any]:
    freed_bytes = 0
    deleted_convs = 0
    locked_items: list[str] = []

    cids_to_clean_db: list[str] = []
    for item in orphan_convs:
        cid = item["id"]
        pre_sz = int(item.get("sizeBytes") or 0)
        api_ok = ls_delete_conversation(cid)
        ok_all = True
        rem_targets = conv_disk_targets(cid)
        if api_ok and not rem_targets:
            freed_bytes += pre_sz
        for t in rem_targets:
            sz = dir_or_file_size(t)
            try:
                if t.is_dir():
                    shutil.rmtree(t)
                else:
                    t.unlink()
                freed_bytes += sz
            except Exception as e:
                ok_all = False
                locked_items.append(f"{t} ({e})")
        cids_to_clean_db.append(cid)
        if ok_all:
            deleted_convs += 1

    if SUMMARIES_DB.exists() and cids_to_clean_db:
        con = None
        try:
            con = sqlite3.connect(str(SUMMARIES_DB), timeout=5.0)
            cur = con.cursor()
            for cid in cids_to_clean_db:
                cur.execute("DELETE FROM conversation_summaries WHERE conversation_id = ?", (cid,))
                for tbl in ("conversations_fts", "conversation_parents"):
                    try:
                        cur.execute(f"DELETE FROM {tbl} WHERE conversation_id = ?", (cid,))
                    except sqlite3.OperationalError:
                        pass
            con.commit()
        except Exception as e:
            locked_items.append(f"conversation_summaries.db ({e})")
        finally:
            if con:
                con.close()

    deleted_projs = 0
    for p in dead_projects:
        jp: Path = p["jsonPath"]
        try:
            sz = dir_or_file_size(jp)
            jp.unlink()
            freed_bytes += sz
            deleted_projs += 1
        except Exception as e:
            locked_items.append(f"{jp} ({e})")

    deleted_ws = 0
    for w in dead_ws:
        cd: Path = w["cacheDir"]
        try:
            sz = w["sizeBytes"]
            shutil.rmtree(cd)
            freed_bytes += sz
            deleted_ws += 1
        except Exception as e:
            locked_items.append(f"{cd} ({e})")

    return {
        "deletedConversations": deleted_convs,
        "deletedProjects": deleted_projs,
        "deletedWorkspaceCaches": deleted_ws,
        "freedMB": round(freed_bytes / (1024 * 1024), 2),
        "lockedItems": locked_items,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean orphaned AI conversations & dead IDE workspace caches.")
    parser.add_argument("--dry-run", action="store_true", help="Preview orphan items without deleting (default).")
    parser.add_argument("--apply", action="store_true", help="Execute deletion (default is dry-run preview).")
    parser.add_argument("--protect-id", action="append", default=[], help="Conversation ID(s) to protect.")
    args = parser.parse_args()

    protected = {x.strip() for x in args.protect_id if x.strip()}
    env_cid = os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip()
    if env_cid:
        protected.add(env_cid)

    all_projs, dead_projs = scan_dead_projects()
    orphan_convs = scan_orphan_conversations(all_projs, protected)
    dead_ws = scan_dead_ide_workspaces()

    conv_mb = round(sum(x["sizeBytes"] for x in orphan_convs) / (1024 * 1024), 2)
    ws_mb = round(sum(x["sizeBytes"] for x in dead_ws) / (1024 * 1024), 2)

    print(f"=== Orphan Conversation & Dead Workspace Cache Audit ({'APPLY' if args.apply else 'DRY-RUN'}) ===")
    print(f"1. Orphan Antigravity conversations: {len(orphan_convs)} ({conv_mb} MB)")
    for c in orphan_convs[:15]:
        print(f"   - [{c['id'][:8]}] {round(c['sizeBytes']/1048576, 2)} MB | {c['deadPath']} | {c['title']}")
    if len(orphan_convs) > 15:
        print(f"   ... and {len(orphan_convs) - 15} more.")

    print(f"2. Stale Antigravity project configs: {len(dead_projs)}")
    for p in dead_projs:
        print(f"   - {p['name']} -> {p['folder']}")

    print(f"3. Dead IDE workspaceStorage caches: {len(dead_ws)} ({ws_mb} MB)")
    for w in dead_ws:
        print(f"   - [{w['app']}] {round(w['sizeBytes']/1048576, 2)} MB | {w['deadPath']}")

    if args.apply:
        rep = apply_cleanup(orphan_convs, dead_projs, dead_ws)
        print("\n=== Cleanup Result ===")
        print(json.dumps(rep, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
