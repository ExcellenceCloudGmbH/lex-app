"""ui.opens and ui.asks: a raw Reflex component opens lex.ui's dialogs, confirmations and reviews.

Intent: a project moving a large page to lex.ui a part at a time keeps some components raw -- a toolbar of RFDS
buttons, a raw grid's row menu, a whole raw page -- and those must still open the lex.ui dialog that changes
something, with the same rules as a ui.button of the page: the dialog's check runs on the server first, a guarded
handler (a dialog's submit with a check, a confirmation with ticks, a reviewed job) runs only from its dialog, never
from an event sent straight, and the use counts in the plain/guarded registries as the button would. The dialog is
drawn by lex.ui beside the page, under an id the same in every build. A regression leaves the dialog off the page,
lets a raw event run a guarded handler unchecked, lets a guarded handler be shared with a plain use, or loses the
dialog in a production process that builds a raw page only when a tab first opens it.
Cluster 1gz -- scenarios 1.1357-1.1360. Type: U.
Covers: lex/lex_app/reflex/ui/pages/raw.py (opens, asks, building, page_body), lex/lex_app/reflex/ui/pages/declare.py
(_page_kind, dashboard), lex/lex_app/reflex/shell.py (lex_page: page, raw_page), lex/lex_app/reflex/ui/pages/vocab.py
(Button.click), lex/lex_app/reflex/ui/review.py (plain, guard), lex/lex_app/reflex/ui/state.py (ui_dialog,
ui_dialog_submit, ui_ask, ui_confirm), lex/lex_app/reflex/ui/pages/jobparts.py (ReviewView.open, confirm).
Run: python -m lex pytest lex/test_project/tests/init/test_1gz_ui_raw_opens_asks.py -v
"""

from __future__ import annotations

import asyncio
import re
from unittest.mock import patch

import pytest
import reflex as rx
import rfds
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex import shell
from lex.lex_app.reflex.ui import handlers, leave, private, review, testing, workspace
from lex.lex_app.reflex.ui.pages import declare, dialogs
from lex.lex_app.reflex.ui.pages import forms as page_forms
from lex.lex_app.reflex.ui.pages.jobparts import ReviewView
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

DONE: list = []
REFUSALS: list = []


class RawTools(ui.State):
    """A guarded dialog, a confirmation with a tick, a plain question, a dialog asking a value, a reviewed job."""

    @ui.action
    def may_edit(self, key: int):
        if key == 9:
            raise ui.Refuse("This entry is locked.")

    @ui.action
    def set_amount(self, key: int, values):
        DONE.append(("amount", key, values["amount"]))

    @ui.action
    def purge(self, key: int):
        DONE.append(("purge", key))

    @ui.action
    def close(self, key: int):
        DONE.append(("close", key))

    @ui.action
    def rename(self, key: int, values):
        DONE.append(("rename", key, values["name"]))

    @ui.action
    def touch(self, key: int):
        DONE.append(("touch", key))

    @ui.action
    def wipe(self, key: int):
        DONE.append(("wipe", key))

    def _summary(self, *args):
        return [ui.fact("Plan", "P-1")]

    @ui.job(confirm=ui.review("Send the plan", summary="_summary"))
    def send(self, plan: str):
        DONE.append(("send", plan))


AMOUNT = ui.dialog("Change the amount", fields=[ui.field("amount", kind="number", required=True)],
                   submit=RawTools.set_amount, check=RawTools.may_edit)


def raw_toolbar():
    """A toolbar written in raw RFDS, inside the page function: each button opens lex.ui's dialog."""
    return rx.hstack(
        rfds.button("Change", on_click=ui.opens(AMOUNT, 1)),
        rfds.button("Purge", on_click=ui.asks(RawTools.purge, 3, label="Purge", confirm=ui.confirm(
            "Purge this entry?", acknowledge=["I exported it"]))),
        rfds.button("Close", on_click=ui.asks(RawTools.close, 2, confirm="Close this entry?")),
        rfds.button("Rename", on_click=ui.asks(RawTools.rename, 5, ask=[ui.field("name", required=True)])),
        rfds.button("Send", on_click=ui.asks(RawTools.send, "P-1")),
    )


def raw_page():
    """A raw lex_page: RFDS components only, one of them opening the guarded dialog."""
    return rfds.card(rfds.button("Change", on_click=ui.opens(AMOUNT, 7)), title="Raw")


def _ids(text: str) -> dict:
    """The dialogs the events name, by kind: {"dialog": [...], "ask": [...], "review": [...]}."""
    found: dict = {"dialog": [], "ask": [], "review": []}
    for one in re.findall(r'\["dialog"\] : "([^"]+)"', text):
        kind = re.search(r"-(dialog|ask|review)-", one).group(1)
        if one not in found[kind]:
            found[kind].append(one)
    return found


class TestCluster01gz_RawOpensAsks(SimpleTestCase):
    """Cluster 1gz: raw components open lex.ui's dialogs."""

    def setUp(self):
        review.clear()
        workspace.clear()
        private.clear()
        DONE.clear()
        for target in (patch.dict(declare._DECLARED, clear=True), patch.dict(handlers._PAGES),
                       patch.object(shell, "_NAV", [])):
            target.start()
            self.addCleanup(target.stop)
        self.pages: list = []
        added = patch.object(rx, "page", lambda **kwargs: (lambda fn: self.pages.append((kwargs, fn)) or fn))
        added.start()
        self.addCleanup(added.stop)

    def _page(self) -> tuple:
        @ui.page("/t1gz/tools")
        def raw_tools():
            return ui.record(title="Tools", sections=[ui.section("Entry", ui.custom_block(
                raw_toolbar(), reason="A toolbar the reviewed project keeps in raw RFDS for now."))])

        declare.finalize()
        body = dict((kwargs["route"], fn) for kwargs, fn in self.pages)["/t1gz/tools"]
        return body, body()

    def test_01_1357_a_raw_component_opens_lex_ui_dialogs_placed_beside_the_page(self):
        """
        Scenario 1.1357: ui.opens and ui.asks on a @ui.page
        Given: a page whose section holds a raw RFDS toolbar (a ui.custom_block) made in the page function: a button
               opening a guarded ui.dialog, one asking with ui.confirm(acknowledge=), one with a plain question, one
               asking a value, one starting a reviewed job
        When: lex-app registers the page and builds it, twice
        Then: the events name one dialog each (ui_dialog, ui_ask, the review's open) under ids of the page's name; the
              dialogs themselves are on the page (their titles, the question, the review's form); the ids are the same
              in the second build and the server finds each dialog by them; a raw part's Change dialog opens and its
              check refuses a locked entry as a ui.button's would
        """
        _, first = self._page()
        text = str(first)
        ids = _ids(text)
        self.assertEqual((len(ids["dialog"]), len(ids["ask"]), len(ids["review"])), (1, 3, 1), ids)
        self.assertTrue(all(one.startswith("raw-tools-") for kind in ids.values() for one in kind), ids)
        for words in ("Change the amount", "Purge this entry?", "Close this entry?", "I exported it", "Send"):
            with self.subTest(words=words):
                self.assertIn(words, text)
        self.assertIs(dialogs.registered(ids["dialog"][0]), AMOUNT)
        self.assertEqual(page_forms.acknowledged(ids["ask"][0])[1], 1, "the confirmation's one box")
        again = _ids(str(self.pages[0][1]()))
        self.assertEqual(again, ids, "built again: the same ids")
        self.assertIs(dialogs.registered(ids["dialog"][0]), AMOUNT, "registered again after the rebuild forgot it")

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/t1gz/tools")
                await (await h.send(State, "ui_dialog", dialog=ids["dialog"][0], args=[9]))
                locked = (await h._state(State)).ui_asking
                await (await h.send(State, "ui_dialog", dialog=ids["dialog"][0], args=[1]))
                return locked, (await h._state(State)).ui_asking, [one.message for one in h.results
                                                                   if hasattr(one, "tone")]

        locked, opened, toasts = asyncio.run(scenario())
        self.assertEqual(locked, "", "the check refused: the dialog stays closed")
        self.assertIn("This entry is locked.", toasts)
        self.assertEqual(opened, ids["dialog"][0])

    def test_02_1358_the_server_rules_are_the_buttons(self):
        """
        Scenario 1.1358: what runs, and what a raw event sent straight runs
        Given: the page of 1.1357
        When: the Change dialog is opened and sent; Purge's confirmation is sent without and with its tick; the review
              is opened and confirmed; then set_amount, purge and send are sent straight for other values, as a
              hand-written raw on_click would send them
        Then: the dialog's submit runs with the values held for it; the confirmation runs purge once ticked; the review
              runs the job once; each straight event runs nothing and is refused as no longer current (the same values
              again would be a second press of what was confirmed: ignored)
        """
        _, first = self._page()
        ids = _ids(str(first))
        job = handlers.load_id(RawTools.send)

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/t1gz/tools")
                await (await h.send(State, "ui_dialog", dialog=ids["dialog"][0], args=[1]))
                await (await h.send(State, "ui_dialog_submit", dialog=ids["dialog"][0], values={"amount": "12"}))
                await asyncio.sleep(0.05)
                await (await h.send(State, "ui_ask", dialog=ids["ask"][0], args=[3]))
                await (await h.send(State, "ui_confirm", dialog=ids["ask"][0], values={}))
                unticked = list(DONE)
                await (await h.send(State, "ui_confirm", dialog=ids["ask"][0], values={"ack_0": "on"}))
                await asyncio.sleep(0.05)
                await (await h.send(ReviewView, "open", dialog=ids["review"][0], job=job, args=["P-1"])).wait_all()
                await asyncio.sleep(0.05)
                await (await h.send(ReviewView, "confirm", values={})).wait_all()
                await asyncio.sleep(0.2)
                ran = list(DONE)
                await (await h.send(RawTools, "set_amount", key=2, values={"amount": "99"}))
                await (await h.send(RawTools, "purge", key=4))
                await (await h.send(RawTools, "send", plan="P-2")).wait_all()
                await asyncio.sleep(0.1)
                return unticked, ran, list(DONE), [one.message for one in h.results if hasattr(one, "tone")]

        unticked, ran, after, toasts = asyncio.run(scenario())
        self.assertEqual(unticked, [("amount", 1, 12)], "without its tick the confirmation runs nothing")
        self.assertEqual(ran, [("amount", 1, 12), ("purge", 3), ("send", "P-1")])
        self.assertEqual(after, ran, "a raw event sent straight runs no guarded handler")
        self.assertEqual(sum("no longer current" in one for one in toasts), 3, toasts)

    def test_03_1359_a_raw_use_counts_as_the_button_would(self):
        """
        Scenario 1.1359: the registries, and the refusals
        Given: actions used from raw components
        When: ui.asks with a plain question uses one, then a ui.button guards it with ui.confirm(acknowledge=); ui.asks
              guards another with ticks, then a plain ui.button uses it; ui.asks with nothing to ask; ui.opens of
              something that is no dialog; ui.opens and ui.asks called outside a page being built; a reviewed job
              given a question too
        Then: the guard after a plain use and the plain use after a guard are refused as for two ui.buttons; the rest
              are refused naming what to write; a reviewed job gets its review, never a second question
        """

        @ui.page("/t1gz/uses")
        def uses():
            return ui.record(title="Uses", sections=[ui.section("Raw", ui.custom_block(rx.hstack(
                rfds.button("Touch", on_click=ui.asks(RawTools.touch, 1, confirm="Touch this entry?")),
                rfds.button("Wipe", on_click=ui.asks(RawTools.wipe, 1, confirm=ui.confirm(
                    "Wipe this entry?", acknowledge=["I exported it"])))), reason="Raw buttons."))])

        declare.finalize()
        with self.assertRaises(TypeError) as guarded_after:
            ui.button("Touch", RawTools.touch, 1, confirm=ui.confirm("Touch it?", acknowledge=["Sure"]))
        self.assertIn("a guarded handler is never shared", str(guarded_after.exception))
        with self.assertRaises(TypeError) as plain_after:
            ui.button("Wipe", RawTools.wipe, 1)
        self.assertIn("runs only from its confirmation", str(plain_after.exception))
        with self.assertRaises(TypeError) as nothing:
            ui.asks(RawTools.close, 1)
        self.assertIn("has nothing to ask", str(nothing.exception))
        with self.assertRaises(TypeError) as not_a_dialog:
            ui.opens(RawTools.close, 1)
        self.assertIn("ui.opens() takes a ui.dialog", str(not_a_dialog.exception))
        for call in (lambda: ui.opens(AMOUNT, 1), lambda: ui.asks(RawTools.close, 1, confirm="Close it?")):
            with self.subTest(call=call), self.assertRaises(TypeError) as outside:
                call()
            self.assertIn("while lex-app builds a page", str(outside.exception))

        @ui.page("/t1gz/both")
        def both():
            return ui.record(title="Both", sections=[ui.section("Raw", ui.custom_block(rfds.button(
                "Send", on_click=ui.asks(RawTools.send, "P-1", confirm="Send it?")), reason="A raw button."))])

        with self.assertRaises(ui.PageError) as twice:
            declare.finalize()
        self.assertIn("its job is reviewed", str(twice.exception))

    def test_04_1360_a_raw_page_places_and_registers_its_dialogs_wherever_it_is_built(self):
        """
        Scenario 1.1360: a raw lex_page
        Given: a raw lex_page whose RFDS button opens the guarded dialog with ui.opens
        When: Reflex compiles it (the page function lex-app hands it); and, in a process that never compiles, a tab
              first opens it (lex-app learns the page then) after nothing was registered
        Then: the dialog is placed after the page's body; its id is named for the page; the learning build registers
              it again under the same id, so the server finds it and its check runs
        """
        shell.lex_page("/t1gz/raw", title="Raw")(raw_page)
        compiled = dict((kwargs["route"], fn) for kwargs, fn in self.pages)["/t1gz/raw"]
        text = str(compiled())
        ident = _ids(text)["dialog"][0]
        self.assertTrue(ident.startswith("raw-page-dialog-"), ident)
        self.assertIn("Change the amount", text)
        dialogs._OPENED.clear()                 # another process: nothing built, nothing registered
        leave._PAGES.pop("/t1gz/raw", None)
        self.assertIsNotNone(leave.page("/t1gz/raw"), "learned when a tab first opens it")
        self.assertIs(dialogs.registered(ident), AMOUNT)
