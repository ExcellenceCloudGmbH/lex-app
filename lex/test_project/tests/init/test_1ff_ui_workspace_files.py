"""ui.workspace: staged files -- private to the process and the area, bounded, and gone with their area.

Intent: a tool stages archives and exports of hundreds of megabytes for one person. They must never land in
Reflex's upload folder (served to anyone), must stay inside the area's own 0700 directory, must respect max_mb
in plain words, must leave with their area, and must not outlive a process that ended. With several backend
processes an area can be lost on reload; lex-app says so once at start-up.
Cluster 1ff -- scenarios 1.1148-1.1154. Type: U.
Covers: lex/lex_app/reflex/ui/workspace.py (stage_file, files, file, remove_file, sweep_dirs,
warn_if_many_processes).
Run: python -m lex pytest lex/test_project/tests/init/test_1ff_ui_workspace_files.py -v
"""

from __future__ import annotations

import asyncio
import io
import os
import stat
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, runs, workspace

pytestmark = pytest.mark.init

TOOL = ui.workspace("tool-1ff", max_mb=1)


class TestCluster01ff_StagedFiles(SimpleTestCase):
    """Cluster 1ff: staged files."""

    def setUp(self):
        workspace.clear()
        private.clear()
        self.dir = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": self.dir.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.dir.cleanup)

    def test_01_1148_three_input_kinds(self):
        """
        Scenario 1.1148: bytes, a binary file object and an iterator of bytes are staged alike
        When: three files are staged from each kind
        Then: each handle has its name and size; reading each back gives the same bytes; files lists all three
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        given = {"a.bin": b"abc", "b.bin": io.BytesIO(b"defg"), "c.bin": iter([b"hi", b"jk"])}
        expected = {"a.bin": b"abc", "b.bin": b"defg", "c.bin": b"hijk"}
        for name, data in given.items():
            handle = area.stage_file(name, data)
            self.assertEqual((handle.name, handle.size), (name, len(expected[name])), f"{name}'s handle")
            with area.file(handle) as read:
                self.assertEqual(read.read(), expected[name], f"{name} reads back")
        self.assertEqual(sorted(f.name for f in area.files), sorted(given), "files lists every staged file")

    def test_01_1149_private_directory_outside_reflex_uploads(self):
        """
        Scenario 1.1149: files live under LEX_UI_WORKSPACE_DIR in 0700 directories, never in Reflex's upload folder
        When: a file is staged
        Then: its path is under LEX_UI_WORKSPACE_DIR/<process>/<area>; the area's, the process's and the root
              directory are mode 0700
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        path = area.path_of(area.stage_file("a.bin", b"x"))
        self.assertEqual(path.parent.parent.parent, Path(self.dir.name), "root / process / area / file")
        self.assertEqual(path.parent.parent.name, runs.BOOT, "the process's directory")
        for folder in (path.parent, path.parent.parent, workspace.root()):
            self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o700, f"{folder} is private")
        import reflex as rx
        self.assertNotIn(str(rx.get_upload_dir()), str(path), "never in Reflex's served upload folder")

    def test_01_1150_max_mb_refused_in_words(self):
        """
        Scenario 1.1150: a file that would take the area over max_mb is refused in plain words, and leaves nothing
        Given: max_mb=1, 0.6 MB staged
        When: a second 0.6 MB file is staged; then the first is replaced by a 0.3 MB one under the same name
        Then: the second is refused with "over its limit of 1 MB"; no partial file is left; replacing is allowed
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        area.stage_file("one.bin", b"x" * 600_000)
        with self.assertRaises(ui.Refuse) as caught:
            area.stage_file("two.bin", iter([b"y" * 300_000, b"y" * 300_000]))
        self.assertEqual(caught.exception.message, "This file would take the working area over its limit of 1 MB.")
        self.assertEqual([f.name for f in area.files], ["one.bin"], "nothing of the refused file is kept")
        self.assertEqual(len(list(area.path_of("one.bin").parent.iterdir())), 1, "no partial file on disk")
        area.stage_file("one.bin", b"z" * 300_000)
        self.assertEqual(area.files[0].size, 300_000, "the same name replaces")

    def test_01_1151_names_with_path_parts_refused(self):
        """
        Scenario 1.1151: a name never carries path parts
        When: stage_file("../x"), "a/b", "a\\b", "", ".."
        Then: ValueError for each; nothing is written outside the area's directory
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        for name in ("../x", "a/b", "a\\b", "", ".."):
            with self.subTest(name=name), self.assertRaises(ValueError):
                area.stage_file(name, b"x")
        self.assertEqual([p for p in Path(self.dir.name).rglob("*") if p.is_file()], [], "nothing was written")

    def test_01_1152_files_leave_with_their_area(self):
        """
        Scenario 1.1152: dropping an area deletes its directory; remove_file deletes one file; a file staged
        into an area that is dropped mid-write is not left on disk
        When: remove_file("a.bin"); then area.drop(); then a write is in progress when its area is dropped
        Then: a.bin is gone from files and disk; the area's directory no longer exists; the late write is
              refused as gone and leaves no file
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        a = area.path_of(area.stage_file("a.bin", b"x"))
        area.stage_file("b.bin", b"y")
        area.remove_file("a.bin")
        self.assertFalse(a.exists(), "removed from disk")
        folder = a.parent
        area.drop()
        self.assertFalse(folder.exists(), "the area's directory leaves with it")

        late = workspace.reach_for(TOOL, tab="t2", owner="anna")
        started, go = threading.Event(), threading.Event()

        def slow():
            started.set()
            go.wait(5)
            yield b"late"

        outcome = []

        def stage():
            try:
                late.stage_file("late.bin", slow())
            except Exception as problem:  # noqa: BLE001 - the outcome is what is asserted
                outcome.append(problem)

        worker = threading.Thread(target=stage)
        worker.start()
        self.assertTrue(started.wait(5))
        late.drop()
        go.set()
        worker.join(5)
        self.assertEqual([type(p) for p in outcome], [private.Gone], "the late write is refused as gone")
        self.assertEqual([p for p in Path(self.dir.name).rglob("*") if p.is_file()], [], "no file is left on disk")

    def test_01_1153_start_up_sweep_removes_dead_processes_dirs(self):
        """
        Scenario 1.1153: at start-up, directories of processes that are no longer running are removed
        Given: a directory for a dead process (old), one for a live process (old), one very new, and ours
        When: sweep_dirs(alive=...) runs
        Then: only the dead process's directory is removed
        """
        root = workspace.root()
        dead, live, fresh = (root / name for name in ("deadboot", "liveboot", "freshboot"))
        for folder in (dead, live, fresh, root / runs.BOOT):
            folder.mkdir(parents=True, exist_ok=True)
        old = time.time() - 3600
        for folder in (dead, live):
            os.utime(folder, (old, old))

        async def alive(boot):
            return boot == "liveboot"

        removed = asyncio.run(workspace.sweep_dirs(alive=alive))
        self.assertEqual(removed, 1, "one directory removed")
        self.assertFalse(dead.exists(), "the dead process's files are gone")
        self.assertTrue(live.exists() and fresh.exists() and (root / runs.BOOT).exists(), "the others stay")

    def test_01_1154_one_process_warning(self):
        """
        Scenario 1.1154: with a workspace declared and several backend processes, one warning at start-up
        When: warn_if_many_processes with 1 worker, then with 5 workers
        Then: no warning with 1; one warning with 5 naming the reload condition; it never raises
        """
        with self.assertNoLogs("lex.lex_app.reflex.ui.workspace", level="WARNING"):
            self.assertFalse(workspace.warn_if_many_processes(lambda: 1))
        with self.assertLogs("lex.lex_app.reflex.ui.workspace", level="WARNING") as logs:
            self.assertTrue(workspace.warn_if_many_processes(lambda: 5))
        self.assertIn("5 backend processes", logs.output[0])
        self.assertIn("reload", logs.output[0])
        self.assertFalse(workspace.warn_if_many_processes(lambda: (_ for _ in ()).throw(SystemExit(1))),
                         "a worker count that cannot be read is no warning and no failure")
