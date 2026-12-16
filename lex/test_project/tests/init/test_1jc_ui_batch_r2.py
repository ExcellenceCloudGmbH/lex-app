"""lex.ui batch R part 2: a leave question on a part's form, a finding that stays at a row, headings and zebra rows,
rows lists shown by the server and a dialog shared by several of them.

Intent: a form that is a part of a page (``ui.fields``) must be able to ask "Leave without sending?" as a page form
does, without a second page heading (G91). A row of ``ui.field_rows`` must be able to carry a finding the server
worked out -- drawn at the row like a problem, as long as the last send left none there -- that stays until the
server drops it (G93). Rows must be able to show column headings and zebra stripes, the stripe a colour of the
look's token module in both modes, readable under the rows' words (G94). A rows list must be able to be shown or
hidden by a state value the server reads at the send -- a hidden list sends and checks nothing -- and one dialog
must be able to serve dialog rows of several rows lists, its key checked against the lists the state holds now, so
sections the project defines at run time work (G95).

Data in these tests is invented (an event's set-up: venues, catering, helpers). Cluster 1jc -- scenarios
1.2164-1.2170. Type: U (Reflex's own event processor through ui.testing; parts built; the browser's expressions run
by node).
Covers: lex/lex_app/reflex/ui/pages/forms.py (``fields(guard=)``, ``field_rows(headings=, zebra=, visible=)``, a
row's ``"finding"``), lex/lex_app/reflex/ui/forms.py (``server_rows``, ``check``), lex/lex_app/reflex/ui/picks.py
(a handler of several rows lists' buttons), lex/lex_app/reflex/ui/pages/dialogs.py (a dialog opened from several
rows lists), lex/lex_app/reflex/look.py (``stripe``), docs_site/content/let-people-act/forms.md.
Run: python -m lex pytest lex/test_project/tests/init/test_1jc_ui_batch_r2.py -v
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import results, testing
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

SAVED: list = []
ROOT = Path(__file__).resolve().parents[4]


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _toasts(h) -> list:
    return [one.message for one in h.results if isinstance(one, results.Toast)]


def _session(steps, route, token="tab-jc"):
    async def scenario():
        async with testing.Harness(user="anna", token=token) as h:
            await h.open_tab(route)
            await (await h.send(State, "ui_open", page=route)).wait_all()
            return await steps(h)

    return asyncio.run(scenario())


def _node(script: str) -> str:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    return subprocess.run([node, "-e", script], capture_output=True, text=True, check=True, timeout=30).stdout.strip()


def _idents(text: str) -> list:
    found = re.findall(r'ui_dialog", \(\{ \["dialog"\] : "([^"]+)"', text)
    assert found, "a row's button opens its dialog through State.ui_dialog"
    return list(dict.fromkeys(found))


# -- G91: the leave question on a part's form ------------------------------------------------------------------------

class JcVenue(ui.State):
    """A venue's settings, a section of the event's page."""

    @ui.action
    def save_venue(self, values):
        SAVED.append(("venue", values["hall"]))

    @ui.job
    def check_venue(self, values):
        SAVED.append(("checked", values["hall"]))


class TestCluster01jc_FieldsGuard(SimpleTestCase):
    """1.2164: ui.fields(guard=)."""

    def test_1_2164_a_parts_form_asks_before_the_page_is_left_without_a_heading_of_its_own(self) -> None:
        """
        Scenario 1.2164: ui.fields([...], submit=..., guard=True / "save")
        Given: a venue section's form, built alone as a part
        When:  it is built with guard=True, with guard="save", with guard="save" on a job's form, and with guard="maybe"
        Then:  guard=True draws the leave question on that form ("Leave without sending?") and its navigation waits for
               the new snapshot (the form is guarded); guard="save" draws Save and continue, Discard, Back to editing;
               neither draws a page heading; a job's form with "save" is refused when built; "maybe" is refused
        """
        from lex.lex_app.reflex.ui import forms as receiving

        plain = _text(ui.fields([ui.field("hall")], submit=JcVenue.save_venue).build(
            Build(page="t1jc_plain", route="/t1jc/plain")))
        self.assertNotIn("Leave without sending?", plain)
        guarded = _text(ui.fields([ui.field("hall")], submit=JcVenue.save_venue, guard=True).build(
            Build(page="t1jc_venue", route="/t1jc/venue")))
        self.assertIn("Leave without sending?", guarded)
        self.assertIn("Keep editing", guarded)
        self.assertTrue(receiving.guarded(JcVenue.save_venue.fn))
        saving = _text(ui.fields([ui.field("hall")], submit=JcVenue.save_venue, guard="save").build(
            Build(page="t1jc_save", route="/t1jc/save")))
        for words in ("LexFormGuard", "Save and continue", "Discard", "Back to editing"):
            self.assertIn(words, saving)
        for text in (guarded, saving):
            self.assertNotIn("rfds-page-header", text)
            self.assertNotIn("rfds-page-title", text)
        with self.assertRaisesRegex(PageError, "guard"):
            ui.fields([ui.field("hall")], submit=JcVenue.check_venue, guard="save").build(
                Build(page="t1jc_job", route="/t1jc/job"))
        with self.assertRaises(TypeError):
            ui.fields([ui.field("hall")], submit=JcVenue.save_venue, guard="maybe")


# -- G93: a finding that stays at its row ----------------------------------------------------------------------------

class JcCatering(ui.State):
    """The catering's settings; the server found something about the headcount."""

    steps: list[dict] = [
        {"key": "headcount", "label": "Headcount", "kind": "number", "value": 120,
         "finding": "More than the hall seats."},
        {"key": "menu", "label": "Menu", "kind": "text", "value": "Buffet"},
    ]

    @ui.action
    def save_catering(self, values):
        SAVED.append(values["steps"])


CATERING = "/t1jc/catering"


class TestCluster01jc_Finding(SimpleTestCase):
    """1.2165: a row's "finding"."""

    def setUp(self) -> None:
        SAVED.clear()

    def test_1_2165_a_servers_finding_stays_at_its_row_until_a_problem_takes_its_place(self) -> None:
        """
        Scenario 1.2165: a ui.field_rows row with "finding": "More than the hall seats."
        Given: catering rows, the headcount carrying a finding the server worked out
        When:  the form is built; the browser's choice between a problem and a finding is run by node; the form is
               sent with good values; the state then holds a finding that is not a sentence and the form is sent
        Then:  every slot's error is that choice -- the last send's problem at the slot when there is one, else the
               row's finding, else nothing (a finding that is not text draws nothing); a finding does not stop a send;
               a finding that is not text, or longer than 300 characters, is dropped and the send goes on (R2-3)
        """
        from lex.lex_app.reflex.ui.pages import forms as page_forms

        text = _text(ui.form(title="Catering", submit=JcCatering.save_catering,
                             fields=[ui.field_rows("steps", JcCatering.steps)]).build(
            Build(page="t1jc_catering", route=CATERING)))
        self.assertIn(".finding", text)
        shown = _node(f"const pick = {page_forms.ROW_PROBLEM_JS};"
                      "console.log(JSON.stringify([pick('Enter a number.', 'More than the hall seats.'), "
                      "pick('', 'More than the hall seats.'), pick('', undefined), pick('', 5), pick(null, 'x')]));")
        self.assertEqual(json.loads(shown), ["Enter a number.", "More than the hall seats.", "", "", "x"])
        sent = {"steps.0.__key": "headcount", "steps.0": "120", "steps.1.__key": "menu", "steps.1": "Buffet"}

        async def steps(h):
            await (await h.send(JcCatering, "save_catering", values=sent)).wait_all()
            await h.set_fields(JcCatering, steps=[{"key": "headcount", "kind": "number", "value": 1, "finding": 5}])
            await (await h.send(JcCatering, "save_catering",
                                values={"steps.0.__key": "headcount", "steps.0": "1"})).wait_all()
            await h.set_fields(JcCatering, steps=[{"key": "headcount", "kind": "number", "value": 1,
                                                   "finding": "x" * 301}])
            await (await h.send(JcCatering, "save_catering",
                                values={"steps.0.__key": "headcount", "steps.0": "1"})).wait_all()

        _session(steps, CATERING)
        self.assertEqual(SAVED, [{"headcount": 120, "menu": "Buffet"}, {"headcount": 1}, {"headcount": 1}])


# -- G94: column headings and zebra rows -----------------------------------------------------------------------------

class JcHelpers(ui.State):
    """The helpers' shifts, each with its state beside it."""

    shifts: list[dict] = [
        {"key": "morning", "label": "Morning", "kind": "text", "value": "Kim", "state": "open"},
        {"key": "noon", "label": "Noon", "kind": "text", "value": "", "state": "open", "hidden": True},
        {"key": "evening", "label": "Evening", "kind": "text", "value": "Lee", "state": "done"},
    ]

    @ui.action
    def save_shifts(self, values):
        SAVED.append(values["shifts"])


class TestCluster01jc_HeadingsAndZebra(SimpleTestCase):
    """1.2166-1.2167: field_rows(headings=, zebra=); the look's stripe."""

    def test_1_2166_rows_show_column_headings_and_zebra_stripes_over_the_shown_rows(self) -> None:
        """
        Scenario 1.2166: ui.field_rows("shifts", ..., headings=["Shift", "State"], zebra=True)
        Given: shifts with their state beside them, one hidden by the server
        When:  the form is built; the stripe of each row is worked out by node; headings= names more or fewer
               columns than the rows draw; zebra= is a word
        Then:  the headings stand over their columns; each row has a stripe of the look's token, every second row
               shown striped (a hidden row counts for nothing); a wrong number of headings and a zebra= that is no
               True/False are refused when declared
        """
        from lex.lex_app.reflex.ui.pages import forms as page_forms

        text = _text(ui.form(title="Helpers", submit=JcHelpers.save_shifts, fields=[
            ui.field_rows("shifts", JcHelpers.shifts, headings=["Shift", "State"], zebra=True,
                          beside=lambda row: ui.status(row["state"]))]).build(Build(page="t1jc_helpers",
                                                                                     route="/t1jc/helpers")))
        self.assertIn("data-lex-rows-heading", text)
        self.assertIn("Shift", text)
        self.assertIn("State", text)
        self.assertIn("data-lex-rows-stripe", text)
        self.assertIn("var(--lex-stripe)", text)
        self.assertRegex(text, r'\["alignSelf"\] : "stretch"', "a band is as tall as its row's line")
        striped = _node(f"const stripe = {page_forms.STRIPE_JS};"
                        "const rows = [{}, {hidden: true}, {}, {}, {kind: 'dialog'}];"
                        "console.log(JSON.stringify([0, 1, 2, 3, 4].map((n) => stripe(rows, n))));")
        self.assertEqual(json.loads(striped), [False, False, True, False, True])
        one_column = _text(ui.form(title="Helpers", submit=JcHelpers.save_shifts, fields=[
            ui.field_rows("shifts", JcHelpers.shifts, headings=["Shift"])]).build(
            Build(page="t1jc_helpers_one", route="/t1jc/helpers-one")))
        self.assertIn("data-lex-rows-heading", one_column)
        self.assertNotIn("data-lex-rows-stripe", one_column)
        with self.assertRaises(TypeError):
            ui.field_rows("shifts", JcHelpers.shifts, headings=["Shift", "State"])
        with self.assertRaises(TypeError):
            ui.field_rows("shifts", JcHelpers.shifts, headings=["Shift"], beside=lambda row: ui.status(row["state"]))
        with self.assertRaises(TypeError):
            ui.field_rows("shifts", JcHelpers.shifts, zebra="yes")

    def test_1_2167_the_stripe_is_a_token_of_the_look_readable_in_both_modes(self) -> None:
        """
        Scenario 1.2167: look.LIGHT["stripe"], look.DARK["stripe"]
        Given: the look's token module
        When:  the stripe is read in each mode, and the stylesheet's variables are generated
        Then:  each mode has a stripe apart from its panel and its canvas, under which the ink and the muted words read at 4.5:1;
               the stylesheet carries it as --lex-stripe in both modes
        """
        from lex.lex_app.reflex import look, theme

        for mode in ("light", "dark"):
            c = look.colours(mode)
            for under in ("panel", "bg"):           # rows stand on a panel or, in a section, on the canvas
                self.assertGreaterEqual(look.contrast(c["stripe"], c[under]), 1.04, f"{mode}: apart from {under}")
            self.assertGreaterEqual(look.contrast(c["ink"], c["stripe"]), 4.5, mode)
            self.assertGreaterEqual(look.contrast(c["muted"], c["stripe"]), 4.5, mode)
            self.assertEqual(theme.lex_variables(mode)["--lex-stripe"], c["stripe"])


# -- G95: rows lists shown by the server, a dialog for several of them -----------------------------------------------

class JcSections(ui.State):
    """An event's set-up in sections the load decides: the second may be off; participants edited in a dialog."""

    first: list[dict] = [
        {"key": "a-people", "label": "Speakers", "kind": "dialog", "value": ""},
        {"key": "a-room", "label": "Room", "kind": "text", "value": "Hall A"},
    ]
    second: list[dict] = [
        {"key": "b-people", "label": "Guests", "kind": "dialog", "value": ""},
        {"key": "b-room", "label": "Room", "kind": "text", "value": "", "required": True},
    ]
    second_shown: bool = False
    second_title: str = "Evening"

    @ui.action
    def save_sections(self, values):
        SAVED.append((values["first"], values["second"]))

    @ui.action
    def save_people(self, key, values):
        SAVED.append(("people", key, values["names"]))
        for name in ("first", "second"):
            setattr(self, name, [{**row, "value": values["names"]} if row["key"] == key else row
                                 for row in getattr(self, name)])

    @ui.action
    def remind(self, key):
        SAVED.append(("remind", key))


PEOPLE = ui.dialog("Participants", fields=[ui.field("names", required=True)], submit=JcSections.save_people)
SECTIONS = "/t1jc/sections"


def sections_form():
    return ui.form(title="Set up", submit=JcSections.save_sections, fields=[
        ui.field_rows("first", JcSections.first, opens=PEOPLE),
        ui.field_rows("second", JcSections.second, opens=PEOPLE, label=JcSections.second_title,
                      visible=JcSections.second_shown)])


class TestCluster01jc_Sections(SimpleTestCase):
    """1.2168-1.2169: field_rows(visible=); one dialog for several rows lists."""

    def setUp(self) -> None:
        SAVED.clear()

    def test_1_2168_a_rows_list_the_server_hides_sends_and_checks_nothing(self) -> None:
        """
        Scenario 1.2168: ui.field_rows("second", ..., visible=JcSections.second_shown)
        Given: two sections; the second's rows hold a required room, and the state says it is off
        When:  the form is built; sent with the first section only; the state turns the second on and the form is sent
               again with the first section only; visible= is not a state value
        Then:  the second list is drawn only while the state says so, its heading the state's; while it is off the
               handler gets it empty and nothing in it is checked; once on, the rows are read as always (the slots
               the page did not send refuse the field); a visible= that is no state value is refused when declared
        """
        text = _text(sections_form().build(Build(page="t1jc_sections", route=SECTIONS)))
        self.assertIn("second_shown", text)
        first = {"first.0.__key": "a-people", "first.1.__key": "a-room", "first.1": "Hall B"}

        async def steps(h):
            await (await h.send(JcSections, "save_sections", values=first)).wait_all()
            await h.set_fields(JcSections, second_shown=True)
            await (await h.send(JcSections, "save_sections", values=first)).wait_all()
            return dict((await h.fields(State))["ui_invalid"])

        invalid = _session(steps, SECTIONS)
        self.assertEqual(SAVED, [({"a-people": "", "a-room": "Hall B"}, {})])
        self.assertIn("JcSections.save_sections|second", invalid)
        with self.assertRaises(TypeError):
            ui.field_rows("second", JcSections.second, visible=True)

    def test_1_2169_one_dialog_serves_the_dialog_rows_of_several_rows_lists(self) -> None:
        """
        Scenario 1.2169: ui.field_rows(..., opens=PEOPLE) on two rows lists of one state
        Given: two sections, both shown, each with a participants row edited in the same dialog
        When:  the page is built; the dialog is opened for the second list's row and saved; it is opened for a key
               neither list holds; its submit is sent for such a key; the same handler also runs from a keyed list
               that is no rows list
        Then:  the page builds; the dialog opens for either list's row and its submit gets that row's key; a key
               neither list holds opens nothing and runs nothing; a handler shared with a ui.each list is still
               refused when built
        """
        text = _text(sections_form().build(Build(page="t1jc_sections", route=SECTIONS)))
        idents = _idents(text)

        async def steps(h):
            await h.set_fields(JcSections, second_shown=True)      # a hidden list's rows open nothing (R2-1)
            opened = []
            for ident in idents:
                await (await h.send(State, "ui_dialog", dialog=ident, args=["b-people"])).wait_all()
                opened.append((await h.fields(State))["ui_asking"])
                if opened[-1]:
                    await (await h.send(State, "ui_dialog_submit", dialog=ident,
                                        values={"names": "Ada, Grace"})).wait_all()
            await (await h.send(State, "ui_dialog", dialog=idents[0], args=["nobody"])).wait_all()
            gone = (await h.fields(State))["ui_asking"]
            await (await h.send(JcSections, "save_people", values={"names": "Eve"})).wait_all()
            return opened, gone, (await h.fields(JcSections))["second"]

        opened, gone, second = _session(steps, SECTIONS)
        self.assertTrue(any(opened), "the dialog opens for the second list's row")
        self.assertIn(("people", "b-people", "Ada, Grace"), SAVED)
        self.assertEqual(second[0]["value"], "Ada, Grace")
        self.assertEqual(gone, "", "a key neither list holds opens nothing")
        self.assertEqual([one for one in SAVED if one[0] == "people" and one[1] not in ("a-people", "b-people")], [])

        with self.assertRaises(PageError):
            ui.record(title="Other", sections=[ui.section("Other", ui.each(
                JcOther.items, lambda item: ui.button("Remind", JcSections.remind, item["id"]), key="id"))]).build(
                Build(page="t1jc_other", route="/t1jc/other"))
            ui.record(title="Rows", sections=[ui.section("Rows", ui.fields([ui.field_rows(
                "first", JcSections.first, beside=lambda row: ui.button("Remind", JcSections.remind, row["key"]))],
                submit=JcSections.save_sections))]).build(Build(page="t1jc_rows", route="/t1jc/rows"))


class JcOther(ui.State):
    """Another keyed list: its buttons take its keys only."""

    items: list[dict] = [{"id": "x"}]


# -- docs ------------------------------------------------------------------------------------------------------------

class TestCluster01jc_Docs(SimpleTestCase):
    """1.2170: the docs say it."""

    def test_1_2170_the_docs_say_the_leave_question_findings_headings_zebra_visible_and_shared_dialogs(self) -> None:
        """
        Scenario 1.2170: docs_site's forms page and docs/ say batch R part 2
        Given: the forms page and the framework docs
        When:  they are read
        Then:  they name ui.fields(guard=), a row's "finding", headings=, zebra=, visible= and a dialog shared by
               several rows lists; and say that a row takes no placeholder -- the help line under it is the way
        """
        page = (ROOT / "docs_site/content/let-people-act/forms.md").read_text(encoding="utf-8")
        for words in ("guard=", '"finding"', "headings=", "zebra=", "visible=", "placeholder"):
            self.assertIn(words, page, words)
        self.assertRegex(page, r"(?s)several rows lists|rows lists of one state")
        spec = (ROOT / "docs/superpowers/specs/2026-12-14-lex-ui-batch-r-design.md").read_text(encoding="utf-8")
        self.assertIn("Part 2", spec)
        for words in ("guard=", '"finding"', "headings=", "zebra=", "visible=", "G92"):
            self.assertIn(words, spec, words)
        roadmap = (ROOT / "docs/superpowers/specs/2026-11-29-lex-ui-component-roadmap.md").read_text(encoding="utf-8")
        self.assertIn("zebra=", next(line for line in roadmap.splitlines() if line.startswith("| 79 |")))
