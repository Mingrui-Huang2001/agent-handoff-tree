#!/usr/bin/env python3
r"""
Move-Aware Incremental Mirror Backup (handoff-tree)

Synchronizes a source directory to a backup destination as an exact 1:1 mirror while
minimizing cross-drive USB I/O:
  1. Unchanged files at the same relative path (matching size & mtime within tolerance) -> skipped (0 I/O).
  2. Moved or renamed files (content unchanged, relative path changed) -> detected via size +
     fast multi-chunk / SHA-256 content fingerprint and moved IN-PLACE on the destination drive
     (0 bytes copied across USB!).
  3. Newly added or content-modified files -> copied preserving timestamps (shutil.copy2).
  4. Files and folders deleted from source -> pruned from destination so backup never bloats.

Safety guarantees:
  - Default mode is --dry-run (preview summary without modifying destination). Pass --apply to execute.
  - Refuses to prune destination if source does not exist or contains 0 files.
  - Refuses overlapping source/destination paths.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Set, Tuple

MTIME_TOLERANCE_NS = 2_000_000_000  # 2 seconds tolerance across filesystems
SAMPLE_THRESHOLD = 4 * 1024 * 1024  # 4 MB
SAMPLE_CHUNK = 512 * 1024           # 512 KB x 3 (head, middle, tail)
WIN_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def scan_tree(root: Path) -> Tuple[Dict[str, Tuple[int, int]], Set[str]]:
    """Return (files_map: rel_posix -> (size, mtime_ns), dirs_set: rel_posix)."""
    files_map: Dict[str, Tuple[int, int]] = {}
    dirs_set: Set[str] = set()
    if not root.exists():
        return files_map, dirs_set

    root_str = str(root)
    prefix_len = len(root_str.rstrip("\\/")) + 1

    stack = [root_str]
    while stack:
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    if entry.is_symlink() or (hasattr(entry, "is_junction") and entry.is_junction()):
                        continue
                    stem_upper = entry.name.split(".", 1)[0].upper()
                    if os.name == "nt" and stem_upper in WIN_RESERVED_NAMES:
                        continue
                    rel = entry.path[prefix_len:].replace("\\", "/")
                    if entry.is_dir(follow_symlinks=False):
                        dirs_set.add(rel)
                        stack.append(entry.path)
                    elif entry.is_file(follow_symlinks=False):
                        st = entry.stat(follow_symlinks=False)
                        files_map[rel] = (st.st_size, st.st_mtime_ns)
        except OSError as e:
            print(f"[WARN] Failed scanning {cur}: {e}", file=sys.stderr)
    return files_map, dirs_set


def fast_sample_hash(path: Path, size: int) -> str:
    """Fast 3-window (head + mid + tail) SHA-256 fingerprint for large files, full hash for <= 4 MB."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        if size <= SAMPLE_THRESHOLD:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        else:
            h.update(f.read(SAMPLE_CHUNK))
            f.seek(size // 2)
            h.update(f.read(SAMPLE_CHUNK))
            f.seek(max(0, size - SAMPLE_CHUNK))
            h.update(f.read(SAMPLE_CHUNK))
    return h.hexdigest()


def full_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(2 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def detect_moves(
    src_root: Path,
    dst_root: Path,
    src_files: Dict[str, Tuple[int, int]],
    dst_files: Dict[str, Tuple[int, int]],
    missing_at_dst: Set[str],
    orphans_at_dst: Set[str],
) -> List[Tuple[str, str, int]]:
    """
    Match orphans_at_dst -> missing_at_dst with identical content.
    Returns list of (old_dst_rel, new_dst_rel, size_bytes).
    """
    if not missing_at_dst or not orphans_at_dst:
        return []

    missing_by_size: Dict[int, List[str]] = {}
    for rel in missing_at_dst:
        sz = src_files[rel][0]
        if sz > 0:
            missing_by_size.setdefault(sz, []).append(rel)

    orphans_by_size: Dict[int, List[str]] = {}
    for rel in orphans_at_dst:
        sz = dst_files[rel][0]
        if sz in missing_by_size:
            orphans_by_size.setdefault(sz, []).append(rel)

    moves: List[Tuple[str, str, int]] = []
    for sz, dst_rels in orphans_by_size.items():
        src_rels = missing_by_size[sz]

        # Group dst orphans by sample hash
        dst_by_sample: Dict[str, List[str]] = {}
        for drel in dst_rels:
            try:
                sh = fast_sample_hash(dst_root / drel, sz)
                dst_by_sample.setdefault(sh, []).append(drel)
            except OSError:
                continue

        for srel in src_rels:
            try:
                sh = fast_sample_hash(src_root / srel, sz)
            except OSError:
                continue
            cands = dst_by_sample.get(sh)
            if not cands:
                continue

            s_mtime = src_files[srel][1]
            matched_drel = None
            # Prefer mtime-matching candidate (3-window sample + exact size + exact mtime)
            for idx, drel in enumerate(cands):
                if abs(s_mtime - dst_files[drel][1]) <= MTIME_TOLERANCE_NS:
                    matched_drel = cands.pop(idx)
                    break

            # If mtime differs, require full SHA-256 verification before treating as identical move
            if matched_drel is None:
                try:
                    s_full = full_sha256(src_root / srel)
                except OSError:
                    continue
                for idx, drel in enumerate(cands):
                    try:
                        if sz <= SAMPLE_THRESHOLD or full_sha256(dst_root / drel) == s_full:
                            matched_drel = cands.pop(idx)
                            break
                    except OSError:
                        continue

            if matched_drel is not None:
                moves.append((matched_drel, srel, sz))

    return moves


def win_long_path(p: Path) -> str:
    s = str(p)
    if os.name == "nt" and not s.startswith("\\\\?\\") and len(s) >= 240:
        return "\\\\?\\" + s
    return s


def force_writable(p: Path) -> None:
    try:
        os.chmod(win_long_path(p), 0o666)
    except OSError:
        pass


def copy_one(task: Tuple[Path, Path]) -> int:
    s_path, d_path = task
    dp_parent = win_long_path(d_path.parent)
    os.makedirs(dp_parent, exist_ok=True)
    sp_str = win_long_path(s_path)
    dp_str = win_long_path(d_path)
    if os.path.exists(dp_str):
        force_writable(d_path)
    st = os.stat(sp_str)
    try:
        shutil.copy2(sp_str, dp_str)
    except OSError:
        # Fallback for USB/external drivers or paths where Win32 CopyFile2 raises WinError 87
        with open(sp_str, "rb") as fsrc, open(dp_str, "wb") as fdst:
            shutil.copyfileobj(fsrc, fdst, length=2 * 1024 * 1024)
        os.utime(dp_str, ns=(st.st_atime_ns, st.st_mtime_ns))
    return st.st_size


def fmt_bytes(n: int) -> str:
    if n >= 1024 ** 3:
        return f"{n / (1024 ** 3):.2f} GB"
    if n >= 1024 ** 2:
        return f"{n / (1024 ** 2):.2f} MB"
    if n >= 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n} B"


def main() -> int:
    parser = argparse.ArgumentParser(description="Move-aware incremental 1:1 mirror backup.")
    parser.add_argument("--source", required=True, help="Source directory path.")
    parser.add_argument("--dest", required=True, help="Destination mirror directory path.")
    parser.add_argument("--dry-run", action="store_true", help="Preview plan without modifying destination (default).")
    parser.add_argument("--apply", action="store_true", help="Execute mirror synchronization.")
    parser.add_argument("--threads", type=int, default=4, help="Worker threads for small-file copying (default: 4, HDD-friendly).")
    args = parser.parse_args()

    src_root = Path(args.source).resolve()
    dst_root = Path(args.dest).resolve()

    if not src_root.is_dir():
        print(f"[ERROR] Source directory does not exist: {src_root}", file=sys.stderr)
        return 1
    if src_root == dst_root or src_root in dst_root.parents or dst_root in src_root.parents:
        print(f"[ERROR] Source and destination paths must not overlap: {src_root} vs {dst_root}", file=sys.stderr)
        return 1

    t0 = time.perf_counter()
    src_files, src_dirs = scan_tree(src_root)
    if not src_files:
        print(f"[BLOCKED] Source directory contains 0 files; aborting to prevent accidental wipe: {src_root}", file=sys.stderr)
        return 1

    dst_files, dst_dirs = scan_tree(dst_root)

    unchanged: List[str] = []
    updated: List[str] = []
    missing_at_dst: Set[str] = set()

    for rel, (s_sz, s_mt) in src_files.items():
        d_info = dst_files.get(rel)
        if d_info is None:
            missing_at_dst.add(rel)
        else:
            d_sz, d_mt = d_info
            if s_sz == d_sz and abs(s_mt - d_mt) <= MTIME_TOLERANCE_NS:
                unchanged.append(rel)
            else:
                updated.append(rel)

    orphans_at_dst: Set[str] = set(dst_files.keys()) - set(src_files.keys())

    # Detect moved/renamed files so they can be relocated in-place on destination
    moves = detect_moves(src_root, dst_root, src_files, dst_files, missing_at_dst, orphans_at_dst)
    moved_old = {m[0] for m in moves}
    moved_new = {m[1] for m in moves}

    to_add = sorted(missing_at_dst - moved_new)
    to_copy = sorted(to_add + updated)
    to_delete = sorted(orphans_at_dst - moved_old)

    unchanged_bytes = sum(src_files[r][0] for r in unchanged)
    moved_bytes = sum(m[2] for m in moves)
    copy_bytes = sum(src_files[r][0] for r in to_copy)
    del_bytes = sum(dst_files[r][0] for r in to_delete)

    t_plan = time.perf_counter() - t0
    mode = "APPLY" if args.apply else "DRY-RUN"
    print(f"=== Move-Aware Mirror Backup Plan ({mode}) [{t_plan:.2f}s scan] ===")
    print(f"  Source             : {src_root} ({len(src_files)} files, {fmt_bytes(sum(v[0] for v in src_files.values()))})")
    print(f"  Destination        : {dst_root} ({len(dst_files)} files currently)")
    print(f"  1. Unchanged skip  : {len(unchanged):6d} files ({fmt_bytes(unchanged_bytes)})")
    print(f"  2. In-place move   : {len(moves):6d} files ({fmt_bytes(moved_bytes)} saved from USB copy!)")
    print(f"  3. Add / Update    : {len(to_copy):6d} files ({fmt_bytes(copy_bytes)} to copy: {len(to_add)} new, {len(updated)} modified)")
    print(f"  4. Prune deleted   : {len(to_delete):6d} files ({fmt_bytes(del_bytes)} to remove)")

    for old_r, new_r, sz in moves[:10]:
        print(f"     [MOVE] {old_r} -> {new_r} ({fmt_bytes(sz)})")
    if len(moves) > 10:
        print(f"     ... and {len(moves) - 10} more in-place moves.")

    if not args.apply:
        return 0

    t_exec = time.perf_counter()
    dst_root.mkdir(parents=True, exist_ok=True)

    # Step 1: Execute in-place moves on destination drive
    for old_r, new_r, _ in moves:
        old_p = dst_root / old_r
        new_p = dst_root / new_r
        new_p.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(old_p), str(new_p))
        # Align exact mtime with source
        st = (src_root / new_r).stat()
        os.utime(new_p, ns=(st.st_atime_ns, st.st_mtime_ns))

    # Step 2: Delete truly removed files before copying (frees space on dest first)
    for drel in to_delete:
        dp = dst_root / drel
        try:
            force_writable(dp)
            dp.unlink()
        except FileNotFoundError:
            pass

    # Step 3: Copy new/modified files (small files via limited pool, large >= 16MB sequentially to prevent HDD thrashing)
    small_tasks: List[Tuple[Path, Path]] = []
    large_tasks: List[Tuple[Path, Path]] = []
    for crel in to_copy:
        sp = src_root / crel
        dp = dst_root / crel
        if src_files[crel][0] >= 16 * 1024 * 1024:
            large_tasks.append((sp, dp))
        else:
            small_tasks.append((sp, dp))

    copied_bytes = 0
    copied_count = 0
    total_to_copy = len(to_copy)

    if small_tasks:
        workers = max(1, min(args.threads, 8))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for b in pool.map(copy_one, small_tasks):
                copied_bytes += b
                copied_count += 1
                if copied_count % 2000 == 0:
                    print(f"  ... copied {copied_count}/{total_to_copy} files ({fmt_bytes(copied_bytes)} / {fmt_bytes(copy_bytes)})", flush=True)

    for sp, dp in large_tasks:
        b = copy_one((sp, dp))
        copied_bytes += b
        copied_count += 1
        if copied_count % 10 == 0 or copied_count == total_to_copy:
            print(f"  ... copied {copied_count}/{total_to_copy} files ({fmt_bytes(copied_bytes)} / {fmt_bytes(copy_bytes)})", flush=True)

    # Step 4: Prune stale directories bottom-up and ensure empty source directories exist
    _, cur_dst_dirs = scan_tree(dst_root)
    stale_dirs = sorted(cur_dst_dirs - src_dirs, key=lambda s: s.count("/"), reverse=True)
    removed_dirs = 0
    for sdir in stale_dirs:
        dp = dst_root / sdir
        try:
            dp.rmdir()
            removed_dirs += 1
        except OSError:
            pass

    for sdir in sorted(src_dirs):
        (dst_root / sdir).mkdir(parents=True, exist_ok=True)

    dt = time.perf_counter() - t_exec
    result = {
        "durationSec": round(dt, 2),
        "unchangedSkipped": len(unchanged),
        "movedInPlace": len(moves),
        "movedSavedMB": round(moved_bytes / 1048576, 2),
        "copiedFiles": copied_count,
        "copiedMB": round(copied_bytes / 1048576, 2),
        "deletedFiles": len(to_delete),
        "removedDirs": removed_dirs,
    }
    print("\n=== Mirror Sync Completed ===")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
