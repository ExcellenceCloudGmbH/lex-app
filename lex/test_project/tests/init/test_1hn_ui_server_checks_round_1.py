"""lex.ui final review, fix batch B3, fix round 1: checks decide by what happened, in their own body.

Intent: a file field's `check=` takes a file only when it returns `None`; a sentence, an empty sentence or a
`ui.Refuse` -- returned or raised, with words or without -- refuses it, in its words or lex-app's standard sentence,
and a raised refusal is a refusal, not a crash. A dialog's check decides in its own body: one that hands on to another
handler keeps the dialog closed (that handler would only run after the dialog opened), says so and logs it. A check
that ran nothing has not passed, whatever `ui_failed` holds. A regression takes a file its check refused, shows a
refusal as a failed check, opens a dialog whose check handed its decision on, or opens one whose check never ran.
Cluster 1hn -- scenarios 1.1462-1.1464. Type: I.
Covers: lex/lex_app/reflex/ui/uploads.py (receive's finish_check), lex/lex_app/reflex/ui/handlers.py (run_check,
_handed_on), lex/lex_app/reflex/ui/state.py (ui_dialog, ui_dialog_submit).
Run: python -m lex pytest lex/test_project/tests/init/test_1hn_ui_server_checks_round_1.py -v
"""

from __future__ import annotations

import logging
import os
import pathlib
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from lex import ui
from lex.lex_app.reflex.ui import handlers, runs
from lex.lex_app.reflex.ui.state import State
from lex.test_project.tests.init.test_1hm_ui_server_checks import DONE, STALE, STANDARD, _Backend, _toasts

pytestmark = pytest.mark.init

PDF = b"%PDF-1.7\n" + b"x" * 2_000


def scan_check(name, head):
    """The project's file check, by the file's name: a.pdf is taken; the others are refused in four ways."""
    if name == "b.pdf":
        return ui.Refuse("", title="Not a PDF")
    if name == "c.pdf":
        return ""
    if name == "d.pdf":
        raise ui.Refuse("This scan is not signed.")
    if name == "e.pdf":
        return ui.Refuse("")
    return None


class ScanDesk(ui.State):
    @ui.action
    def send(self, values):
        DONE.append(("send", values["scan"].name))


class RulesDesk(ui.State):
    """A shared rule, written as a handler of its own."""

    @ui.action
    def may_edit(self, key: int):
        raise ui.Refuse("The ledger is closed.")


class HandOnDesk(ui.State):
    """A dialog whose check hands its decision on to the shared rule."""

    @ui.action
    def check_edit(self, key: int):
        return RulesDesk.may_edit(key)

    @ui.action
    def set_amount(self, key: int, values):
        DONE.append(("amount", key, values["amount"]))


AMOUNT = ui.dialog("Change the amount", fields=[ui.field("amount", kind="number", required=True)],
                   submit=HandOnDesk.set_amount, check=HandOnDesk.check_edit)


class NothingDesk(ui.State):
    """A dialog whose check is also a form's submit: sent without the form's values, it runs nothing."""

    @ui.action
    def may_rename(self, values=None):
        pass

    @ui.action
    def rename(self, values):
        DONE.append(("rename", values["name"]))


RENAME = ui.dialog("Rename", fields=[ui.field("name", required=True)], submit=NothingDesk.rename,
                   check=NothingDesk.may_rename)


def hand_on_home():
    return ui.record(title="Ledger", sections=[ui.section("Entry", ui.button("Change the amount", 7, opens=AMOUNT))])


def rename_home():
    return ui.record(title="Names", sections=[ui.section("Name", ui.button("Rename", opens=RENAME))])


class TestCluster01hn_ChecksRound1(_Backend):
    """Cluster 1hn: B3 fix round 1."""

    def setUp(self):
        super().setUp()
        from lex.lex_app.reflex.ui import review

        review.guard(HandOnDesk.set_amount, "dialog", HandOnDesk.check_edit)
        review.guard(NothingDesk.rename, "dialog", NothingDesk.may_rename)

    # -- 1.1462 -----------------------------------------------------------------------------------------------------
    def test_01_1462_a_file_check_takes_a_file_only_when_it_returns_none(self):
        """
        Scenario 1.1462: a file field's check= returning or raising a refusal
        Given: a form whose file field's check takes a.pdf (None), returns ui.Refuse("", title="Not a PDF") for
               b.pdf, "" for c.pdf, raises ui.Refuse("This scan is not signed.") for d.pdf and returns ui.Refuse("")
               for e.pdf
        When: the app starts and each file is dropped in turn
        Then: only a.pdf is staged; b.pdf is refused with its title, c.pdf and e.pdf with lex-app's standard
              sentence, d.pdf with its own words -- as a refusal, nothing logged as a failed check
        """
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        target = patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": str(pathlib.Path(folder.name) / "ws")})
        target.start()
        self.addCleanup(target.stop)

        @ui.page("/t1hn/scan")
        def scan():
            return ui.form(title="Send a scan", submit=ScanDesk.send,
                           fields=[ui.field("scan", kind="file", accept=[".pdf"], check=scan_check)])

        self._start()
        field = f"{runs.key_of(ScanDesk.send)}|scan"            # where the field's message is kept
        held = f"{handlers.load_id(ScanDesk.send)}|scan"         # where its staged files are listed

        async def steps_of(h):
            seen = {}
            for name in ("b.pdf", "c.pdf", "d.pdf", "e.pdf", "a.pdf"):
                await h.upload(ScanDesk.send, "scan", {name: PDF})
                state = await h._state(State)
                staged = [one["name"] for one in dict(state.ui_uploads).get(held, [])]
                seen[name] = (staged, dict(state.ui_invalid).get(field))
            return seen

        with self.assertNoLogs("lex.lex_app.reflex.ui.uploads", level=logging.ERROR):
            _h, seen = self._session(steps_of, route="/t1hn/scan")
        self.assertEqual(seen["b.pdf"], ([], "Not a PDF"))
        self.assertEqual(seen["c.pdf"], ([], STANDARD))
        self.assertEqual(seen["d.pdf"], ([], "This scan is not signed."))
        self.assertEqual(seen["e.pdf"], ([], STANDARD))
        self.assertEqual(seen["a.pdf"], (["a.pdf"], None))

    # -- 1.1463 -----------------------------------------------------------------------------------------------------
    def test_02_1463_a_check_that_hands_its_decision_on_keeps_the_dialog_closed(self):
        """
        Scenario 1.1463: a dialog's check that hands on to another handler, in a production backend
        Given: main()'s Amount dialog, whose check returns RulesDesk.may_edit(key) -- a handler that refuses
        When: the app starts, Amount is pressed, then its submit and its dialog submit are sent straight
        Then: the dialog stays closed with lex-app's standard refusal; the handed-on handler is not run; one error
              names the check and the handler; nothing is saved
        """
        amount, = self._compiled(ui.dashboard(hand_on_home), AMOUNT)
        self._start(structure=SimpleNamespace(main=ui.dashboard(hand_on_home), __name__="t1hn_structure"))

        async def steps_of(h):
            await (await h.send(State, "ui_dialog", dialog=amount, args=[7])).wait_all()
            opened = (await h._state(State)).ui_asking
            await (await h.send(State, "ui_dialog_submit", dialog=amount, values={"amount": "5"})).wait_all()
            await (await h.send(HandOnDesk, "set_amount", key=7, values={"amount": "6"})).wait_all()
            return opened

        with self.assertLogs("lex.lex_app.reflex.ui.handlers", level=logging.ERROR) as logged:
            h, opened = self._session(steps_of)
        self.assertEqual(opened, "", "a check that hands its decision on has not passed")
        self.assertIn((STANDARD, "warning"), _toasts(h))
        self.assertNotIn("The ledger is closed.", [o.message for o in h.outcomes], "the hand-on is not run")
        self.assertIn(STALE, [o.message for o in h.outcomes])
        self.assertEqual(DONE, [])
        said = "\n".join(logged.output)
        self.assertIn("HandOnDesk.check_edit", said)
        self.assertIn("RulesDesk.may_edit", said)

    # -- 1.1464 -----------------------------------------------------------------------------------------------------
    def test_03_1464_a_check_that_ran_nothing_keeps_the_dialog_closed(self):
        """
        Scenario 1.1464: a dialog's check that runs nothing (no refusal is written anywhere)
        Given: main()'s Rename dialog, whose check is also a form's submit with a required field: pressed from the
               dialog's button it is sent without the form's values, so its receive stops it and its body never runs
        When: the app starts and Rename is pressed
        Then: the dialog stays closed -- passing means the check's body ran and ended done, not that no failure was
              written; nothing is renamed
        """
        @ui.page("/t1hn/names")
        def names():
            return ui.form(title="Names", submit=NothingDesk.may_rename, fields=[ui.field("why", required=True)])

        rename, = self._compiled(ui.dashboard(rename_home), RENAME)
        self._start(structure=SimpleNamespace(main=ui.dashboard(rename_home), __name__="t1hn_rename"))

        async def steps_of(h):
            await (await h.send(State, "ui_dialog", dialog=rename, args=[])).wait_all()
            state = await h._state(State)
            return state.ui_asking, dict(state.ui_failed).get(runs.key_of(NothingDesk.may_rename))

        _h, (opened, failed) = self._session(steps_of)
        self.assertIsNone(failed, "the check wrote no failure: the old text test would have opened the dialog")
        self.assertEqual(opened, "", "a check that ran nothing has not passed")
        self.assertEqual(DONE, [])


