#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Qt (PySide6) interface for Dupleecat Find.

Run:  .venv/bin/python gui.py
The scan engine is dupleecat_find.py; this file only contains the interface.
Text is English in the source and translated via dupleecat_i18n.
"""

from __future__ import annotations

import glob
import json
import os
import sys
import threading
import time
from datetime import datetime

from PySide6.QtCore import QObject, QSettings, Qt, QThread, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import (QAction, QDesktopServices, QFont, QGuiApplication, QIcon,
                           QKeySequence)
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QDialog, QDialogButtonBox,
    QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QListWidget, QMainWindow, QMenu, QMessageBox, QPlainTextEdit,
    QProgressBar, QPushButton, QSpinBox, QSplitter, QToolButton, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

import dupleecat_find as core
from dupleecat_i18n import _, detect_language, set_language

APP = "dupleecat-find"                      # QSettings, application name, icon name
TITLE = "Dupleecat Find"                    # user-visible name
ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")
ROLE_INDEX = Qt.ItemDataRole.UserRole          # file row → index into self._files

def stage_label(stage: str) -> str:
    return {
        "scan": _("Scanning folders"),
        "partial": _("Computing partial hash"),
        "full": _("Computing full hash"),
        "verify": _("Verifying byte by byte"),
    }.get(stage, stage)


def qt_path(path: str) -> str | None:
    """A path that can be handed to Qt; None for non-UTF-8 (surrogate-containing) names."""
    try:
        path.encode("utf-8")
        return path
    except UnicodeEncodeError:
        return None


def _xdg_trash_dir() -> str:
    xdg = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(xdg, "Trash")


def in_trash(path: str) -> bool:
    """Is the path inside a trash directory? (~/.local/share/Trash, .Trash, .Trash-UID)"""
    parts = path.split(os.sep)
    if any(p == ".Trash" or p.startswith(".Trash-") for p in parts):
        return True
    return path.startswith(_xdg_trash_dir() + os.sep)


def trash_excludes() -> list[str]:
    """`excludes` patterns that keep trash directories out of the scan.

    The engine matches these patterns against the name or the full path with
    fnmatch; special characters (`[`, `*`, `?`) in the full path are escaped.
    """
    return [".Trash", ".Trash-*", glob.escape(_xdg_trash_dir())]


def fmt_mtime(ts: float) -> str:
    try:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")
    except (ValueError, OverflowError, OSError):
        return "?"


# --------------------------------------------------------------------------
# Background worker
# --------------------------------------------------------------------------

class ScanWorker(QObject):
    progress = Signal(str, int, int)            # stage, done, total
    finished = Signal(object, object)           # groups, errors
    cancelled = Signal()
    failed = Signal(str)

    def __init__(self, opts: dict):
        super().__init__()
        self.opts = opts
        self.cancel = threading.Event()
        self._last = 0.0

    def _step(self, stage: str, done: int, total: int) -> None:
        now = time.monotonic()
        if now - self._last >= 0.1 or (total and done == total):
            self._last = now
            self.progress.emit(stage, done, total)

    @Slot()
    def run(self) -> None:
        o = self.opts
        errors: list[str] = []
        try:
            entries = core.scan(o["roots"], min_size=o["min_size"], max_size=o["max_size"],
                                excludes=o["excludes"], include_hidden=o["include_hidden"],
                                one_fs=o["one_fs"], errors=errors,
                                cancel=self.cancel, step=self._step)
            groups = core.find_duplicates(entries, workers=o["jobs"], verify=o["verify"],
                                          errors=errors, cancel=self.cancel, step=self._step)
        except core.Cancelled:
            self.cancelled.emit()
        except Exception as e:                  # an unexpected error must not take the UI down
            self.failed.emit(f"{type(e).__name__}: {e}")
        else:
            self.finished.emit(groups, errors)


# --------------------------------------------------------------------------
# Main window
# --------------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{TITLE} {core.__version__} — {_('Duplicate File Finder')}")
        self.settings = QSettings(APP, APP)
        self._thread: QThread | None = None
        self._worker: ScanWorker | None = None
        self._files: list[core.FileEntry] = []
        self._errors: list[str] = []
        self._updating = False
        self._close_pending = False
        self._search: list[str] = []            # parallel to _files, lower-case display path
        self._sel_count = 0
        self._sel_size = 0
        self._filter_timer = QTimer(self)
        self._filter_timer.setSingleShot(True)
        self._filter_timer.setInterval(200)
        self._filter_timer.timeout.connect(lambda: self._apply_filter(self.filter.text()))

        self._build_ui()
        self._load_settings()
        self._set_running(False)
        self._recount()

    # ---------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        # --- left panel: scan settings
        self.roots = QListWidget()
        self.roots.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.roots.setToolTip(_("Folders to scan"))
        add_btn = QPushButton(_("Add…"))
        add_btn.clicked.connect(self._add_root)
        del_btn = QPushButton(_("Remove"))
        del_btn.clicked.connect(self._remove_roots)
        home_btn = QPushButton(_("Home folder"))
        home_btn.clicked.connect(lambda: self._add_root_path(os.path.expanduser("~")))
        rb = QHBoxLayout()
        for b in (add_btn, del_btn, home_btn):
            rb.addWidget(b)
        roots_box = QGroupBox(_("Folders"))
        rl = QVBoxLayout(roots_box)
        rl.addWidget(self.roots)
        rl.addLayout(rb)

        self.min_size = QLineEdit()
        self.min_size.setPlaceholderText(_("e.g. 1K, 10M (empty = 1 byte)"))
        self.max_size = QLineEdit()
        self.max_size.setPlaceholderText(_("empty = unlimited"))
        self.excludes = QPlainTextEdit()
        self.excludes.setPlaceholderText(_("One pattern per line:\n.cache\nnode_modules\n*.pyc"))
        self.excludes.setFixedHeight(90)
        self.include_hidden = QCheckBox(_("Scan hidden files/folders"))
        self.exclude_trash = QCheckBox(_("Exclude the trash"))
        self.exclude_trash.setToolTip(
            _("Trash folders (~/.local/share/Trash, .Trash-UID) are not scanned"))
        self.include_empty = QCheckBox(_("Include empty files"))
        self.one_fs = QCheckBox(_("Don't cross into other file systems"))
        self.verify = QCheckBox(_("Verify byte by byte (slower)"))
        self.jobs = QSpinBox()
        self.jobs.setRange(1, 64)
        self.jobs.setValue(min(8, os.cpu_count() or 2))

        opt_box = QGroupBox(_("Options"))
        form = QFormLayout(opt_box)
        form.addRow(_("Minimum size:"), self.min_size)
        form.addRow(_("Maximum size:"), self.max_size)
        form.addRow(_("Exclude:"), self.excludes)
        form.addRow(self.include_hidden)
        form.addRow(self.exclude_trash)
        form.addRow(self.include_empty)
        form.addRow(self.one_fs)
        form.addRow(self.verify)
        form.addRow(_("Threads:"), self.jobs)

        self.scan_btn = QPushButton(_("Start Scan"))
        self.scan_btn.setDefault(True)
        self.scan_btn.setMinimumHeight(36)
        self.scan_btn.clicked.connect(self._start_scan)
        self.stop_btn = QPushButton(_("Stop"))
        self.stop_btn.clicked.connect(self._stop_scan)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.addWidget(roots_box, 1)
        ll.addWidget(opt_box)
        ll.addWidget(self.scan_btn)
        ll.addWidget(self.stop_btn)

        # --- right panel: results
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(_("Search in results (within path)…"))
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(lambda _t: self._filter_timer.start())

        auto_btn = QToolButton()
        auto_btn.setText(_("Auto-select"))
        auto_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        auto_menu = QMenu(auto_btn)
        for label, key in ((_("Keep the oldest in each group"), "oldest"),
                           (_("Keep the newest in each group"), "newest"),
                           (_("Keep the shortest path in each group"), "shortest"),
                           (_("Keep the alphabetically first in each group"), "first")):
            auto_menu.addAction(label, lambda k=key: self._auto_select(k))
        auto_menu.addSeparator()
        auto_menu.addAction(_("Clear selection"), self._clear_checks)
        auto_btn.setMenu(auto_menu)

        self.trash_btn = QPushButton(_("Move Selected to Trash"))
        self.trash_btn.clicked.connect(self._trash_checked)
        self.export_btn = QPushButton(_("Export…"))
        self.export_btn.clicked.connect(self._export)
        self.errors_btn = QPushButton(_("Errors ({count})").format(count=0))
        self.errors_btn.clicked.connect(self._show_errors)

        top = QHBoxLayout()
        top.addWidget(self.filter, 1)
        top.addWidget(auto_btn)
        top.addWidget(self.trash_btn)
        top.addWidget(self.export_btn)
        top.addWidget(self.errors_btn)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([_("File"), _("Folder"), _("Size"), _("Modified")])
        self.tree.setUniformRowHeights(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)
        self.tree.itemChanged.connect(self._item_changed)
        self.tree.itemDoubleClicked.connect(self._open_item)
        h = self.tree.header()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        h.setStretchLastSection(False)
        self.tree.setColumnWidth(0, 300)

        self.summary = QLabel()
        right = QWidget()
        rl2 = QVBoxLayout(right)
        rl2.addLayout(top)
        rl2.addWidget(self.tree, 1)
        rl2.addWidget(self.summary)

        self.splitter = QSplitter()
        self.splitter.addWidget(left)
        self.splitter.addWidget(right)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([320, 900])
        self.setCentralWidget(self.splitter)

        # --- status bar
        self.status = QLabel(_("Ready"))
        self.bar = QProgressBar()
        self.bar.setMaximumWidth(260)
        self.bar.setVisible(False)
        self.statusBar().addWidget(self.status, 1)
        self.statusBar().addPermanentWidget(self.bar)
        # Version label at the bottom right; it sits next to the progress bar.
        self.version_label = QLabel(f"v{core.__version__}")
        self.version_label.setEnabled(False)            # dimmed, like secondary text
        self.statusBar().addPermanentWidget(self.version_label)

        # --- shortcuts
        for seq, slot in ((QKeySequence("F5"), self._start_scan),
                          (QKeySequence(Qt.Key.Key_Escape), self._stop_scan),
                          (QKeySequence(QKeySequence.StandardKey.Find), self.filter.setFocus)):
            act = QAction(self)
            act.setShortcut(seq)
            act.triggered.connect(slot)
            self.addAction(act)
        # Delete only works while the relevant widget has focus.
        for widget, slot in ((self.tree, self._trash_checked), (self.roots, self._remove_roots)):
            act = QAction(widget)
            act.setShortcut(QKeySequence(QKeySequence.StandardKey.Delete))
            act.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
            act.triggered.connect(slot)
            widget.addAction(act)
        sp = QAction(self)                      # space: toggle the checkboxes of the selected rows
        sp.setShortcut(QKeySequence(Qt.Key.Key_Space))
        sp.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        sp.triggered.connect(self._toggle_selected)
        self.tree.addAction(sp)

    # ---------------------------------------------------------- settings
    def _load_settings(self) -> None:
        s = self.settings
        roots = s.value("roots", [os.path.expanduser("~")], type=list)
        for r in roots or [os.path.expanduser("~")]:
            self._add_root_path(r)
        self.min_size.setText(s.value("min_size", "", type=str))
        self.max_size.setText(s.value("max_size", "", type=str))
        self.excludes.setPlainText(s.value("excludes", ".cache", type=str))
        self.include_hidden.setChecked(s.value("include_hidden", True, type=bool))
        self.exclude_trash.setChecked(s.value("exclude_trash", True, type=bool))
        self.include_empty.setChecked(s.value("include_empty", False, type=bool))
        self.one_fs.setChecked(s.value("one_fs", False, type=bool))
        self.verify.setChecked(s.value("verify", False, type=bool))
        self.jobs.setValue(s.value("jobs", self.jobs.value(), type=int))
        geo = s.value("geometry")
        if geo is not None:
            self.restoreGeometry(geo)
        else:
            self.resize(1280, 780)

    def _save_settings(self) -> None:
        s = self.settings
        s.setValue("roots", self._roots())
        s.setValue("min_size", self.min_size.text())
        s.setValue("max_size", self.max_size.text())
        s.setValue("excludes", self.excludes.toPlainText())
        s.setValue("include_hidden", self.include_hidden.isChecked())
        s.setValue("exclude_trash", self.exclude_trash.isChecked())
        s.setValue("include_empty", self.include_empty.isChecked())
        s.setValue("one_fs", self.one_fs.isChecked())
        s.setValue("verify", self.verify.isChecked())
        s.setValue("jobs", self.jobs.value())
        s.setValue("geometry", self.saveGeometry())

    def closeEvent(self, event) -> None:
        if self._thread is not None:
            # Destroying a running QThread crashes the process: stop first, close when done.
            self._close_pending = True
            self._stop_scan()
            event.ignore()
            return
        self._save_settings()
        super().closeEvent(event)

    # ------------------------------------------------------- folders
    def _roots(self) -> list[str]:
        return [self.roots.item(i).text() for i in range(self.roots.count())]

    def _add_root_path(self, path: str) -> None:
        path = os.path.abspath(os.path.expanduser(path))
        if path not in self._roots():
            self.roots.addItem(path)

    def _add_root(self) -> None:
        d = QFileDialog.getExistingDirectory(self, _("Select folder to scan"),
                                             os.path.expanduser("~"))
        if d:
            self._add_root_path(d)

    def _remove_roots(self) -> None:
        for it in self.roots.selectedItems():
            self.roots.takeItem(self.roots.row(it))

    # --------------------------------------------------------- scan
    def _collect_opts(self) -> dict | None:
        roots = self._roots()
        if not roots:
            QMessageBox.warning(self, TITLE, _("Add at least one folder."))
            return None
        missing = [r for r in roots if not os.path.isdir(r) and not os.path.isfile(r)]
        if missing:
            QMessageBox.warning(self, TITLE, _("Folders not found:\n{paths}").format(paths="\n".join(missing)))
            return None
        try:
            mn = core.parse_size(self.min_size.text()) if self.min_size.text().strip() else None
            mx = core.parse_size(self.max_size.text()) if self.max_size.text().strip() else None
        except Exception as e:
            QMessageBox.warning(self, TITLE, str(e))
            return None
        min_size = mn if mn is not None else 0
        if not self.include_empty.isChecked():
            min_size = max(1, min_size)
        if mx is not None and mx < min_size:
            QMessageBox.warning(self, TITLE, _("The maximum size cannot be smaller than the minimum size."))
            return None
        excludes = [core.normalize_exclude(x.strip())
                    for x in self.excludes.toPlainText().splitlines() if x.strip()]
        if self.exclude_trash.isChecked():
            excludes += trash_excludes()
        return dict(roots=roots, min_size=min_size, max_size=mx, excludes=excludes,
                    include_hidden=self.include_hidden.isChecked(),
                    one_fs=self.one_fs.isChecked(), verify=self.verify.isChecked(),
                    jobs=self.jobs.value())

    def _start_scan(self) -> None:
        if self._thread is not None:
            return
        opts = self._collect_opts()
        if opts is None:
            return
        self._save_settings()
        self.tree.clear()
        self._files = []
        self._search = []
        self._errors = []
        self._recount()

        self._thread = QThread(self)
        self._worker = ScanWorker(opts)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_finished)
        self._worker.cancelled.connect(self._on_cancelled)
        self._worker.failed.connect(self._on_failed)
        for sig in (self._worker.finished, self._worker.cancelled, self._worker.failed):
            sig.connect(self._thread.quit)
        self._thread.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._cleanup_thread)
        self._t0 = time.monotonic()
        self._set_running(True)
        self.status.setText(_("Starting scan…"))
        self._thread.start()

    def _stop_scan(self) -> None:
        if self._worker:
            self._worker.cancel.set()
            self.status.setText(_("Stopping…"))
            self.stop_btn.setEnabled(False)

    def _cleanup_thread(self) -> None:
        if self._thread:
            self._thread.deleteLater()
        self._worker = None
        self._thread = None
        self._set_running(False)
        self._update_summary()
        if self._close_pending:
            self.close()

    def _set_running(self, running: bool) -> None:
        self.scan_btn.setEnabled(not running)
        self.stop_btn.setEnabled(running)
        self.bar.setVisible(running)
        if running:
            self.trash_btn.setEnabled(False)
            self.export_btn.setEnabled(False)

    @Slot(str, int, int)
    def _on_progress(self, stage: str, done: int, total: int) -> None:
        label = stage_label(stage)
        if total:
            self.bar.setRange(0, total)
            self.bar.setValue(done)
            self.status.setText(_("{label}: {done}/{total}")
                                .format(label=label, done=done, total=total))
        else:
            self.bar.setRange(0, 0)             # indeterminate progress
            self.status.setText(_("{label}: {done} files found").format(label=label, done=done))

    @Slot(object, object)
    def _on_finished(self, groups, errors) -> None:
        self._errors = list(errors)
        secs = time.monotonic() - self._t0
        self.status.setText(_("Listing results ({count} files)…")
                           .format(count=sum(map(len, groups))))
        QApplication.processEvents()
        try:
            self._populate(groups)
        except Exception as e:
            self._on_failed(_("Could not display results: {error}")
                            .format(error=f"{type(e).__name__}: {e}"))
            return
        self.status.setText(_("Done ({secs:.1f} s)").format(secs=secs))

    @Slot()
    def _on_cancelled(self) -> None:
        self.status.setText(_("Scan stopped"))

    @Slot(str)
    def _on_failed(self, msg: str) -> None:
        self.status.setText(_("Error"))
        QMessageBox.critical(self, TITLE, _("Scan failed:\n{error}").format(error=msg))

    # -------------------------------------------------------- results
    def _populate(self, groups) -> None:
        self._updating = True
        self.tree.setUpdatesEnabled(False)
        try:
            self._fill_tree(groups)
        finally:
            self.tree.setUpdatesEnabled(True)
            self._updating = False
        self._apply_filter(self.filter.text())
        self._recount()

    def _fill_tree(self, groups) -> None:
        bold = QFont(self.tree.font())
        bold.setBold(True)
        items = []
        for gi, g in enumerate(groups, 1):
            size = g[0].size
            gitem = QTreeWidgetItem(["", "", core.human(size), ""])
            self._set_group_header(gitem, gi, len(g), size)
            gitem.setFlags(Qt.ItemFlag.ItemIsEnabled)
            for c in range(4):
                gitem.setFont(c, bold)
            gitem.setTextAlignment(2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            for e in g:
                idx = len(self._files)
                self._files.append(e)
                shown = core.display(e.path)
                self._search.append(shown.lower())
                folder, name = os.path.split(shown)
                child = QTreeWidgetItem([
                    name, folder, core.human(e.size),
                    fmt_mtime(e.mtime)])
                child.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                               | Qt.ItemFlag.ItemIsUserCheckable)
                child.setCheckState(0, Qt.CheckState.Unchecked)
                child.setData(0, ROLE_INDEX, idx)
                child.setToolTip(0, shown)
                child.setToolTip(1, shown)
                child.setTextAlignment(2, Qt.AlignmentFlag.AlignRight
                                       | Qt.AlignmentFlag.AlignVCenter)
                gitem.addChild(child)
            items.append(gitem)
        self.tree.addTopLevelItems(items)
        self.tree.expandAll()

    @staticmethod
    def _set_group_header(gitem, number: int, count: int, size: int) -> None:
        gitem.setText(0, _("Group {number} — files: {count}").format(number=number, count=count))
        gitem.setText(1, _("wasted: {size}").format(size=core.human(size * (count - 1))))

    def _groups(self):
        for i in range(self.tree.topLevelItemCount()):
            yield self.tree.topLevelItem(i)

    @staticmethod
    def _children(gitem):
        return [gitem.child(j) for j in range(gitem.childCount())]

    def _entry(self, item) -> core.FileEntry | None:
        idx = item.data(0, ROLE_INDEX)
        return None if idx is None else self._files[idx]

    def _checked(self):
        """(group, checked children) pairs."""
        for g in self._groups():
            ch = [c for c in self._children(g) if c.checkState(0) == Qt.CheckState.Checked]
            if ch:
                yield g, ch

    def _recount(self) -> None:
        """Recompute the totals from the tree (after bulk operations)."""
        self._ngroups = self.tree.topLevelItemCount()
        self._nfiles = self._wasted = 0
        for g in self._groups():
            kids = self._children(g)
            self._nfiles += len(kids)
            if kids:
                self._wasted += self._entry(kids[0]).size * (len(kids) - 1)
        sel = [c for _, ch in self._checked() for c in ch]
        self._sel_count = len(sel)
        self._sel_size = sum(self._entry(c).size for c in sel)
        self._update_summary()

    def _update_summary(self) -> None:
        ngroups, nfiles, wasted = self._ngroups, self._nfiles, self._wasted
        sel, sel_size = self._sel_count, self._sel_size
        self.summary.setText(_(
            "Groups: <b>{groups}</b> · Files: <b>{files}</b> · Reclaimable: <b>{space}</b> · "
            "Selected: <b>{selected}</b> ({selected_size})").format(
                groups=ngroups, files=nfiles, space=core.human(wasted),
                selected=sel, selected_size=core.human(sel_size)))
        hidden = sum(1 for g in self._groups() if g.isHidden()) if self.filter.text() else 0
        if hidden:
            self.summary.setText(
                self.summary.text()
                + _(" · groups hidden by the filter: {count}").format(count=hidden))
        self.errors_btn.setText(_("Errors ({count})").format(count=len(self._errors)))
        self.errors_btn.setEnabled(bool(self._errors))
        self.trash_btn.setEnabled(sel > 0 and self._thread is None)
        self.export_btn.setEnabled(ngroups > 0 and self._thread is None)

    def _item_changed(self, item, column) -> None:
        if self._updating or column != 0:
            return
        e = self._entry(item)
        if e is None:
            return
        sign = 1 if item.checkState(0) == Qt.CheckState.Checked else -1
        self._sel_count += sign
        self._sel_size += sign * e.size
        self._update_summary()

    def _apply_filter(self, text: str) -> None:
        text = text.strip().lower()
        for g in self._groups():
            any_match = False
            for c in self._children(g):
                if not text or text in self._search[c.data(0, ROLE_INDEX)]:
                    any_match = True
                    break
            g.setHidden(not any_match)
        self._update_summary()

    # ------------------------------------------------------ marking
    def _bulk_check(self, fn) -> None:
        """fn(group, children) → set of children to mark (None = leave alone)."""
        self._updating = True
        for g in self._groups():
            kids = self._children(g)
            marks = fn(g, kids)
            if marks is None:
                continue
            for c in kids:
                c.setCheckState(0, Qt.CheckState.Checked if c in marks
                                else Qt.CheckState.Unchecked)
        self._updating = False
        self._recount()

    def _auto_select(self, rule: str) -> None:
        key = {
            "oldest": lambda c: self._entry(c).mtime,
            "newest": lambda c: -self._entry(c).mtime,
            "shortest": lambda c: (len(self._entry(c).path), self._entry(c).path),
            "first": lambda c: self._entry(c).path,
        }[rule]

        def pick(g, kids):
            if g.isHidden():
                return None
            # A copy in the trash must never be picked as the one to keep.
            keep = min(kids, key=lambda c: (in_trash(self._entry(c).path), key(c)))
            return [c for c in kids if c is not keep]
        self._bulk_check(pick)

    def _clear_checks(self) -> None:
        self._bulk_check(lambda g, kids: [])

    def _check_in_folder(self, folder: str, checked: bool) -> None:
        prefix = folder.rstrip(os.sep) + os.sep

        def pick(g, kids):
            if g.isHidden():
                return None
            cur = [c for c in kids if c.checkState(0) == Qt.CheckState.Checked]
            inside = [c for c in kids if self._entry(c).path.startswith(prefix)]
            if not checked:
                return set(cur) - set(inside)
            if not inside:
                return None
            new = set(cur) | set(inside)
            if len(new) == len(kids):           # keep at least one copy in every group
                new.discard(inside[0])
            return new
        self._bulk_check(pick)

    def _toggle_selected(self) -> None:
        sel = [i for i in self.tree.selectedItems() if self._entry(i) is not None]
        if not sel:
            return
        new = (Qt.CheckState.Unchecked if all(i.checkState(0) == Qt.CheckState.Checked
                                              for i in sel) else Qt.CheckState.Checked)
        self._updating = True
        for i in sel:
            i.setCheckState(0, new)
        self._updating = False
        self._recount()

    # ------------------------------------------------------ context menu
    def _context_menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        e = self._entry(item) if item else None
        if e is None:
            return
        folder = os.path.dirname(e.path)
        m = QMenu(self)
        m.addAction(_("Open file"), lambda: self._open_path(e.path))
        m.addAction(_("Open containing folder"), lambda: self._open_path(folder))
        m.addAction(_("Copy path"),
                    lambda: QGuiApplication.clipboard().setText(core.display(e.path)))
        m.addSeparator()
        short = core.display(folder)
        if len(short) > 60:
            short = "…" + short[-59:]
        m.addAction(_("Mark duplicates in this folder and its subfolders\n  {folder}")
                    .format(folder=short),
                    lambda: self._check_in_folder(folder, True))
        m.addAction(_("Clear marks in this folder and its subfolders"),
                    lambda: self._check_in_folder(folder, False))
        m.exec(self.tree.viewport().mapToGlobal(pos))

    def _open_item(self, item, _col) -> None:
        e = self._entry(item)
        if e is not None:
            self._open_path(e.path)

    def _open_path(self, path: str) -> None:
        qp = qt_path(path)
        if qp is None:
            QMessageBox.information(self, TITLE, _("This file name is not valid UTF-8; it cannot be opened with Qt."))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(qp))

    # ------------------------------------------------------ moving to the trash
    def _trash_checked(self) -> None:
        if self._thread is not None:
            return
        plan = list(self._checked())
        if not plan:
            return
        # Safety: never delete every copy of a group.
        full = [g for g, ch in plan if len(ch) >= g.childCount()]
        if full:
            QMessageBox.warning(
                self, TITLE,
                _("Groups with every copy marked: {count}. At least one file must be kept in "
                  "each group; unmark one file in these groups.").format(count=len(full)))
            self.tree.scrollToItem(full[0])
            return
        n = sum(len(ch) for _, ch in plan)
        size = sum(self._entry(c).size for _, ch in plan for c in ch)
        hidden = sum(len(ch) for g, ch in plan if g.isHidden())
        note = (_("\n\nNote: {count} of them are in groups hidden by the search filter.")
                .format(count=hidden)) if hidden else ""
        if QMessageBox.question(
                self, TITLE,
                _("Files to move to the trash: {count} ({size}).{note}\nContinue?")
                .format(count=n, size=core.human(size), note=note),
        ) != QMessageBox.StandardButton.Yes:
            return

        from PySide6.QtCore import QFile
        failed: list[str] = []
        moved = 0
        self._updating = True
        for g, ch in plan:
            # Before deleting: is at least one copy that stays in the group still in place?
            # Copies in the trash do not count as kept.
            keepers = [c for c in self._children(g)
                       if c not in ch and not in_trash(self._entry(c).path)]
            if not any(self._still_same(self._entry(c)) for c in keepers):
                failed.extend(_("{path}: no intact copy is kept outside the trash in this group; "
                                "skipped").format(path=core.display(self._entry(c).path))
                              for c in ch)
                continue
            for c in ch:
                e = self._entry(c)
                qp = qt_path(e.path)
                if qp is None:
                    failed.append(_("{path}: non-UTF-8 name, skipped")
                                  .format(path=core.display(e.path)))
                    continue
                if not self._still_same(e):
                    failed.append(_("{path}: changed since the scan, skipped").format(path=qp))
                    continue
                if QFile.moveToTrash(qp):
                    g.removeChild(c)
                    moved += 1
                else:
                    failed.append(_("{path}: could not be moved to the trash").format(path=qp))
            if g.childCount() < 2:
                self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(g))
        for i, g in enumerate(self._groups(), 1):      # refresh the headers and numbering
            self._set_group_header(g, i, g.childCount(), self._entry(g.child(0)).size)
        self._updating = False
        self._recount()
        self.status.setText(_("Files moved to the trash: {count}").format(count=moved))
        if failed:
            self._errors.extend(failed)
            self._update_summary()
            QMessageBox.warning(self, TITLE, _("Files that could not be moved: {count}\n{list}")
                                .format(count=len(failed),
                                        list="\n".join(failed[:15])
                                        + ("\n…" if len(failed) > 15 else "")))

    @staticmethod
    def _still_same(e: core.FileEntry) -> bool:
        try:
            st = os.stat(e.path, follow_symlinks=False)
        except OSError:
            return False
        return st.st_size == e.size and st.st_mtime == e.mtime and st.st_ino == e.ino

    # ------------------------------------------------------ export
    def _export(self) -> None:
        path, flt = QFileDialog.getSaveFileName(
            self, _("Export results"),
            os.path.join(os.path.expanduser("~"), _("duplicates.json")),
            _("JSON (*.json);;Text (*.txt)"))
        if not path:
            return
        groups = [[self._entry(c) for c in self._children(g)] for g in self._groups()]
        try:
            with open(path, "w", encoding="utf-8") as f:
                if path.endswith(".txt") or (not path.endswith(".json") and "*.txt" in flt):
                    core.print_text(groups, f)
                else:
                    core.print_json(groups, f)
        except OSError as e:
            QMessageBox.critical(self, TITLE, _("Could not write: {error}").format(error=e))
            return
        self.status.setText(_("Exported: {path}").format(path=path))

    def _show_errors(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle(_("Errors ({count})").format(count=len(self._errors)))
        dlg.resize(800, 400)
        text = QPlainTextEdit("\n".join(core.display(e) for e in self._errors))
        text.setReadOnly(True)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(dlg.reject)
        lay = QVBoxLayout(dlg)
        lay.addWidget(text)
        lay.addWidget(bb)
        dlg.exec()


def app_icon() -> QIcon:
    """Prefer the installed theme icon, else the files inside the project."""
    icon = QIcon()
    svg = os.path.join(ICON_DIR, f"{APP}.svg")
    if os.path.exists(svg):
        icon.addFile(svg)
    for size in (16, 24, 32, 48, 64, 128, 256):
        png = os.path.join(ICON_DIR, f"{APP}-{size}.png")
        if os.path.exists(png):
            icon.addFile(png)
    return QIcon.fromTheme(APP, icon)


def install_qt_translations(app: QApplication, lang: str) -> None:
    """Best effort: translate Qt's own strings (standard buttons, dialogs)."""
    from PySide6.QtCore import QLibraryInfo, QTranslator
    path = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    for name in ("qtbase", "qt"):
        tr = QTranslator(app)
        if tr.load(f"{name}_{lang}", path):
            app.installTranslator(tr)


def main() -> int:
    app = QApplication(sys.argv)
    from PySide6.QtCore import QLocale
    lang = detect_language(extra=QLocale().uiLanguages())
    set_language(lang)
    if lang != "en":
        install_qt_translations(app, lang)
    app.setApplicationName(APP)
    app.setApplicationDisplayName(TITLE)
    app.setApplicationVersion(core.__version__)
    # On Wayland the taskbar icon comes from matching app_id → dupleecat-find.desktop.
    app.setDesktopFileName(APP)
    app.setWindowIcon(app_icon())
    w = MainWindow()
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
