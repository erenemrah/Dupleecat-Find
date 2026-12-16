# Dupleecat Find

Dupleecat Find finds files whose contents are byte-for-byte identical and lists
them in groups, with the largest reclaimable space first. By default it scans
your home directory (`$HOME`).

It is available as a command-line tool (`dupleecat-find`) and as a Qt graphical
interface (`dupleecat-find-gui`). Both use the same engine and only the Python
standard library; the GUI additionally needs PySide6.

![Dupleecat Find GUI](docs/gui.png)

---

## Contents

- [How it works](#how-it-works)
- [Installation](#installation)
- [Command line](#command-line)
- [Graphical interface](#graphical-interface)
- [Exit codes](#exit-codes)
- [Languages](#languages)
- [Notes and limitations](#notes-and-limitations)

---

## How it works

Each stage only narrows the candidates from the previous one, so the expensive
reads happen last:

1. **Scan.** The directory tree is walked. Only regular files are considered;
   symbolic links are never followed. Hard links to the same file count as one
   file, because they take no extra disk space.
2. **Size.** Files are grouped by size; files with a unique size are dropped.
3. **Partial hash.** The first and last 64 KiB of each remaining file are hashed (BLAKE2b).
4. **Full hash.** Files whose partial hashes match get a full BLAKE2b hash.
5. **Verify (optional, `--verify`).** Files in the same group are compared byte by byte.

Files that cannot be read do not stop the run; they are reported at the end.

---

## Installation

### Packages

Packages are built with the scripts in `packaging/`. Each distribution gets
two packages:

| Package | Contents | Needs |
|---|---|---|
| `dupleecat-find` | command-line tool | `python3` |
| `dupleecat-find-gui` | graphical interface, menu entry, icons | `dupleecat-find`, PySide6 |

```bash
packaging/build-rpm.sh     # Fedora (podman or docker)  -> dist/*.rpm
packaging/build-deb.sh     # Debian (podman or docker)  -> dist/*.deb
packaging/build-arch.sh    # Arch (host makepkg, or a container) -> dist/*.pkg.tar.zst
```

### Running from the source tree

The command-line tool needs nothing but Python 3:

```bash
./dupleecat_find.py --version
```

For the graphical interface, create a virtual environment with PySide6 once:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-gui.txt
./dupleecat-find-gui
```

To add a menu entry for the current user (writes only under `~/.local`):

```bash
./install-desktop.sh              # install
./install-desktop.sh --uninstall  # remove
```

---

## Command line

```
dupleecat-find [options] [PATH ...]
```

If no `PATH` is given, the home directory is scanned. Progress and error
messages go to standard error; results go to standard output, so the output
can be redirected or piped safely.

### Options

| Option | Meaning |
|---|---|
| `PATH ...` | Directories (or single files) to scan. Default: `~` |
| `--min-size SIZE` | Skip files smaller than `SIZE`. Default: 1 byte (0 with `--include-empty`) |
| `--max-size SIZE` | Skip files larger than `SIZE` |
| `--include-empty` | Also include empty (0-byte) files. They are skipped by default |
| `--no-hidden` | Skip files and directories whose name starts with `.` |
| `-x PATTERN`, `--exclude PATTERN` | Exclude entries matching a glob pattern. Matched against the name or the full path. Repeatable |
| `--one-file-system` | Do not descend into other file systems (mount points) |
| `--verify` | Compare candidates byte by byte after the hashes match (slower, bulletproof) |
| `-j N`, `--jobs N` | Number of parallel read threads (default: up to 8) |
| `--json` | Print the result as JSON |
| `-0`, `--null` | Print NUL-separated paths (for `xargs -0`). Groups are separated by a double NUL |
| `-q`, `--quiet` | Hide progress and read-error messages. The exit code is still 1 if something was unreadable |
| `-v`, `--version` | Print the version and exit |
| `-h`, `--help` | Show the help text and exit |

`SIZE` accepts a number with an optional unit: `K`, `M`, `G`, `T` (powers of
1024), optionally followed by `B` or `iB`. Examples: `500`, `1K`, `10M`,
`1.5G`, `2MiB`.

### Examples

Scan your home directory with the default settings:

```bash
dupleecat-find
```

Scan two folders, ignore caches and `node_modules`, and skip files under 1 MiB:

```bash
dupleecat-find ~/Pictures /mnt/backup -x .cache -x node_modules --min-size 1M
```

Exclude by pattern. A pattern without a slash matches a name anywhere in the
tree; a pattern with a slash is an absolute or home-relative path:

```bash
dupleecat-find ~/projects -x '*.pyc' -x '*.o' -x ~/projects/vendor
```

Only consider very large files, and do not leave the current file system:

```bash
dupleecat-find /data --min-size 500M --one-file-system
```

Confirm matches byte by byte before reporting them:

```bash
dupleecat-find ~/Downloads --verify
```

Include empty files and skip hidden entries:

```bash
dupleecat-find ~/tmp --include-empty --no-hidden
```

Print the groups as JSON and process them with `jq`:

```bash
dupleecat-find ~/Documents --json | jq '.[] | {wasted, files}'
```

Print the groups as text, saved to a file (the progress lines go to the terminal):

```bash
dupleecat-find ~/Photos > duplicates.txt
```

Pass every duplicate path to another tool. NUL-separated output is safe even
when names contain spaces or newlines. Paths are separated by NUL and groups by
a double NUL, so the empty entries between groups are harmless. This example
only prints the paths:

```bash
dupleecat-find -q -0 ~/Downloads | xargs -0 -n 1 echo
```

Run silently in a script and check the result:

```bash
if dupleecat-find -q ~/Pictures > /dev/null; then
    echo "scan completed without unreadable files"
else
    echo "some files could not be read, or a path was missing"
fi
```

Show the version:

```bash
dupleecat-find -v
dupleecat-find --version
```

### Reading the text output

```
[1] 3 files × 2.9 MiB  (wasted: 5.7 MiB)
    /home/me/Photos/2024/holiday_copy.jpg
    /home/me/Photos/backup/holiday.jpg
    /home/me/Photos/holiday.jpg

Total — groups: 1, files: 3, reclaimable space: 5.7 MiB
```

- Each group lists identical files. `wasted` is the space you would free by
  keeping only one copy of the group.
- Groups are sorted by wasted space, largest first.
- Paths that are not valid UTF-8 are shown with `\xNN` escapes; use `--null`
  to get the exact bytes.

---

## Graphical interface

Start it with `dupleecat-find-gui` (or from your application menu after
installing the package).

![Dupleecat Find GUI with scan results](docs/gui.png)

### Layout

- **Folders (top left):** the directories to scan. Use **Add…** to choose a
  folder, **Home folder** to add `~`, and **Remove** (or the Delete key) to
  drop selected entries.
- **Options (bottom left):** the same settings as the command line.
  - *Minimum size / Maximum size:* size limits, in the same format as `--min-size`.
  - *Exclude:* one glob pattern per line.
  - *Scan hidden files/folders*, *Include empty files*, *Don't cross into other
    file systems*, *Verify byte by byte*: the matching command-line options.
  - *Exclude the trash:* on by default. Trash folders are not scanned.
  - *Threads:* number of parallel read threads.
- **Start Scan / Stop (bottom left):** `F5` starts a scan, `Esc` stops it.
- **Results (right):** duplicate groups. Each group header shows the number of
  files and the wasted space. Tick the checkbox of a file to mark it for removal.
- **Search box (top right):** shows only groups with a path containing the text.
- **Auto-select:** marks copies automatically, keeping one per group: the
  oldest, the newest, the shortest path, or the alphabetically first. Ticks
  made by hand can be cleared with **Clear selection**.
- **Move Selected to Trash:** moves ticked files to the trash (`Delete` key
  while the list has focus).
- **Export…:** saves the results as JSON or as plain text.
- **Errors (N):** opens the list of files that could not be read.
- **Summary line (bottom of results):** totals, reclaimable space and the current selection.
- **Status bar (bottom):** the current stage (scanning, partial hash, full hash,
  verify), a progress bar, and the program version at the bottom right.

### Working with results

- Double-click a file, or use the right-click menu, to open it, open its
  folder, or copy its path.
- The right-click menu can also mark or unmark every copy inside a folder and
  its subfolders. Useful for "remove everything from the old backup folder".
- Clicking the checkbox column ticks a file; `Space` toggles the selected rows.

### Safety rules for trashing

The GUI never deletes files permanently. It moves them to the trash, and it
refuses to do so unless these rules hold:

- A group can never lose all of its copies. If every file in a group is
  ticked, you get a warning and nothing is moved.
- Each file must still match the scan (size, modification time and inode).
  Files that changed since the scan are skipped.
- Each group must keep at least one copy that is outside the trash.
- Auto-select never picks a copy inside the trash as the one to keep.

If something is skipped, the **Errors** button shows why.

---

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Completed; no problems |
| `1` | A path does not exist, or a file could not be read (also with `-q`) |
| `2` | Usage error (bad option or size) |
| `130` | Interrupted with Ctrl-C |

---

## Languages

The interface and command-line messages follow your system language. Supported
languages: English (default), Turkish, German, French and Spanish. Any other
language is shown in English.

The language is chosen from, in order:

1. the `DUPLEECAT_LANG` environment variable (e.g. `DUPLEECAT_LANG=de dupleecat-find`);
2. `LC_ALL`, `LC_MESSAGES` or `LANG` (`C` and `POSIX` mean English);
3. `LANGUAGE`, which takes precedence over the locale's language when set.

The GUI also falls back to the Qt language list when no locale variable is set.

---

## Notes and limitations

- Symbolic links are never followed, and hard links are not reported as duplicates.
- Only regular files are compared. Sockets, FIFOs and device files are skipped.
- Duplicates are determined by content. Names, dates and permissions are not
  considered; use `--verify` if you want the byte-by-byte check on every match.
- Settings in the GUI are saved between runs under `~/.config/dupleecat-find/`.
- Non-UTF-8 file names work, but the GUI cannot open them with Qt; use the
  command line for those.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
