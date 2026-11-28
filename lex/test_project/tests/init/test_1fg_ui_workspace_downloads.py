"""ui.download(file=): a staged file reaches only its owner, streamed, for a short while.

Intent: a staged archive holds one person's data. Its link must work only for that person's session, only while
the area lives and at most 15 minutes, must answer 404 to anyone else without telling them whether it exists, and
must stream so a large file never sits whole in the server's memory. A regression hands one person's file to
another, keeps it reachable after sign-out, or loads it into memory.
Cluster 1fg -- scenarios 1.1155-1.1159. Type: E (the route over HTTP through Starlette's TestClient).
Covers: lex/lex_app/reflex/ui/workspace.py (issue_link, serve), lex/lex_app/reflex/ui/results.py (download),
lex/lex_app/reflex/session.py (transformer).
Run: python -m lex pytest lex/test_project/tests/init/test_1fg_ui_workspace_downloads.py -v
"""

from __future__ import annotations

import os
import tempfile
from unittest import mock

import pytest
from django.test import SimpleTestCase
from starlette.applications import Starlette
from starlette.testclient import TestClient

from lex import ui
from lex.lex_app.reflex import session
from lex.lex_app.reflex.ui import private, testing, workspace

pytestmark = pytest.mark.init

TOOL = ui.workspace("tool-1fg")


class ExportState(ui.State):
    """Stages a file and hands it to the user."""

    @ui.action
    def export(self):
        handle = self.workspace(TOOL).stage_file("plan.csv", b"a,b\n1,2\n")
        return ui.download(file=handle)


def _client(principal: str) -> TestClient:
    """lex-app's ASGI layer around an empty app; the request's person is ``principal``."""
    async def who(request):
        return principal

    patcher = mock.patch.object(session, "_request_principal", who)
    patcher.start()
    return TestClient(session.transformer(Starlette()))


class TestCluster01fg_Downloads(SimpleTestCase):
    """Cluster 1fg: staged-file downloads."""

    def setUp(self):
        workspace.clear()
        private.clear()
        self.dir = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": self.dir.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.dir.cleanup)
        self.addCleanup(mock.patch.stopall)

    def _link(self, owner="anna") -> str:
        area = workspace.reach_for(TOOL, tab="t1", owner=owner)
        return workspace.issue_link(area.stage_file("plan.csv", b"a,b\n1,2\n"))

    def test_01_1155_owner_gets_the_bytes_streamed(self):
        """
        Scenario 1.1155: the owner's session gets the file, as an attachment, not cached
        When: anna GETs her link
        Then: 200, the bytes, Content-Disposition attachment with the name, Cache-Control no-store
        """
        reply = _client("anna").get(self._link())
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(reply.content, b"a,b\n1,2\n")
        self.assertIn('attachment; filename="plan.csv"', reply.headers["content-disposition"])
        self.assertEqual(reply.headers["cache-control"], "no-store")

    def test_01_1156_anyone_else_gets_404(self):
        """
        Scenario 1.1156: another person, or nobody signed in, gets 404 with nothing in the body
        When: bob GETs anna's link; then an anonymous request
        Then: 404 and an empty body for both
        """
        link = self._link()
        for who in ("bob", ""):
            reply = _client(who).get(link)
            self.assertEqual((reply.status_code, reply.content), (404, b""), f"{who or 'nobody'} is not told")
            self.assertEqual(reply.headers["cache-control"], "no-store")

    def test_01_1157_expired_unknown_and_dropped_links_404(self):
        """
        Scenario 1.1157: an expired link, an unknown id and a dropped area's link all answer 404
        When: the clock passes 15 minutes; an id never issued; anna's area dropped (sign-out)
        Then: 404 for each
        """
        link = self._link()
        with mock.patch.object(workspace, "_now", return_value=workspace._now() + workspace.LINK_SECONDS + 1):
            self.assertEqual(_client("anna").get(link).status_code, 404, "expired")
        self.assertEqual(_client("anna").get(workspace.FILES_PREFIX + "nope").status_code, 404, "unknown")
        link = self._link()
        private.forget("anna")
        self.assertEqual(_client("anna").get(link).status_code, 404, "the area left at sign-out")
        self.assertEqual(workspace._LINKS, {}, "a dropped area's links are forgotten")

    def test_01_1158_ui_download_file_from_a_handler(self):
        """
        Scenario 1.1158: a handler returning ui.download(file=handle) sends the browser a link to the route
        When: ExportState.export runs as anna
        Then: one download whose url ends with a FILES_PREFIX link and whose filename is plan.csv; the link serves anna
        """
        result = testing.run(ExportState, "export", user="anna")
        self.assertEqual(len(result.downloads), 1, "one download")
        sent = result.downloads[0]
        self.assertIn(workspace.FILES_PREFIX, sent.url)
        self.assertEqual(sent.filename, "plan.csv")
        path = sent.url[sent.url.index(workspace.FILES_PREFIX):]
        self.assertEqual(_client("anna").get(path).content, b"a,b\n1,2\n")

    def test_01_1159_download_takes_one_form(self):
        """
        Scenario 1.1159: ui.download takes url=, data= or file=, and file= is a staged file's handle
        When: ui.download(file="plan.csv"); ui.download(file=h, url="/x"); ui.download(file=h, filename="b.csv")
        Then: TypeError for a name instead of a handle; ValueError for two forms at once, and for filename= with
              file= (the staged file's own name is what the server sends)
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        handle = area.stage_file("plan.csv", b"x")
        with self.assertRaises(TypeError):
            ui.download(file="plan.csv")
        with self.assertRaisesRegex(ValueError, "filename"):
            ui.download(file=handle, filename="other.csv")
        with self.assertRaises(ValueError):
            ui.download(file=handle, url="/x")
