"""ui.export: a card that prepares a file with a job, then offers it -- Prepare, its progress, Download and Prepare
again, a failure in words -- from the job's outcome and the staged file, with no flags of its own.

Intent: "the signed PDFs as one ZIP" takes a minute to build. Written by hand that is a job, a "ready" flag, a
download URL kept in a state field, a "preparing" flag and a reset button -- and a stale flag after a restart offers
a file that is gone. Declared, the card is the job's latest outcome and the file it staged: Prepare runs the job;
while it runs, its progress and Stop; when it is done, the file's name and size with Download and Prepare again; a
failure or a stop in its words. The file is not sent when the job ends -- the person takes it from the card -- and
Download issues a fresh link to the person's own staged file, refused to anyone else. When the area or the file has
gone, the card offers Prepare again. A regression sends the file unasked, offers a file that is gone, keeps a flag in
the stored state, or hands one person's file to another.
Cluster 1gv -- scenarios 1.1333-1.1336. Type: U.
Covers: lex/lex_app/reflex/ui/pages/exportparts.py (Export, export), lex/lex_app/reflex/ui/pages/jobparts.py
(OutcomeView.load, OutcomeView.download), lex/lex_app/reflex/ui/handlers.py (job: the prepared file kept with the
outcome, not sent), lex/lex_app/reflex/ui/workspace.py (Ending.file), lex/lex_app/reflex/ui/results.py (Download).
Run: python -m lex pytest lex/test_project/tests/init/test_1gv_ui_export.py -v
"""

from __future__ import annotations

import asyncio
import os
import pickle
import tempfile
from unittest import mock

import pytest
from django.test import SimpleTestCase
from starlette.applications import Starlette
from starlette.testclient import TestClient

from lex import ui
from lex.lex_app.reflex import session
from lex.lex_app.reflex.ui import private, results, testing, workspace
from lex.lex_app.reflex.ui.pages.jobparts import OutcomeView
from lex.lex_app.reflex.ui.pages.parts import Build

pytestmark = pytest.mark.init

EXPORTS = ui.workspace("export-1gv")
MODE = {"fail": False}
ZIP = b"PK\x03\x04 the signed documents"
KEY = "ExportState.build_zip"


class ExportState(ui.State):
    """A ZIP prepared in the background."""

    @ui.job(workspace=EXPORTS)
    def build_zip(self):
        yield ui.progress(0.5, "Packing")
        if MODE["fail"]:
            raise ui.Refuse("No signed documents yet.")
        return ui.download(file=self.workspace(EXPORTS).stage_file("signed.zip", ZIP))

    @ui.job
    def plain(self):
        return None

    @ui.action
    def not_a_job(self):
        return None


CARD = ui.export("Signed documents", about="All signed PDFs in one ZIP.", prepare=ExportState.build_zip)


def _client(principal: str) -> TestClient:
    async def who(request):
        return principal

    patcher = mock.patch.object(session, "_request_principal", who)
    patcher.start()
    return TestClient(session.transformer(Starlette()))


def _session(steps, user="anna"):
    async def scenario():
        async with testing.Harness(user=user) as h:
            await h.open_tab("/exports")
            return await steps(h)

    return asyncio.run(scenario())


async def _prepared(h):
    await (await h.send(ExportState, "build_zip")).wait_all()
    await (await h.send(OutcomeView, "load", key=KEY))
    return dict((await h._state(OutcomeView)).endings).get(KEY)


class TestCluster01gv_Export(SimpleTestCase):
    """Cluster 1gv: ui.export."""

    def setUp(self):
        workspace.clear()
        private.clear()
        MODE["fail"] = False
        self.dir = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": self.dir.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.dir.cleanup)
        self.addCleanup(mock.patch.stopall)

    def test_01_1333_the_card_as_built_and_what_is_refused(self):
        """
        Scenario 1.1333: ui.export draws one card from the job's outcome; misdeclared cards are refused
        Given: CARD over ExportState.build_zip (a job with workspace=)
        When: it is built in a section
        Then: the output has the title, the about line, Prepare (sending the job), Prepare again, Download (sending
              OutcomeView.download with the job's key), the progress words and Stop; refused: a job without
              workspace=, an action, an empty title
        """
        built = str(ui.section("Exports", CARD).build(Build(page="exports", route="/exports")))
        for words in ("Signed documents", "All signed PDFs in one ZIP.", "Prepare", "Prepare again", "Download",
                      "build_zip", "download", KEY, "Stop"):
            self.assertIn(words, built, words)
        for wrong in (dict(prepare=ExportState.plain), dict(prepare=ExportState.not_a_job)):
            with self.subTest(wrong=wrong), self.assertRaises(TypeError):
                ui.export("Signed documents", **wrong)
        with self.assertRaises(TypeError):
            ui.export("", prepare=ExportState.build_zip)

    def test_02_1334_prepared_then_downloaded_by_its_person_only(self):
        """
        Scenario 1.1334: the prepared file is kept with the outcome and offered by the card, not sent at the end
        Given: anna presses Prepare
        When: the job ends; the card reads the outcome; the outcome view is stored as Reflex stores it; anna presses
              Download
        Then: no download reached the browser when the job ended; the ending is done with the file's name and size;
              the stored state has neither; Download sends one link to the staged file, which serves anna the bytes
              and bob a 404
        """
        async def steps(h):
            ending = await _prepared(h)
            sent_at_end = [item for item in h.results if isinstance(item, results.Download)]
            stored = pickle.dumps((await h._state(OutcomeView)).__getstate__())
            await (await h.send(OutcomeView, "download", key=KEY))
            return ending, sent_at_end, stored, [item for item in h.results if isinstance(item, results.Download)]

        ending, sent_at_end, stored, downloads = _session(steps)
        self.assertEqual(sent_at_end, [], "the file waits on the card")
        self.assertEqual(ending["status"], "done")
        self.assertEqual(ending["file"], {"name": "signed.zip", "size": len(ZIP)})
        self.assertNotIn(b"signed.zip", stored)
        self.assertEqual(len(downloads), 1)
        link = downloads[0].url[downloads[0].url.index(workspace.FILES_PREFIX):]
        self.assertEqual(downloads[0].filename, "signed.zip")
        self.assertEqual(_client("anna").get(link).content, ZIP)
        self.assertEqual(_client("bob").get(link).status_code, 404)

    def test_03_1335_a_failure_in_words_and_prepare_again(self):
        """
        Scenario 1.1335: a failed preparation is said in its words; Prepare again prepares it
        Given: the job refuses "No signed documents yet."
        When: Prepare is pressed; then the job can, and Prepare again is pressed
        Then: the first ending is failed with those words and no file; the second is done with the file
        """
        MODE["fail"] = True

        async def steps(h):
            first = await _prepared(h)
            MODE["fail"] = False
            return first, await _prepared(h)

        first, second = _session(steps)
        self.assertEqual((first["status"], first["message"]), ("failed", "No signed documents yet."))
        self.assertNotIn("file", first)
        self.assertEqual((second["status"], second["file"]["name"]), ("done", "signed.zip"))

    def test_04_1336_a_file_that_has_gone_is_not_offered(self):
        """
        Scenario 1.1336: the card offers only a file that is still staged
        Given: the ZIP was prepared
        When: the file is removed from the area and the card reads again; Download is pressed anyway; then the area
              itself is dropped and the card reads again
        Then: the ending has no file and Download is refused "The file is no longer there. Prepare it again."; once
              the area is gone there is no ending at all (the card offers Prepare)
        """
        async def steps(h):
            await _prepared(h)
            area = workspace.find(EXPORTS.name, tab=h.token, owner="anna")
            area.remove_file("signed.zip")
            await (await h.send(OutcomeView, "load", key=KEY))
            removed = dict((await h._state(OutcomeView)).endings).get(KEY)
            await (await h.send(OutcomeView, "download", key=KEY))
            refused = [one.message for one in h.results if isinstance(one, results.Toast)]
            area.drop()
            await (await h.send(OutcomeView, "load", key=KEY))
            return removed, refused, dict((await h._state(OutcomeView)).endings).get(KEY)

        removed, refused, gone = _session(steps)
        self.assertEqual(removed["status"], "done")
        self.assertNotIn("file", removed)
        self.assertIn("The file is no longer there. Prepare it again.", refused)
        self.assertIsNone(gone)
