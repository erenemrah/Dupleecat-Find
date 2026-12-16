#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Dupleecat Find - finds and lists files with byte-identical content.

Scans the home directory ($HOME) by default. Uses only the Python standard
library.

Algorithm (each stage narrows the candidates of the previous one):
  1. The directory tree is walked; only regular files are taken and symbolic
     links are not followed. Hard links to the same inode count as a single
     file (they take no extra disk space).
  2. Files are grouped by size; unique sizes are dropped.
  3. A partial hash is taken from the first and last blocks of the rest.
  4. Files whose partial hashes match get a full BLAKE2b hash.
  5. (Optional, --verify) Files in the same group are compared byte by byte.

User-visible text is English in the source and translated at run time via
dupleecat_i18n (language taken from the environment).
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import stat
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import partial

from dupleecat_i18n import _, detect_language, set_language

__version__ = "1.1"

CHUNK = 1024 * 1024          # read block size for the full hash
PARTIAL = 64 * 1024          # bytes read from the start/end for the partial hash


@dataclass(frozen=True)
class FileEntry:
    path: str
    size: int
    dev: int
    ino: int
    mtime: float


class Cancelled(Exception):
    """Scanning/hashing stops with this error when the `cancel` event is set."""


def _check(cancel) -> None:
    if cancel is not None and cancel.is_set():
        raise Cancelled


# --------------------------------------------------------------------------
# Tarama
# --------------------------------------------------------------------------

def _excluded(name: str, path: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatch(name, p) or fnmatch.fnmatch(path, p) for p in patterns)


def scan(roots: list[str], *, min_size: int, max_size: int | None,
         excludes: list[str], include_hidden: bool, one_fs: bool,
         errors: list[str], cancel=None, step=None) -> list[FileEntry]:
    """Return the regular files under the roots (hard links deduplicated).

    cancel: any object with an is_set() method (e.g. threading.Event); once
            set, Cancelled is raised.
    step:   called periodically as step("scan", files_found, 0).
    """
    seen_inodes: set[tuple[int, int]] = set()
    seen_dirs: set[tuple[int, int]] = set()
    out: list[FileEntry] = []

    for root in roots:
        root = os.path.abspath(os.path.expanduser(root))
        try:
            rst = os.stat(root)
        except OSError as e:
            errors.append(f"{root}: {e.strerror}")
            continue

        if stat.S_ISREG(rst.st_mode):
            stack: list[str] = []
            _add_file(root, rst, out, seen_inodes, min_size, max_size)
        else:
            stack = [root]
        root_dev = rst.st_dev

        while stack:
            _check(cancel)
            if step:
                step("scan", len(out), 0)
            d = stack.pop()
            try:
                dst = os.stat(d)
            except OSError as e:
                errors.append(f"{d}: {e.strerror}")
                continue
            key = (dst.st_dev, dst.st_ino)
            if key in seen_dirs:          # same directory given twice / nested roots
                continue
            seen_dirs.add(key)
            try:
                it = os.scandir(d)
            except OSError as e:
                errors.append(f"{d}: {e.strerror}")
                continue
            with it:
                for ent in it:
                    name = ent.name
                    if not include_hidden and name.startswith("."):
                        continue
                    if excludes and _excluded(name, ent.path, excludes):
                        continue
                    try:
                        if ent.is_symlink():
                            continue
                        st = ent.stat(follow_symlinks=False)
                    except OSError as e:
                        errors.append(f"{ent.path}: {e.strerror}")
                        continue
                    if stat.S_ISDIR(st.st_mode):
                        if one_fs and st.st_dev != root_dev:
                            continue
                        stack.append(ent.path)
                    elif stat.S_ISREG(st.st_mode):
                        _add_file(ent.path, st, out, seen_inodes, min_size, max_size)
                    # sockets, FIFOs, device files etc. are skipped
    return out


def _add_file(path, st, out, seen_inodes, min_size, max_size):
    size = st.st_size
    if size < min_size or (max_size is not None and size > max_size):
        return
    key = (st.st_dev, st.st_ino)
    if key in seen_inodes:
        return
    seen_inodes.add(key)
    out.append(FileEntry(path, size, st.st_dev, st.st_ino, st.st_mtime))


# --------------------------------------------------------------------------
# Hashing
# --------------------------------------------------------------------------

def partial_hash(entry: FileEntry, cancel=None) -> bytes | None:
    _check(cancel)
    try:
        with open(entry.path, "rb") as f:
            h = hashlib.blake2b(digest_size=16)
            h.update(f.read(PARTIAL))
            if entry.size > 2 * PARTIAL:
                f.seek(-PARTIAL, os.SEEK_END)
                h.update(f.read(PARTIAL))
            return h.digest()
    except OSError:
        return None


def full_hash(entry: FileEntry, cancel=None) -> bytes | None:
    _check(cancel)
    try:
        with open(entry.path, "rb") as f:
            h = hashlib.blake2b(digest_size=32)
            total = 0
            while chunk := f.read(CHUNK):
                _check(cancel)
                h.update(chunk)
                total += len(chunk)
            if total != entry.size:   # file changed after the scan
                return None
            return h.digest()
    except OSError:
        return None


def same_content(a: str, b: str, cancel=None) -> bool:
    try:
        with open(a, "rb") as fa, open(b, "rb") as fb:
            while True:
                _check(cancel)
                ca, cb = fa.read(CHUNK), fb.read(CHUNK)
                if ca != cb:
                    return False
                if not ca:
                    return True
    except OSError:
        return False


def _regroup(groups, func, pool, errors, label, step=None):
    """Split each group by the result of func(entry); drop singletons."""
    result = []
    flat = [e for g in groups for e in g]
    digests = pool.map(func, flat)
    by_key: dict[tuple, list[FileEntry]] = defaultdict(list)
    for i, (e, dg) in enumerate(zip(flat, digests), 1):
        if step:
            step(label, i, len(flat))
        if dg is None:
            errors.append(_("{path}: could not be read or changed during the scan ({stage})")
                          .format(path=e.path, stage=label))
            continue
        by_key[(e.size, dg)].append(e)
    for g in by_key.values():
        if len(g) > 1:
            result.append(g)
    return result


def _verify_group(group: list[FileEntry], cancel=None) -> list[list[FileEntry]]:
    """Split a group into subsets that are truly identical, comparing byte by byte."""
    clusters: list[list[FileEntry]] = []
    for e in group:
        for c in clusters:
            if same_content(c[0].path, e.path, cancel):
                c.append(e)
                break
        else:
            clusters.append([e])
    return [c for c in clusters if len(c) > 1]


def find_duplicates(entries: list[FileEntry], *, workers: int, verify: bool,
                    errors: list[str], progress=None, cancel=None,
                    step=None) -> list[list[FileEntry]]:
    """Return the duplicate groups. step(stage, done, total) reports progress;
    stages: "partial", "full", "verify" ("scan" comes from scan())."""
    by_size: dict[int, list[FileEntry]] = defaultdict(list)
    for e in entries:
        by_size[e.size].append(e)
    groups = [g for g in by_size.values() if len(g) > 1]
    if progress:
        progress(_("{files} files scanned, candidates with matching size: {candidates}")
                 .format(files=len(entries), candidates=sum(map(len, groups))))

    with ThreadPoolExecutor(max_workers=workers) as pool:
        # For small files the partial hash is already the full one; keep a single code path.
        groups = _regroup(groups, partial(partial_hash, cancel=cancel), pool,
                          errors, "partial", step)
        if progress:
            progress(_("candidates after partial hash: {candidates}")
                     .format(candidates=sum(map(len, groups))))
        groups = _regroup(groups, partial(full_hash, cancel=cancel), pool,
                          errors, "full", step)
        if progress:
            progress(_("duplicate groups after full hash: {groups}")
                     .format(groups=len(groups)))
        if verify:
            verified = []
            for i, sub in enumerate(pool.map(partial(_verify_group, cancel=cancel),
                                             groups), 1):
                if step:
                    step("verify", i, len(groups))
                verified.extend(sub)
            groups = verified

    for g in groups:
        g.sort(key=lambda e: e.path)
    groups.sort(key=lambda g: (-(g[0].size * (len(g) - 1)), g[0].path))
    return groups


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------

def human(n: int) -> str:
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if n < 1024 or unit == "TiB":
            return f"{n} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return str(n)


def display(path: str) -> str:
    """Show names with invalid UTF-8 bytes (surrogateescape) as \\xNN."""
    return os.fsencode(path).decode("utf-8", "backslashreplace")


def print_text(groups, out=None):
    out = out or sys.stdout
    wasted = 0
    for i, g in enumerate(groups, 1):
        size = g[0].size
        w = size * (len(g) - 1)
        wasted += w
        print(_("[{index}] {count} files × {size}  (wasted: {wasted})")
              .format(index=i, count=len(g), size=human(size), wasted=human(w)), file=out)
        for e in g:
            print(f"    {display(e.path)}", file=out)
        print(file=out)
    nfiles = sum(len(g) for g in groups)
    print(_("Total — groups: {groups}, files: {files}, reclaimable space: {space}")
          .format(groups=len(groups), files=nfiles, space=human(wasted)), file=out)


def print_json(groups, out=None):
    out = out or sys.stdout
    data = [{"size": g[0].size,
             "count": len(g),
             "wasted": g[0].size * (len(g) - 1),
             "files": [display(e.path) for e in g]} for g in groups]
    json.dump(data, out, ensure_ascii=False, indent=2)
    out.write("\n")


def print_null(groups, out=None):
    """For scripts: every path ends with NUL, every group with a double NUL.

    Paths are written as raw bytes so that non-UTF-8 names reach tools like
    `xargs -0` unchanged.
    """
    out = out or sys.stdout
    buf = getattr(out, "buffer", None)
    if buf is None:                    # e.g. StringIO in tests
        for g in groups:
            for e in g:
                out.write(e.path + "\0")
            out.write("\0")
        return
    out.flush()
    for g in groups:
        for e in g:
            buf.write(os.fsencode(e.path) + b"\0")
        buf.write(b"\0")
    buf.flush()


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------

def parse_size(text: str) -> int:
    s = text.strip().upper().removesuffix("B").removesuffix("I")
    mult = {"K": 1024, "M": 1024**2, "G": 1024**3, "T": 1024**4}
    try:
        if s and s[-1] in mult:
            n = int(float(s[:-1]) * mult[s[-1]])
        else:
            n = int(s)
    except (ValueError, OverflowError):
        raise argparse.ArgumentTypeError(_("invalid size: {text}").format(text=repr(text))) from None
    if n < 0:
        raise argparse.ArgumentTypeError(
            _("size cannot be negative: {text}").format(text=repr(text)))
    return n


def normalize_exclude(pattern: str) -> str:
    """Strip a trailing '/'; turn patterns that contain a path into absolute paths."""
    p = pattern.rstrip("/") or "/"
    if "/" in p and not p.startswith(("*", "?", "[")):
        p = os.path.abspath(os.path.expanduser(p))
    return p


class _Formatter(argparse.HelpFormatter):
    def add_usage(self, usage, actions, groups, prefix=None):
        super().add_usage(usage, actions, groups, _("usage: ") if prefix is None else prefix)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="dupleecat-find", add_help=False, formatter_class=_Formatter,
        description=_("Dupleecat Find: lists files with identical content in the home "
                      "directory (or in the given directories)."))
    p._positionals.title = _("positional arguments")
    p._optionals.title = _("options")
    p.add_argument("-h", "--help", action="help", help=_("show this help message and exit"))
    p.add_argument("-v", "--version", action="version", version=f"%(prog)s {__version__}",
                   help=_("show the version number and exit"))
    p.add_argument("paths", nargs="*", default=["~"],
                   help=_("directories to scan (default: ~)"))
    p.add_argument("--min-size", type=parse_size, default=None, metavar=_("SIZE"),
                   help=_("skip files smaller than this (e.g. 1K, 10M; default: 1, "
                          "0 with --include-empty)"))
    p.add_argument("--max-size", type=parse_size, default=None, metavar=_("SIZE"),
                   help=_("skip files larger than this"))
    p.add_argument("--include-empty", action="store_true",
                   help=_("also include empty (0-byte) files"))
    p.add_argument("--no-hidden", action="store_true",
                   help=_("skip files and directories starting with '.'"))
    p.add_argument("-x", "--exclude", action="append", default=[], metavar=_("PATTERN"),
                   help=_("exclude glob patterns matching the name or the full path "
                          "(repeatable), e.g. -x .cache -x node_modules -x '*.pyc'"))
    p.add_argument("--one-file-system", action="store_true",
                   help=_("do not cross into other file systems (mount points)"))
    p.add_argument("--verify", action="store_true",
                   help=_("compare byte by byte after the hashes match"))
    p.add_argument("-j", "--jobs", type=int, default=min(8, (os.cpu_count() or 2)),
                   help=_("number of parallel read threads"))
    fmt = p.add_mutually_exclusive_group()
    fmt.add_argument("--json", action="store_true", help=_("JSON output"))
    fmt.add_argument("-0", "--null", action="store_true",
                     help=_("NUL-separated output (double NUL between groups)"))
    p.add_argument("-q", "--quiet", action="store_true",
                   help=_("hide progress and read-error messages (exit code is still 1)"))
    return p


def main(argv: list[str] | None = None) -> int:
    set_language(detect_language())
    args = build_parser().parse_args(argv)
    if args.jobs < 1:
        print("dupleecat-find: " + _("--jobs must be at least 1"), file=sys.stderr)
        return 2
    min_size = args.min_size if args.min_size is not None else 0
    if not args.include_empty:
        min_size = max(1, min_size)
    excludes = [normalize_exclude(x) for x in args.exclude]
    errors: list[str] = []
    rc = 0
    for root in args.paths:            # a missing root is always reported (even with -q)
        if not os.path.exists(os.path.expanduser(root)):
            print("dupleecat-find: " + _("{root}: no such file or directory").format(root=root),
                  file=sys.stderr)
            rc = 1
    roots = [r for r in args.paths if os.path.exists(os.path.expanduser(r))]
    progress = None if args.quiet else (lambda m: print(f"» {m}", file=sys.stderr))

    try:
        entries = scan(roots, min_size=min_size, max_size=args.max_size,
                       excludes=excludes, include_hidden=not args.no_hidden,
                       one_fs=args.one_file_system, errors=errors)
        groups = find_duplicates(entries, workers=args.jobs, verify=args.verify,
                                 errors=errors, progress=progress)
    except KeyboardInterrupt:
        print("\ndupleecat-find: " + _("interrupted"), file=sys.stderr)
        return 130

    if args.json:
        print_json(groups)
    elif args.null:
        print_null(groups)
    else:
        print_text(groups)

    if errors and not args.quiet:
        print("» " + _("{count} items could not be read (permission/access error):")
              .format(count=len(errors)), file=sys.stderr)
        for msg in errors[:20]:
            print(f"  {msg}", file=sys.stderr)
        if len(errors) > 20:
            print("  " + _("… and {count} more").format(count=len(errors) - 20), file=sys.stderr)
    return 1 if errors else rc


if __name__ == "__main__":
    try:
        code = main()
        sys.stdout.flush()             # if the pipe was closed, catch the error here
        sys.exit(code)
    except BrokenPipeError:            # e.g. `dupleecat-find | head`
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        sys.exit(1)
