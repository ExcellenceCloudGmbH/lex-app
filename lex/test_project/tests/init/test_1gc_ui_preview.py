"""ui.preview and the preview route: a staged PDF or image shown in the page, to its owner only.

Intent: after a statement is sent, the tool shows it beside what it found. A staged file is one person's data: the
inline route must answer only that person, only while the area lives, and only for kinds a browser shows without
running anything (a PDF, an image) -- never HTML or SVG, which would run in the backend's origin. A regression shows
one person's file to another, serves a file after its area went, or lets a planted HTML file run inline.
Cluster 1gc -- scenarios 1.1258-1.1259. Type: E (the route over HTTP through Starlette's TestClient) and U.
Covers: lex/lex_app/reflex/ui/workspace.py (serve_preview, previewed, StagedFile.key), lex/lex_app/reflex/session.py
(transformer), lex/lex_app/reflex/ui/pages/vocab.py (Preview, preview).
Run: python -m lex pytest lex/test_project/tests/init/test_1gc_ui_preview.py -v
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
from lex.lex_app.reflex.ui import private, workspace
from lex.lex_app.reflex.ui.pages.parts import PageError

pytestmark = pytest.mark.init

TOOL = ui.workspace("tool-1gc")


class ShownState(ui.State):
    """Holds the staged statement the page previews."""

    statement: ui.StagedFile | None = None


def _client(principal: str) -> TestClient:
    async def who(request):
        return principal

    patcher = mock.patch.object(session, "_request_principal", who)
    patcher.start()
    return TestClient(session.transformer(Starlette()))


def _address(handle) -> str:
    return f"{workspace.PREVIEW_PREFIX}{handle.area}/{handle.key}"


class TestCluster01gc_Preview(SimpleTestCase):
    """Cluster 1gc: previews."""

    def setUp(self):
        workspace.clear()
        private.clear()
        self.dir = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": self.dir.name})
        patcher.start()
        self.addCleanup(mock.patch.stopall)
        self.addCleanup(self.dir.cleanup)

    def test_01_1258_the_route_shows_a_pdf_or_an_image_inline_to_its_owner_only(self):
        """
        Scenario 1.1258: GET /_lex/ui/preview/<area>/<file> answers the area's person, inline, for PDFs and images
        Given: anna's area holding plan.pdf (under lex.ui's own name, as an upload is), photo.png, page.html, x.svg
        When: anna, bob and nobody ask for each; anna asks again after the area was dropped
        Then: anna gets the PDF inline as application/pdf and the PNG as image/png, both not cached and not sniffed;
              HTML and SVG are 404 even for her; bob, nobody, an unknown area and a dropped one get the same empty 404
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        writing = area.begin("plan.pdf", stored="lex-upload-1")
        writing.write(b"%PDF-1.7 plan")
        pdf = writing.commit()
        png = area.stage_file("photo.png", b"\x89PNG data")
        html = area.stage_file("page.html", b"<script>alert(1)</script>")
        svg = area.stage_file("x.svg", b"<svg onload='alert(1)'/>")
        anna = _client("anna")
        got = anna.get(_address(pdf))
        self.assertEqual(got.status_code, 200)
        self.assertEqual(got.content, b"%PDF-1.7 plan")
        self.assertEqual(got.headers["content-type"], "application/pdf")
        self.assertTrue(got.headers["content-disposition"].startswith("inline"), got.headers["content-disposition"])
        self.assertIn('filename="plan.pdf"', got.headers["content-disposition"], "the name the person knows")
        self.assertEqual((got.headers["cache-control"], got.headers["x-content-type-options"]), ("no-store", "nosniff"))
        self.assertEqual(anna.get(_address(png)).headers["content-type"], "image/png")
        for handle in (html, svg):
            with self.subTest(name=handle.name):
                self.assertEqual(anna.get(_address(handle)).status_code, 404, "never shown inline")
        mock.patch.stopall()
        for who in ("bob", ""):
            with self.subTest(who=who):
                reply = _client(who).get(_address(pdf))
                self.assertEqual((reply.status_code, reply.content), (404, b""))
        mock.patch.stopall()
        anna = _client("anna")
        self.assertEqual(anna.get(f"{workspace.PREVIEW_PREFIX}nothere/{pdf.key}").status_code, 404)
        area.drop()
        self.assertEqual(anna.get(_address(pdf)).status_code, 404, "gone with its area")

    def test_02_1259_ui_preview_draws_the_file_from_the_state_through_the_route(self):
        """
        Scenario 1.1259: ui.preview(State.statement) is an iframe for a PDF, an image for a picture, nothing for none
        When: a section holding ui.preview(ShownState.statement) is built; ui.preview("plan.pdf") is built
        Then: the address is the backend's origin, the preview route, the file's area and its stored name; a PDF
              is an iframe and an image an img, by the file's ending; a plain value is refused saying what to give
        """
        text = str(ui.embed(ui.section("Statement", ui.preview(ShownState.statement)), name="preview-1gc"))
        for needle, why in (("getBackendURL(env.PING).origin", "the backend's origin"),
                            (workspace.PREVIEW_PREFIX, "the preview route"),
                            ("statement_rx_state_", "the file the state holds"),
                            (')?.area', "its area"), (')?.stored', "its name in the area"),
                            ('"data-lex-preview":"pdf"', "a PDF in a frame"),
                            ('"data-lex-preview":"image"', "an image as a picture")):
            with self.subTest(needle=needle):
                self.assertIn(needle, text, why)
        with self.assertRaises(PageError) as caught:
            ui.embed(ui.section("Statement", ui.preview("plan.pdf")), name="preview-1gc-wrong")
        self.assertIn("a state value holding a staged file", str(caught.exception))
