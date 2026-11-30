"""ui.embed takes any lex.ui part, with what it needs: its dialogs, its working line, a place for its lines and steps.

Intent: a raw page moved to lex.ui a part at a time needs single parts -- key figures, a notice, a help mark, a
button that asks first, an outcome, a queue's table, an export card, a form, steps -- without wrapping each in a
titled section, and each must work as on a lex.ui page: the dialog its button opens is placed with it, an
exclusive handler's working line shows, and in a raw lex_page (whose address lex-app knows) the lines of an
embedded section's handler show in the section, and steps keep the open one in the address. A regression refuses a
part, drops its dialog, turns lines with a place into toasts, or loses the step's address.
Cluster 1ha -- scenarios 1.1361-1.1364. Type: U.
Covers: lex/lex_app/reflex/ui/pages/declare.py (embed), lex/lex_app/reflex/ui/pages/raw.py (address, page_body),
lex/lex_app/reflex/ui/pages/parts.py (Build.address), lex/lex_app/reflex/ui/pages/vocab.py (slot, page_built,
has_slot), lex/lex_app/reflex/ui/pages/steps.py (Steps on an embed's address), lex/lex_app/reflex/ui/handlers.py
(_lines_shown).
Run: python -m lex pytest lex/test_project/tests/init/test_1ha_ui_embed_any_part.py -v
"""

from __future__ import annotations

import asyncio
from unittest.mock import patch

import pytest
import reflex as rx
import rfds
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex import shell
from lex.lex_app.reflex.ui import handlers, runs, testing
from lex.lex_app.reflex.ui.pages import steps, vocab
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

EMBED_WS = ui.workspace("t1ha-files")


class EmbedParts(ui.State):
    """What the embedded parts read and run."""

    count: int = 3
    note: str = ""

    @ui.rows
    def items(self):
        return [{"id": 1, "name": "One"}, {"id": 2, "name": "Two"}]

    @ui.queue(rows="items")
    def send_each(self, row):
        return "sent"

    @ui.job(workspace=EMBED_WS)
    def prepare(self):
        return ui.download(file=self.workspace(EMBED_WS).stage_file("list.txt", b"one"))

    @ui.action
    def close(self, key: int):
        return None

    @ui.action
    def save(self, values):
        self.note = values["note"]

    @ui.job(exclusive=True)
    def rebuild(self):
        return None

    @ui.action
    def check(self):
        return ui.lines(ui.line("Two rows have no date.", tone="warning"))


def _parts() -> dict:
    return {
        "button": ui.button("Close", EmbedParts.close, 1, confirm="Close this entry?"),
        "menu": ui.menu("More", [ui.button("Close", EmbedParts.close, 2, confirm="Close the second entry?")]),
        "stats": ui.stats([ui.stat("Entries", EmbedParts.count), ui.stat("Open", EmbedParts.count)]),
        "stat": ui.stat("Entries", EmbedParts.count),
        "message": ui.message("Imports run at night."),
        "note": ui.note("Figures in thousands."),
        "help": ui.help("Net of fees."),
        "outcome": ui.outcome(EmbedParts.prepare),
        "queue_table": ui.queue_table(EmbedParts.send_each, columns=["name"]),
        "export": ui.export("Entry list", prepare=EmbedParts.prepare),
        "cards": ui.cards(EmbedParts.items, title="name"),
        "form": ui.form(title="Note", fields=[ui.field("note")], submit=EmbedParts.save),
    }


class TestCluster01ha_EmbedAnyPart(SimpleTestCase):
    """Cluster 1ha: ui.embed of any part."""

    def setUp(self):
        self.pages: list = []
        for target in (patch.object(shell, "_NAV", []),
                       patch.object(rx, "page", lambda **kwargs: (lambda fn: self.pages.append((kwargs, fn)) or fn))):
            target.start()
            self.addCleanup(target.stop)

    def test_01_1361_every_part_embeds_and_page_kinds_and_dialogs_are_refused(self):
        """
        Scenario 1.1361: what ui.embed takes
        Given: a button that asks, a menu, key figures, a figure, a notice, a note, a help mark, a job's outcome, a
               queue's table, an export card, cards and a form
        When: each is embedded in a page that lex-app does not build
        Then: each becomes a component; a ui.record is refused (a page kind) and a ui.dialog is refused pointing to
              ui.opens
        """
        for name, part in _parts().items():
            with self.subTest(part=name):
                self.assertIsInstance(ui.embed(part, name=f"t1ha-{name}"), rx.Component)
        with self.assertRaises(TypeError) as kind:
            ui.embed(ui.record(title="Whole", sections=[ui.section("A", ui.text("a"))]))
        self.assertIn("a whole page kind", str(kind.exception))
        with self.assertRaises(TypeError) as dialog:
            ui.embed(ui.dialog("About", ui.text("Plans are sent at night.")))
        self.assertIn("ui.opens(EDIT)", str(dialog.exception))

    def test_02_1362_an_embed_places_its_dialogs_and_its_working_line(self):
        """
        Scenario 1.1362: what a part needs, inside the embed
        Given: a button asking a question, a menu entry asking another, a form, and a section whose button runs an
               exclusive job
        When: each is embedded
        Then: the question's dialog is in the embed, the menu entry's too; the form's submit and field are drawn; the
              exclusive part has the working line ("... is running. Try again when it has finished.")
        """
        parts = _parts()
        self.assertIn("Close this entry?", str(ui.embed(parts["button"], name="t1ha-b")))
        self.assertIn("Close the second entry?", str(ui.embed(parts["menu"], name="t1ha-m")))
        form = str(ui.embed(parts["form"], name="t1ha-f"))
        self.assertIn('"note"', form)
        working = str(ui.embed(ui.section("Rebuild", ui.button("Rebuild", EmbedParts.rebuild)), name="t1ha-x"))
        self.assertIn("{words} is running. Try again when it has finished.", working)
        self.assertIn("ui_exclusive", working)
        plain = str(ui.embed(ui.section("Rebuild", ui.button("Close", EmbedParts.close, 1)), name="t1ha-y"))
        self.assertNotIn("{words} is running. Try again when it has finished.", plain, "only with an exclusive part")

    def test_03_1363_lines_of_an_embedded_section_show_in_a_raw_lex_page(self):
        """
        Scenario 1.1363: a place for ui.lines
        Given: a raw lex_page embedding a section whose button runs an action that says a warning line; and the same
               section embedded where lex-app builds no page
        When: the raw page is built; a tab opens it and presses the button; another tab on an unknown page does too
        Then: the raw page's address has a place for the action's lines, the embed elsewhere none; on the raw page the
              line is written for the page (ui_lines), elsewhere it is a toast
        """

        def lines_page():
            return rfds.card(ui.embed(ui.section("Checks", ui.button("Check", EmbedParts.check)), name="t1ha-checks"),
                             title="Checks")

        shell.lex_page("/t1ha/lines", title="Checks")(lines_page)
        dict((kwargs["route"], fn) for kwargs, fn in self.pages)["/t1ha/lines"]()
        key = runs.key_of(EmbedParts.check)
        self.assertTrue(vocab.has_slot("/t1ha/lines", key))
        ui.embed(ui.section("Checks", ui.button("Check", EmbedParts.check)), name="t1ha-elsewhere")
        self.assertFalse(vocab.has_slot("/t1ha/elsewhere", key))

        async def press(page: str):
            async with testing.Harness(user="anna", token=f"tab-{page}") as h:
                await h.open_tab(page)
                await (await h.send(State, "ui_open", page=page))
                await (await h.send(EmbedParts, "check"))
                await asyncio.sleep(0.05)
                held = dict((await h._state(State)).ui_lines).get(key, [])
                return held, [one.message for one in h.results if hasattr(one, "tone")]

        held, toasts = asyncio.run(press("/t1ha/lines"))
        self.assertEqual(held, [{"tone": "warning", "text": "Two rows have no date."}])
        self.assertNotIn("Two rows have no date.", toasts)
        held, toasts = asyncio.run(press("/t1ha/elsewhere"))
        self.assertEqual(held, [])
        self.assertIn("Two rows have no date.", toasts)

    def test_04_1364_steps_embedded_in_a_raw_page_keep_their_step_in_its_address(self):
        """
        Scenario 1.1364: ui.steps in ui.embed
        Given: steps embedded in a raw lex_page, and the same steps embedded where lex-app builds no page
        When: the raw page is built; the other embed is built
        Then: the raw page's steps are known under its address (their ids, the query word); the other is refused
              naming a raw lex_page as the way
        """
        walk = ui.steps([ui.step("Choose", body=[ui.text("Pick a file.")]),
                         ui.step("Check", body=[ui.text("Look it over.")])])

        def steps_page():
            return rfds.card(ui.embed(walk, name="t1ha-steps"), title="Import")

        shell.lex_page("/t1ha/steps", title="Import")(steps_page)
        dict((kwargs["route"], fn) for kwargs, fn in self.pages)["/t1ha/steps"]()
        spec = steps.of("/t1ha/steps")
        self.assertEqual((spec.ids, spec.query), (("choose", "check"), "step"))
        with self.assertRaises(ui.PageError) as nowhere:
            ui.embed(ui.steps([ui.step("Choose", body=[ui.text("a")]), ui.step("Check", body=[ui.text("b")])]),
                     name="t1ha-nowhere")
        self.assertIn("raw `lex_page`", str(nowhere.exception))
        self.assertIsNone(handlers.page_of("/t1ha/nowhere"))
