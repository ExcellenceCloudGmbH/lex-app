"""ui.workspace against a real server: a 300 MB download under 50 MB memory growth; a reload re-attaches to a job.

Intent: the two behaviours a test client alone does not show. A large staged file must stream from the disk to
the socket, never whole in the server's memory: 1.1184 starts lex-app's own ASGI layer under uvicorn in a
process of its own, downloads 300 MB over a real socket and watches that process's resident memory. A person who
reloads the page while a long job runs must find it still running -- its progress and its Stop -- and its outcome
once stopped: 1.1185 drives Reflex's own event processor and simulates the reload as Reflex performs it, the same
tab token hydrating again on a new socket and the page's opener running again (no browser on this machine).
A regression loads a download into memory, or loses a running job on reload.
Cluster 1fl -- scenarios 1.1184-1.1185. Type: E (1.1184, a uvicorn process and httpx over 127.0.0.1) and U
(1.1185, testing.Harness).
Covers: lex/lex_app/reflex/ui/workspace.py (stage_file, issue_link, serve), lex/lex_app/reflex/session.py
(transformer), lex/lex_app/reflex/ui/state.py (ui_open, ui_cancel), lex/lex_app/reflex/ui/handlers.py (job
progress and outcome), lex/lex_app/reflex/ui/pages/jobparts.py (OutcomeView).
Run: python -m lex pytest lex/test_project/tests/init/test_1fl_ui_workspace_real_server.py -v
"""

from __future__ import annotations

import asyncio
import importlib.util
import os
import pathlib
import secrets
import select
import subprocess
import sys
import tempfile
import threading
import time

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import handlers, private, testing, workspace
from lex.lex_app.reflex.ui.pages import jobparts

pytestmark = pytest.mark.init

MB = 1024 * 1024
SIZE_MB = 300
SERVER = pathlib.Path(__file__).with_name("_1fl_workspace_server.py")
TOOL = ui.workspace("tool-1fl-reload")
KEY = "ReloadState.long_run"
WORDS = "Stopped at your request. Nothing more was written."


class ReloadState(ui.State):
    """A long workspace job: a step every 0.1 s for up to 10 s; Stop ends it with its own words."""

    @ui.job(workspace=TOOL)
    def long_run(self):
        try:
            for step in range(1, 101):
                yield ui.progress(step / 100, f"Step {step}")
                time.sleep(0.1)
        except ui.Stopped:
            return WORDS
        return "All 100 steps done."


def _rss_kb(pid: int) -> int:
    """The process's resident memory (``VmRSS``), in kB."""
    for line in pathlib.Path(f"/proc/{pid}/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1])
    raise AssertionError(f"no VmRSS for process {pid}")


def _ready_line(proc: subprocess.Popen, timeout: float) -> str:
    """The server's ``READY <port> <link>`` line, or a failure with what it wrote to stderr."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            break
        ready, _, _ = select.select([proc.stdout], [], [], 0.5)
        if ready:
            line = proc.stdout.readline().decode().strip()
            if line.startswith("READY "):
                return line
    raise AssertionError(f"the server never became ready (exit {proc.poll()})")


def _page(sid: str) -> dict:
    """What the browser sends with its events on /tool over the socket ``sid``."""
    return {**testing._router_data("/tool"), "sid": sid}


async def _load_page(h: testing.Harness, sid: str) -> None:
    """The browser loads /tool on the tab's token over socket ``sid``: hydrate, then the page's opener (on_load)."""
    import reflex as rx

    await (await h.send(rx.State, "hydrate", _router_data=_page(sid)))
    await (await h.send(rx.State, "set_is_hydrated", _router_data=_page(sid), value=True))
    await (await h.send(ui.State, "ui_open", _router_data=_page(sid), page="/tool"))


class TestCluster01fl_RealServer(SimpleTestCase):
    """Cluster 1fl: ui.workspace downloads and a job's re-attach, on a real server."""

    def setUp(self):
        workspace.clear()
        private.clear()

    def test_01_1184_300_mb_download_under_50_mb_server_growth(self):
        """
        Scenario 1.1184: a 300 MB staged file downloads with less than 50 MB of server memory growth
        Given: lex-app's ASGI layer (session.transformer) served by uvicorn in its own process on 127.0.0.1; in
               that process 300 MB staged into anna's area from an iterator of 1 MB chunks, and a link issued
        When: an anonymous request to the link; then the test reads the server's VmRSS and downloads the file
              through the link as anna with httpx.stream, reading and discarding 1 MB chunks, sampling the
              server's VmRSS every 0.1 s
        Then: the anonymous request gets 404; the download is 200 with 300 * 1024 * 1024 bytes, and the peak
              VmRSS minus the VmRSS just before the download is below 50 MB
        """
        if importlib.util.find_spec("uvicorn") is None or importlib.util.find_spec("httpx") is None:
            self.skipTest("uvicorn or httpx is not installed in this environment: no real server to start")
        import httpx

        folder = tempfile.TemporaryDirectory(prefix="lex-1fl-")
        secret = secrets.token_urlsafe(16)
        env = {**os.environ, "LEX_UI_WORKSPACE_DIR": str(pathlib.Path(folder.name) / "ws"),
               "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
        proc = None
        try:
            with open(pathlib.Path(folder.name) / "server.err", "wb") as errors:
                proc = subprocess.Popen([sys.executable, str(SERVER), str(SIZE_MB)], env=env,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors)
                proc.stdin.write(secret.encode() + b"\n")
                proc.stdin.close()
            try:
                _, port, link = _ready_line(proc, timeout=180).split()
            except AssertionError:
                proc.kill()
                proc.wait(timeout=10)
                raise AssertionError((pathlib.Path(folder.name) / "server.err").read_text()[-4000:]) from None
            url = f"http://127.0.0.1:{port}{link}"

            anonymous = httpx.get(url, timeout=30)
            self.assertEqual((anonymous.status_code, anonymous.content), (404, b""), "nobody signed in")

            start = _rss_kb(proc.pid)
            peak = [start]
            done = threading.Event()

            def sample():
                while not done.is_set():
                    peak[0] = max(peak[0], _rss_kb(proc.pid))
                    done.wait(0.1)

            sampler = threading.Thread(target=sample, daemon=True)
            sampler.start()
            total = 0
            try:
                with httpx.stream("GET", url, headers={"X-Lex-1fl": secret}, timeout=120) as reply:
                    self.assertEqual(reply.status_code, 200)
                    for part in reply.iter_bytes(chunk_size=MB):
                        total += len(part)
            finally:
                done.set()
                sampler.join(timeout=5)
            peak[0] = max(peak[0], _rss_kb(proc.pid))
            growth_mb = (peak[0] - start) / 1024
            self.assertEqual(total, SIZE_MB * MB, "every byte of the file")
            self.assertLess(growth_mb, 50, f"the server grew {growth_mb:.1f} MB (VmRSS {start / 1024:.1f} MB "
                                           f"before, peak {peak[0] / 1024:.1f} MB) while sending {SIZE_MB} MB")
        finally:
            if proc is not None and proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)
            folder.cleanup()

    def test_01_1185_reload_reattaches_to_a_running_job(self):
        """
        Scenario 1.1185: a reload while a job runs shows its progress and its Stop, then its outcome
        Given: anna has /tool open (socket s1); long_run (workspace=) yields "Step N" every 0.1 s for up to 10 s
        When: she starts it; once "Step 2" shows she reloads -- the same tab token hydrates again over a new
              socket (s2) and the page's opener ui_open runs again, as Reflex does on a reload; she presses Stop
              (ui_cancel with the job's key); OutcomeView.load(key) runs
        Then: after the reload the job is still in ui_running and its progress and "Step N" message are still
              there, not reset; Stop reaches the run, which ends stopped (not failed, no longer running); the
              outcome view shows status "stopped" with the job's words
        """
        handlers.register_page("/tool", [], [], "")
        self.addCleanup(handlers._PAGES.pop, "/tool", None)

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await _load_page(h, "s1")
                job = await h.send(ReloadState, "long_run")
                deadline = time.monotonic() + 10
                while True:
                    fields = await h.fields(ReloadState)
                    if fields["ui_progress_message"].get(KEY, "").startswith("Step ") and \
                            fields["ui_progress"].get(KEY, 0) >= 0.02:
                        break
                    if time.monotonic() > deadline:
                        raise AssertionError(f"Step 2 never showed: {fields['ui_progress_message']}")
                    await asyncio.sleep(0.02)
                shown = fields["ui_progress"][KEY]

                await _load_page(h, "s2")
                after = await h.fields(ReloadState)
                self.assertIn(KEY, after["ui_running"], "the job is still shown running, with its Stop")
                self.assertGreaterEqual(after["ui_progress"].get(KEY, -1), shown, "its progress is not reset")
                self.assertTrue(after["ui_progress_message"].get(KEY, "").startswith("Step "),
                                after["ui_progress_message"])
                self.assertNotIn(KEY, after["ui_failed"])

                await (await h.send(ui.State, "ui_cancel", key=KEY))
                await job.wait_all()
                ended = await h.fields(ReloadState)
                self.assertNotIn(KEY, ended["ui_running"], "Stop reached the run")
                self.assertNotIn(KEY, ended["ui_failed"], "stopped, not failed")

                await (await h.send(jobparts.OutcomeView, "load", key=KEY))
                view = await h._state(jobparts.OutcomeView)
                self.assertEqual((view.endings[KEY]["status"], view.endings[KEY]["message"]), ("stopped", WORDS))

        asyncio.run(scenario())
