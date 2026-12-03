"""lex.ui batch N: forms, field rows, files and four small parts an internal tool needed.

Intent: a form must serve a person who fills it in over time. A button beside the submit ("Save draft") must run on a
half-filled form when it says which fields it needs, so the submit's fields can stay required and the "Still
missing:" line can name them; Enter must be able to do nothing; a repeat's cap must be the app's and said in words; a
row of ``ui.field_rows`` may be a choice that keeps the person's own text, or a value edited in a dialog; a check the
server (or another system) makes must be drawn at the field it is about; leaving with unsent input may "Save and
continue"; and what was typed must survive a reload of the tab -- for that tab, that person and that page only, and
never a file. A file field's limit may follow a value the server holds, and a whole file may be checked (by its
SHA-256) once it arrived, within the size limit. Raw code and lex.ui must be able to run one at a time on a page; a
menu may be an icon; a key figure may carry a note and span two columns; a tool's lists, captions and preformatted
lines must be drawn without ever being markup.

A regression brings back what the tool had to take back. Data in these tests is invented (plans, meetings, people).
Cluster 1ix -- scenarios 1.2051-1.2089. Type: U (Reflex's own event processor through ui.testing; parts built and
compiled; node runs browser-side helpers).
Covers: lex/lex_app/reflex/ui/forms.py (relaxed, mark_fields, _field_rows, clean rows), lex/lex_app/reflex/ui/pages/
forms.py (aside needs=, Form enter_submits/guard/draft, Repeat max, FieldRows opens/allow_new, file max_mb/check_file),
lex/lex_app/reflex/ui/results.py (Refuse fields=), lex/lex_app/reflex/ui/handlers.py (field marks, ui.hold),
lex/lex_app/reflex/ui/uploads.py (sha256, check_file, max_mb from the state), lex/lex_app/reflex/ui/drafts.py,
lex/lex_app/reflex/ui/pages/vocab.py (menu icon, stat note/wide, messages blocks), lex/lex_app/reflex/_js/lex_forms.jsx.
Run: python -m lex pytest lex/test_project/tests/init/test_1ix_ui_batch_n.py -v
"""

from __future__ import annotations

import asyncio
import datetime
import hashlib
import json
import shutil
import subprocess
import threading
import time

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import results, testing
from lex.lex_app.reflex.ui.pages import vocab
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

SAVED: list = []
SEEN: list = []
GO = threading.Event()
TICKETS: list = []


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _toasts(h) -> list:
    return [one.message for one in h.results if isinstance(one, results.Toast)]


def _session(steps, route, user="anna", token="tab-ix"):
    async def scenario():
        async with testing.Harness(user=user, token=token) as h:
            await h.open_tab(route)
            await (await h.send(State, "ui_open", page=route.split("?")[0])).wait_all()
            return await steps(h)

    return asyncio.run(scenario())


def _node(script: str) -> str:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    return subprocess.run([node, "-e", script], capture_output=True, text=True, check=True, timeout=30).stdout.strip()


# -- G58: a side button on a half-filled form ------------------------------------------------------------------------

class IxPlan(ui.State):
    """A plan: its title and deadline are required to send it, a draft needs only the title."""

    @ui.action
    def send_plan(self, values):
        SAVED.append(("send", values["title"]))

    @ui.action
    def save_draft(self, values):
        SAVED.append(("draft", values["title"], values["deadline"], values["steps"]))

    @ui.action
    def send_other(self, values):
        SAVED.append(("other", values))

    @ui.action
    def keep_other(self, values):
        SAVED.append(("keep", values))

    @ui.action
    def send_part(self, values):
        SAVED.append(("part", values))


PLAN = "/t1ix/plan"


def plan_form(**extra):
    return ui.form(title="Plan", submit=IxPlan.send_plan, fields=[
        ui.field("title", required=True), ui.field("deadline", kind="date", required=True),
        ui.repeat("steps", [ui.field("what", required=True)], min=1)],
        buttons=[ui.button("Save draft", IxPlan.save_draft, needs=["title"])], missing=True, **extra)


class TestCluster01ix_SideButtons(SimpleTestCase):
    """1.2051: a side button that names the fields it needs runs on a half-filled form."""

    def setUp(self) -> None:
        SAVED.clear()

    def test_1_2051_a_side_button_needs_only_the_fields_it_names(self) -> None:
        """
        Scenario 1.2051: ui.button("Save draft", ..., needs=["title"]) in ui.form(buttons=)
        Given: a plan whose title, deadline and one step are required to send it; "Save draft" needs the title
        When:  the draft is saved with the title alone; without the title; with a deadline that is no date; the
               form is built with missing=True; a button names a field the form does not hold
        Then:  the title alone is saved (the deadline empty, no step); no title is marked at the title; a bad date is
               still marked by its kind; the "Still missing:" line is drawn; an unknown field stops the build
        """
        text = _text(plan_form().build(Build(page="t1ix_plan", route=PLAN)))
        self.assertIn("Still missing:", text)

        async def steps(h):
            await (await h.send(IxPlan, "save_draft", values={"title": "Spring plan"})).wait_all()
            await (await h.send(IxPlan, "save_draft", values={"title": ""})).wait_all()
            untitled = dict((await h.fields(State))["ui_invalid"])
            await (await h.send(IxPlan, "save_draft", values={"title": "Spring plan", "deadline": "soon"})).wait_all()
            undated = dict((await h.fields(State))["ui_invalid"])
            return untitled, undated

        untitled, undated = _session(steps, PLAN)
        self.assertEqual(SAVED, [("draft", "Spring plan", None, [])])
        self.assertIn("IxPlan.send_plan|title", untitled)
        self.assertNotIn("IxPlan.send_plan|deadline", untitled, "the draft does not need the deadline")
        self.assertIn("IxPlan.send_plan|deadline", undated, "a value is still checked by its kind")
        with self.assertRaisesRegex(PageError, "needs="):
            ui.form(title="Plan", submit=IxPlan.send_other, fields=[ui.field("title")],
                    buttons=[ui.button("Save draft", IxPlan.keep_other, needs=["budget"])]).build(
                Build(page="t1ix_plan2", route="/t1ix/plan2"))


# -- G59: Enter does not send ------------------------------------------------------------------------------------------

class TestCluster01ix_Enter(SimpleTestCase):
    """1.2052: ui.form(enter_submits=False)."""

    def test_1_2052_enter_does_not_send_a_form_that_says_so(self) -> None:
        """
        Scenario 1.2052: ui.form(enter_submits=False) and ui.fields(enter_submits=False)
        Given: the plan form, once with enter_submits=False and once without
        When:  both are built; the browser's key handler is run by node on Enter in an input and in a text area
        Then:  only the form that says so stops Enter, and only in a one-line input; enter_submits takes a bool
        """
        quiet = _text(plan_form(enter_submits=False).build(Build(page="t1ix_q", route="/t1ix/q")))
        loud = _text(plan_form().build(Build(page="t1ix_l", route="/t1ix/l")))
        self.assertIn("data-lex-enter", quiet)
        self.assertNotIn("data-lex-enter", loud)
        part = _text(ui.fields([ui.field("title")], submit=IxPlan.send_part, enter_submits=False).build(
            Build(page="t1ix_f", route="/t1ix/f")))
        self.assertIn("data-lex-enter", part)
        from lex.lex_app.reflex.ui.pages import forms as page_forms

        verdicts = _node(f"const stop = {page_forms.ENTER_JS};"
                         "const run = (key, tag, type) => { let stopped = false; "
                         "stop({key, target: {tagName: tag, type}, preventDefault: () => { stopped = true; }}); "
                         "return stopped; };"
                         "console.log(JSON.stringify([run('Enter', 'INPUT', 'text'), run('Enter', 'TEXTAREA', ''), "
                         "run('a', 'INPUT', 'text'), run('Enter', 'BUTTON', 'submit')]));")
        self.assertEqual(json.loads(verdicts), [True, False, False, False])
        with self.assertRaises(TypeError):
            ui.form(title="Plan", submit=IxPlan.send_plan, fields=[ui.field("title")], enter_submits="no")


# -- R1: a repeat's cap is the app's -----------------------------------------------------------------------------------

class IxMeeting(ui.State):
    """A meeting's agenda items, as many as the app allows."""

    @ui.action
    def save_items(self, values):
        SAVED.append(len(values["items"]))

    @ui.action
    def save_few(self, values):
        SAVED.append(len(values["items"]))


class TestCluster01ix_RepeatCap(SimpleTestCase):
    """1.2053: ui.repeat(max=) up to 500 rows, said in words."""

    def setUp(self) -> None:
        SAVED.clear()

    def test_1_2053_a_repeat_takes_the_apps_cap_and_says_it(self) -> None:
        """
        Scenario 1.2053: ui.repeat("items", ..., max=120)
        Given: an agenda of up to 120 items, and one without max=
        When:  120 items are sent; then 121; the forms are built; max=501 is declared
        Then:  120 are saved; 121 are refused in words at the rows; a full repeat says "At most 120 rows." beside
               Add (and the default one "At most 20 rows."); max= above 500 is refused when declared
        """
        def agenda(most=None):
            return ui.form(title="Agenda", submit=IxMeeting.save_items if most else IxMeeting.save_few,
                           fields=[ui.repeat("items", [ui.field("topic")], max=most)])

        text = _text(agenda(120).build(Build(page="t1ix_agenda", route="/t1ix/agenda")))
        self.assertIn("data-lex-rows-full", text)
        self.assertRegex(text, r"At most \{count\} rows\.[^)]{0,80}\b120\b|At most 120 rows\.")
        self.assertRegex(_text(agenda().build(Build(page="t1ix_agenda2", route="/t1ix/agenda2"))),
                         r"At most \{count\} rows\.[^)]{0,80}\b20\b|At most 20 rows\.")
        with self.assertRaises(TypeError):
            ui.repeat("items", [ui.field("topic")], max=501)

        async def steps(h):
            many = {f"items.{n}.topic": f"Topic {n}" for n in range(120)}
            await (await h.send(IxMeeting, "save_items", values=many)).wait_all()
            await (await h.send(IxMeeting, "save_items", values={**many, "items.120.topic": "One more"})).wait_all()
            return dict((await h.fields(State))["ui_invalid"])

        invalid = _session(steps, "/t1ix/agenda")
        self.assertEqual(SAVED, [120])
        self.assertEqual(invalid.get("IxMeeting.save_items|items"), "At most 120 rows.")


# -- G55 / G56: a row's own text, a server check at its field ----------------------------------------------------------

class IxVenue(ui.State):
    """Where a meeting takes place, among other settings; the server checks the booking."""

    settings: list[dict] = [
        {"key": "venue", "label": "Venue", "kind": "choice", "options": ["Hall A", "Hall B"], "allow_new": True,
         "required": True},
        {"key": "seats", "label": "Seats", "kind": "number"},
    ]

    @ui.action
    def book(self, values):
        SAVED.append(values["settings"])
        if values["settings"]["seats"] and values["settings"]["seats"] > 100:
            raise ui.Refuse("", fields={"settings.seats": "No hall has that many seats.", "contact": "Give a phone.",
                                        "elsewhere": "Not on this form."})


VENUE = "/t1ix/venue"


def venue_form():
    return ui.form(title="Book", submit=IxVenue.book, fields=[ui.field_rows("settings", IxVenue.settings),
                                                               ui.field("contact")])


class TestCluster01ix_Rows(SimpleTestCase):
    """1.2054-1.2055: a row's choice keeps the person's text; a refusal marks its fields."""

    def setUp(self) -> None:
        SAVED.clear()

    def test_1_2054_a_rows_choice_keeps_what_the_person_typed(self) -> None:
        """
        Scenario 1.2054: a ui.field_rows choice row with "allow_new": True
        Given: a venue chosen among two halls, or typed
        When:  the form is built; "Hall B" is sent; "  Town   library " is sent; 201 characters are sent
        Then:  the row is RFDS's combobox that offers what was typed; the option is saved as itself, the typed text
               with its spaces collapsed; a text over 200 characters is marked at the row and nothing is saved
        """
        text = _text(venue_form().build(Build(page="t1ix_venue", route=VENUE)))
        self.assertIn("choice+new", text)
        good = {"settings.0.__key": "venue", "settings.1.__key": "seats", "settings.1": "20"}

        async def steps(h):
            await (await h.send(IxVenue, "book", values={**good, "settings.0": "Hall B"})).wait_all()
            await (await h.send(IxVenue, "book", values={**good, "settings.0": "  Town   library "})).wait_all()
            await (await h.send(IxVenue, "book", values={**good, "settings.0": "x" * 201})).wait_all()
            return dict((await h.fields(State))["ui_invalid"])

        invalid = _session(steps, VENUE)
        self.assertEqual([one["venue"] for one in SAVED], ["Hall B", "Town library"])
        self.assertIn("IxVenue.book|settings.0", invalid)

    def test_1_2055_a_refusal_marks_the_fields_it_names(self) -> None:
        """
        Scenario 1.2055: ui.Refuse("", fields={"settings.seats": ..., "contact": ..., "elsewhere": ...})
        Given: a booking the server refuses for its seats and its contact
        When:  120 seats are booked
        Then:  the seats row (its slot) and the contact field carry the server's words as their own problems, a
               name the form does not hold marks nothing, and "Check the marked fields." stands above the submit
        """
        venue_form().build(Build(page="t1ix_venue", route=VENUE))
        values = {"settings.0.__key": "venue", "settings.0": "Hall A", "settings.1.__key": "seats", "settings.1": "120"}

        async def steps(h):
            await (await h.send(IxVenue, "book", values=values)).wait_all()
            fields = await h.fields(State)
            return dict(fields["ui_invalid"]), dict(fields["ui_refused"])

        invalid, refused = _session(steps, VENUE)
        self.assertEqual(invalid.get("IxVenue.book|settings.1"), "No hall has that many seats.")
        self.assertEqual(invalid.get("IxVenue.book|contact"), "Give a phone.")
        self.assertFalse(any("elsewhere" in name for name in invalid))
        self.assertEqual(refused["IxVenue.book"]["message"], "Check the marked fields.")
        with self.assertRaises(TypeError):
            ui.Refuse("No.", fields=["contact"])


# -- G65 / G66 / G67: an icon menu, a stat's note, a tool's lines ------------------------------------------------------

class IxNotes(ui.State):
    lines: list[dict[str, str]] = []

    @ui.action
    def export(self):
        SEEN.append("export")


class TestCluster01ix_SmallParts(SimpleTestCase):
    """1.2056-1.2058: an icon-only menu, a key figure's note and wide tile, a tool's lists and preformatted lines."""

    def test_1_2056_a_menu_may_open_from_an_icon_with_its_words_as_its_name(self) -> None:
        """
        Scenario 1.2056: ui.menu("Page actions", [...], icon="ellipsis")
        Given: a menu of one entry with an icon
        When:  it is built, and one without an icon
        Then:  the icon one is RFDS's icon button named "Page actions" (no visible label, no chevron); the other is
               the labelled button; icon= takes a name
        """
        icon = _text(ui.menu("Page actions", [ui.button("Export", IxNotes.export)], icon="ellipsis").build(
            Build(page="p", route="/p")))
        plain = _text(ui.menu("Page actions", [ui.button("Export", IxNotes.export)]).build(Build(page="p", route="/p")))
        self.assertIn("rfds-icon-button", icon)
        self.assertIn('"Page actions"', icon)
        self.assertNotIn("rfds-icon-button", plain)
        with self.assertRaises(TypeError):
            ui.menu("Page actions", [ui.button("Export", IxNotes.export)], icon=3)

    def test_1_2057_a_key_figure_carries_a_note_and_may_span_two_columns(self) -> None:
        """
        Scenario 1.2057: ui.stat("Tickets sold", 41, note="Above last year", wide=True)
        Given: a figure with a note, wide; a plain one
        When:  both are built; the stylesheet is read
        Then:  the note is RFDS's footnote; the wide tile is marked and the stylesheet spans it two columns; wide=
               takes True or False
        """
        from lex.lex_app.reflex.design import lex_head_components

        wide = _text(ui.stat("Tickets sold", 41, note="Above last year", wide=True).build(Build(page="p", route="/p")))
        plain = _text(ui.stat("Tickets sold", 41).build(Build(page="p", route="/p")))
        self.assertIn("Above last year", wide)
        self.assertIn("data-lex-stat-wide", wide)
        self.assertNotIn("data-lex-stat-wide", plain)
        css = "\n".join(str(one) for one in lex_head_components())
        self.assertIn("data-lex-stat-wide", css)
        self.assertIn("span 2", css)
        with self.assertRaises(TypeError):
            ui.stat("Tickets sold", 41, wide="yes")

    def test_1_2058_a_tools_lists_captions_and_preformatted_lines_are_drawn_never_as_markup(self) -> None:
        """
        Scenario 1.2058: ui.messages(lines, marked=True) with "- " items, a "_caption_" and a ``` block
        Given: a written line and a state value's lines holding a list, a caption, a preformatted block and markup
        When:  the written line is built; the browser's block splitter is run by node on the same text
        Then:  the written line draws a list, a caption and a pre block, the markup as text; node splits the text
               into the same blocks; without marked=True nothing is split
        """
        said = "Checked:\n- **3** rows\n- `a.csv`\n_From the import_\n```\nid;name\n1;<b>x</b>\n```"
        built = _text(ui.messages([{"tone": "info", "text": said}], marked=True).build(Build(page="p", route="/p")))
        self.assertIn("data-lex-list", built)
        self.assertIn("data-lex-caption", built)
        self.assertIn("data-lex-pre", built)
        plain = _text(ui.messages([{"tone": "info", "text": said}]).build(Build(page="p", route="/p")))
        self.assertNotIn("data-lex-list", plain)
        dynamic = _text(ui.messages(IxNotes.lines, marked=True).build(Build(page="p", route="/p")))
        self.assertIn("data-lex-pre", dynamic)
        blocks = _node(f"const blocks = {vocab.BLOCKS_JS}; console.log(JSON.stringify(blocks({json.dumps(said)})));")
        self.assertEqual(json.loads(blocks), [
            {"k": "p", "t": "Checked:", "i": []}, {"k": "ul", "t": "", "i": ["**3** rows", "`a.csv`"]},
            {"k": "cap", "t": "From the import", "i": []}, {"k": "pre", "t": "id;name\n1;<b>x</b>", "i": []}])
        self.assertEqual([one["k"] for one in vocab.blocks(said)], ["p", "ul", "cap", "pre"])


# -- G64: raw code and lex.ui hold the page in turn --------------------------------------------------------------------

class IxDesk(ui.State):
    """A page half raw, half lex.ui."""

    @ui.custom
    async def raw_take(self):
        ticket = await ui.hold.take(self, "Saving the plan")
        if ticket:
            TICKETS.append(ticket)
        SEEN.append(("take", ticket is not None))

    @ui.custom
    async def raw_release(self):
        await ui.hold.release(self, TICKETS.pop() if TICKETS else None)

    @ui.custom
    async def raw_release_other(self):
        await ui.hold.release(self, {"page": "/t1ix/desk", "key": "raw|not-the-ticket"})

    @ui.custom(background=True)
    async def raw_save(self):
        async with ui.hold(self, "Saving the plan") as ticket:
            SEEN.append(("saving", ticket is not None))
            await asyncio.to_thread(GO.wait, 5)
        SEEN.append("saved")

    @ui.custom
    async def raw_peek(self):
        SEEN.append(("words", await ui.hold.words(self)))

    @ui.action
    def approve(self):
        SEEN.append("approve")

    @ui.job(exclusive=True)
    def send_all(self):
        GO.wait(5)
        yield ui.progress(1.0, "Sent")


DESK = "/t1ix/desk"


class TestCluster01ix_Hold(SimpleTestCase):
    """1.2059: ui.hold -- raw code takes and sees lex.ui's per-page hold."""

    def setUp(self) -> None:
        SEEN.clear()
        GO.clear()
        TICKETS.clear()

    def test_1_2059_raw_code_and_lex_ui_run_one_at_a_time(self) -> None:
        """
        Scenario 1.2059: ui.hold.take / release / words, ui.hold.shown
        Given: a page whose raw handler saves a plan and whose lex.ui action approves and job sends
        When:  the raw handler takes the hold; Approve is pressed; the raw handler takes it again; it releases;
               Approve is pressed; the exclusive job runs while the raw handler asks what holds the page
        Then:  the first take is granted and the second refused (held); Approve is refused in words while held and
               runs once released; the raw handler sees "Send all" while the job holds the page; ui.hold.shown is a
               browser value of the holder's words
        """
        async def steps(h):
            await (await h.send(IxDesk, "raw_take")).wait_all()
            await (await h.send(IxDesk, "approve")).wait_all()
            refused = _toasts(h)
            await (await h.send(IxDesk, "raw_take")).wait_all()
            await (await h.send(IxDesk, "raw_release")).wait_all()
            await (await h.send(IxDesk, "approve")).wait_all()
            running = await h.send(IxDesk, "send_all")
            deadline = time.monotonic() + 5
            while not dict((await h.fields(State))["ui_exclusive"]) and time.monotonic() < deadline:
                await asyncio.sleep(0.02)
            await (await h.send(IxDesk, "raw_peek")).wait_all()
            GO.set()
            await running.wait_all()
            return refused

        refused = _session(steps, DESK)
        self.assertEqual(SEEN[:2], [("take", True), ("take", False)])
        self.assertIn("approve", SEEN)
        self.assertEqual(SEEN.count("approve"), 1)
        self.assertTrue(any("Saving the plan is running" in one for one in refused))
        self.assertIn(("words", "Send all"), SEEN)
        self.assertIsInstance(ui.hold.shown, rx.Var)


# -- G54: a row edited in a dialog -------------------------------------------------------------------------------------

class IxSteps(ui.State):
    """An event's set-up: who takes part is edited in a dialog, the venue in place."""

    steps: list[dict] = [
        {"key": "people", "label": "Participants", "kind": "dialog", "value": "", "required": True},
        {"key": "venue", "label": "Venue", "kind": "text", "value": "Hall A"},
    ]

    @ui.action
    def save_steps(self, values):
        SAVED.append(values["steps"])

    @ui.action
    def save_people(self, key, values):
        self.steps = [{**row, "value": values["names"]} if row["key"] == key else row for row in self.steps]


PEOPLE = ui.dialog("Participants", fields=[ui.field("names", required=True)], submit=IxSteps.save_people)
SETUP = "/t1ix/setup"


def _ident(text: str) -> str:
    import re

    found = re.findall(r'ui_dialog", \(\{ \["dialog"\] : "([^"]+)"', text)
    assert found, "the row's button opens its dialog through State.ui_dialog"
    return found[0]


class TestCluster01ix_DialogRows(SimpleTestCase):
    """1.2060: a ui.field_rows row edited in a dialog."""

    def setUp(self) -> None:
        SAVED.clear()

    def test_1_2060_a_row_is_its_value_as_a_button_that_opens_its_dialog(self) -> None:
        """
        Scenario 1.2060: ui.field_rows("steps", ..., opens=PEOPLE) and a row of the kind "dialog"
        Given: participants edited in a dialog (required, empty) and a venue in place
        When:  the form is built; sent while the participants are empty; the dialog is opened for "people" and
               saved; the form is sent with a made-up participants value; the dialog is opened for a key the rows
               do not hold; opens= is not a dialog
        Then:  one dialog serves the rows, drawn once over them; empty, the row is refused at its slot ("Fill this
               in.") and nothing is saved; the dialog writes the row's value, which the handler gets as the state
               holds it, whatever the browser sent; a key the rows do not hold opens nothing; opens= is refused
        """
        text = _text(ui.form(title="Set up", submit=IxSteps.save_steps,
                             fields=[ui.field_rows("steps", IxSteps.steps, opens=PEOPLE)]).build(
            Build(page="t1ix_setup", route=SETUP)))
        self.assertIn("data-lex-dialog-row", text)
        self.assertEqual(text.count('"data-slot":"rfds-dialog"'), 1, "one dialog for every row")
        ident = _ident(text)
        sent = {"steps.0.__key": "people", "steps.1.__key": "venue", "steps.1": "Hall B"}

        async def steps(h):
            await (await h.send(IxSteps, "save_steps", values=sent)).wait_all()
            empty = dict((await h.fields(State))["ui_invalid"])
            await (await h.send(State, "ui_dialog", dialog=ident, args=["people"])).wait_all()
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={"names": "Ada, Grace"})).wait_all()
            await (await h.send(IxSteps, "save_steps", values={**sent, "steps.0": "Everyone"})).wait_all()
            await (await h.send(State, "ui_dialog", dialog=ident, args=["nobody"])).wait_all()
            return empty, (await h.fields(State))["ui_asking"]

        empty, asking = _session(steps, SETUP)
        self.assertEqual(empty.get("IxSteps.save_steps|steps.0"), "Fill this in.")
        self.assertEqual(SAVED, [{"people": "Ada, Grace", "venue": "Hall B"}])
        self.assertEqual(asking, "", "a key the rows do not hold opens nothing")
        with self.assertRaises(TypeError):
            ui.field_rows("steps", IxSteps.steps, opens="people")


# -- G61 / G62: a limit that follows a value, a check of the whole file ------------------------------------------------

def no_twice(file, held):
    """Refuse a file whose content the field already holds."""
    SEEN.append((file.name, file.sha256, len(held)))
    return "Already added." if file.sha256 in {one.sha256 for one in held} else None


class IxUpload(ui.State):
    """Minutes uploaded for a meeting; the size allowed depends on the kind chosen."""

    limit_mb: float = 0.001

    @ui.action
    def kind_changed(self, values):
        self.limit_mb = 0.002 if values["kind"] == "long" else 0.001

    @ui.action
    def file_minutes(self, values):
        SAVED.append([one.name for one in values["minutes"]])

    @ui.action
    def file_scans(self, values):
        SAVED.append([(one.name, one.sha256) for one in values["scans"]])


UPLOAD = "/t1ix/upload"
SCANS = "/t1ix/scans"


def minutes_form():
    return ui.form(title="Minutes", submit=IxUpload.file_minutes, fields=[
        ui.field("kind", options=["short", "long"], on_change=IxUpload.kind_changed),
        ui.field("minutes", kind="file", accept=[".txt"], max_files=3, max_mb=IxUpload.limit_mb)])


def scans_form():
    return ui.form(title="Scans", submit=IxUpload.file_scans, fields=[
        ui.field("scans", kind="file", accept=[".txt"], max_files=5, check_file=no_twice)])


class TestCluster01ix_Files(SimpleTestCase):
    """1.2061-1.2062: a file limit that follows a server value; a whole-file check with the file's SHA-256."""

    def setUp(self) -> None:
        SAVED.clear()
        SEEN.clear()

    def test_1_2061_a_file_limit_follows_a_value_the_server_holds(self) -> None:
        """
        Scenario 1.2061: ui.field(kind="file", max_mb=IxUpload.limit_mb)
        Given: minutes of up to 1 KB, or 2 KB once "long" is chosen (the kind's on_change sets the limit)
        When:  the form is built; a 1.5 KB file is dropped; "long" is chosen and it is dropped again; the limit goes
               back to 1 KB and the form is sent; max_mb= is a value of another state
        Then:  the hint says the state's limit; the first drop is refused in words ("... larger than 0.001 MB."); the
               second is taken; the send refuses it at the field as the limit is now; another state's value stops
               the build
        """
        text = _text(minutes_form().build(Build(page="t1ix_upload", route=UPLOAD)))
        self.assertIn("Up to {count} files, {size} MB each", text)
        body = b"x" * 1500

        async def steps(h):
            await h.upload(IxUpload.file_minutes, "minutes", {"long.txt": body})
            fields = await h.fields(State)
            refused = dict(fields["ui_invalid"]).get("IxUpload.file_minutes|minutes", "")
            first = sum(len(one) for one in dict(fields["ui_uploads"]).values())
            await (await h.send(IxUpload, "kind_changed", values={"kind": "long"})).wait_all()
            await h.upload(IxUpload.file_minutes, "minutes", {"long.txt": body})
            second = sum(len(one) for one in dict((await h.fields(State))["ui_uploads"]).values())
            await h.set_fields(IxUpload, limit_mb=0.001)
            await (await h.send(IxUpload, "file_minutes", values={"kind": "long"})).wait_all()
            late = dict((await h.fields(State))["ui_invalid"]).get("IxUpload.file_minutes|minutes", "")
            return first, refused, second, late

        first, refused, second, late = _session(steps, UPLOAD)
        self.assertEqual((first, second), (0, 1), "refused, nothing held; then taken")
        self.assertIn("larger than 0.001 MB", refused)
        self.assertIn("larger than 0.001 MB", late)
        self.assertEqual(SAVED, [], "a file over the limit as it is now is never handed on")
        with self.assertRaises(PageError):
            ui.form(title="Minutes", submit=IxPlan.send_part, fields=[
                ui.field("minutes", kind="file", accept=[".txt"], max_mb=IxUpload.limit_mb)]).build(
                Build(page="t1ix_upload2", route="/t1ix/upload2"))

    def test_1_2062_a_whole_file_is_checked_with_its_sha256_within_the_size_limit(self) -> None:
        """
        Scenario 1.2062: ui.field(kind="file", check_file=no_twice)
        Given: scans whose check refuses a file whose content the field already holds
        When:  a.txt is dropped; b.txt with the same content; c.txt with other content; the form is sent
        Then:  the check got each whole file with its SHA-256 and what the field held; the duplicate is refused in
               its words and leaves nothing; the handler gets a.txt and c.txt with their SHA-256
        """
        scans_form().build(Build(page="t1ix_scans", route=SCANS))
        same, other = b"agenda item 1\n", b"agenda item 2\n"

        async def steps(h):
            codes = [await h.upload(IxUpload.file_scans, "scans", {"a.txt": same}),
                     await h.upload(IxUpload.file_scans, "scans", {"b.txt": same})]
            refused = dict((await h.fields(State))["ui_invalid"]).get("IxUpload.file_scans|scans", "")
            codes.append(await h.upload(IxUpload.file_scans, "scans", {"c.txt": other}))
            await (await h.send(IxUpload, "file_scans", values={})).wait_all()
            return codes, refused

        codes, refused = _session(steps, SCANS)
        self.assertEqual(refused, "Already added.")
        digest = hashlib.sha256(same).hexdigest()
        self.assertEqual(SEEN[0], ("a.txt", digest, 0))
        self.assertEqual(SEEN[1], ("b.txt", digest, 1))
        self.assertEqual(SAVED, [[("a.txt", digest), ("c.txt", hashlib.sha256(other).hexdigest())]])
        with self.assertRaises(TypeError):
            ui.field("scans", kind="file", accept=[".txt"], check_file=lambda file: None)


# -- G57 / G60: Save and continue; a draft that survives a reload ------------------------------------------------------

class IxNote(ui.State):
    """A meeting note, its agenda points and a one-time code that must never be kept."""

    @ui.action
    def file_note(self, values):
        if values["title"] == "refuse":
            raise ui.Refuse("Not now.")
        SAVED.append(values["title"])

    @ui.job
    def long_note(self, values):
        yield ui.progress(1.0, "Done")


NOTE = "/t1ix/note"
FORMS_JS = __import__("pathlib").Path(vocab.__file__).resolve().parents[2] / "_js" / "lex_forms.jsx"


def pure_js() -> str:
    """lex_forms.jsx's pure decisions (between its ``[pure]`` marks), runnable by node."""
    source = FORMS_JS.read_text()
    return source.split("/* [pure]")[1].split("/* [/pure] */")[0].split("*/", 1)[1].replace("export ", "")


def note_form(**extra):
    return ui.form(title="Note", submit=IxNote.file_note, fields=[
        ui.field("title", required=True), ui.field("code", draft=False), ui.field("urgent", kind="bool"),
        ui.field("doc", kind="file", accept=[".txt"]), ui.repeat("points", [ui.field("what")])], **extra)


class TestCluster01ix_Leaving(SimpleTestCase):
    """1.2063-1.2064: "Save and continue"; a draft for one tab, person and page."""

    def setUp(self) -> None:
        SAVED.clear()

    def test_1_2063_leaving_may_save_and_continue_only_once_the_form_was_sent(self) -> None:
        """
        Scenario 1.2063: ui.form(guard="save")
        Given: the note form with guard="save"
        When:  it is built; the browser's verdict is run by node for a sent form, a refused one, a slow one and one
               still waiting; guard="save" is declared on a job's form and on a wizard; guard="maybe"
        Then:  the page draws lex-app's guard with Save and continue, Discard and Back to editing, fed the form's
               sends and its answer; sent leaves, a new problem or refusal stays (also after 30 s without an
               answer), nothing yet waits; a job's form and a wizard are refused when built; guard= is checked
        """
        text = _text(note_form(guard="save").build(Build(page="t1ix_note", route=NOTE)))
        for words in ("LexFormGuard", "Save and continue", "Discard", "Back to editing"):
            self.assertIn(words, text)
        self.assertIn("IxNote.file_note|", text, "the answer is the form's own problems")
        said = _node(pure_js() + "const s = {sent: 1, answer: 'a', at: 0, to: '/x'};"
                     "const go = (e) => { const r = lexSaveStep(s, e); return r.go ? 'leave' : r.pending ? 'wait' "
                     ": 'stay'; };"
                     "console.log(JSON.stringify([go({type: 'update', sent: 2, answer: 'a', now: 10}), "
                     "go({type: 'update', sent: 1, answer: 'b', now: 10}), "
                     "go({type: 'update', sent: 1, answer: 'a', now: LEX_SAVE_WAIT}), "
                     "go({type: 'update', sent: 1, answer: 'a', now: 10})]));")
        self.assertEqual(json.loads(said), ["leave", "stay", "stay", "wait"])
        with self.assertRaisesRegex(PageError, "guard"):
            ui.form(title="Long", submit=IxNote.long_note, fields=[ui.field("title")], guard="save").build(
                Build(page="t1ix_long", route="/t1ix/long"))
        with self.assertRaises(TypeError):
            ui.form(title="Note", submit=IxNote.file_note, fields=[ui.field("title")], guard="maybe")

    def test_1_2064_a_draft_is_kept_for_its_tab_person_and_page_only(self) -> None:
        """
        Scenario 1.2064: ui.form(draft=True) -- State.ui_draft_keep / ui_draft_ask / ui_draft_drop
        Given: the note form keeping a draft; its code is draft=False, its document a file
        When:  the tab keeps what it typed (with the code, the file's ids and a name of no field); the tab asks
               for its draft; another tab of the same person asks; another person signs in on the tab and asks; the
               first person keeps again and the form is refused, then sent; kept again and discarded; a draft larger
               than 256 KB is kept
        Then:  the first ask hands back only the title, the box and the points -- never the code, the file or the
               stranger; another tab, another person and another page get nothing; a refused send keeps the draft
               and a sent one drops it; Discard drops it; an oversized draft is not kept
        """
        note_form(draft=True).build(Build(page="t1ix_note_d", route=NOTE))
        typed = {"title": "Budget review", "code": "481 516", "urgent": "on", "doc__files": "f1", "stranger": "x",
                 "points.0.what": "Costs", "points.1.what": "Hiring"}

        def handed(tab) -> list:          # the answers that hand a draft over (no draft: an answer of null)
            return [one.payload for one in tab.events if "call_script" in one.name
                    and "lexDraftFill" in json.dumps(one.payload) and ", null, " not in json.dumps(one.payload)]

        async def steps(h):
            await (await h.send(State, "ui_draft_keep", form="IxNote.file_note", values=typed)).wait_all()
            await (await h.send(State, "ui_draft_ask", form="IxNote.file_note")).wait_all()
            mine = handed(h)
            other = h.tab()
            await other.open_tab(NOTE)
            await (await other.send(State, "ui_open", page=NOTE)).wait_all()
            await (await other.send(State, "ui_draft_ask", form="IxNote.file_note")).wait_all()
            elsewhere = handed(other)
            await (await h.send(State, "ui_draft_keep", form="IxNote.file_note", values=typed)).wait_all()
            await (await h.send(IxNote, "file_note", values={"title": "refuse"})).wait_all()
            h.events.clear()
            await (await h.send(State, "ui_draft_ask", form="IxNote.file_note")).wait_all()
            after_refusal = handed(h)
            await (await h.send(IxNote, "file_note", values={"title": "Budget review", "points.0.what": "Costs"})).wait_all()
            h.events.clear()
            await (await h.send(State, "ui_draft_ask", form="IxNote.file_note")).wait_all()
            after_send = handed(h)
            await (await h.send(State, "ui_draft_keep", form="IxNote.file_note", values=typed)).wait_all()
            await (await h.send(State, "ui_draft_drop", form="IxNote.file_note")).wait_all()
            await (await h.send(State, "ui_draft_keep", form="IxNote.file_note",
                                values={"title": "x" * (300 * 1024)})).wait_all()
            h.events.clear()
            await (await h.send(State, "ui_draft_ask", form="IxNote.file_note")).wait_all()
            after_drop = handed(h)
            await (await h.send(State, "ui_draft_keep", form="IxNote.file_note", values=typed)).wait_all()
            await h.open_tab("/t1ix/other")
            await (await h.send(State, "ui_open", page="/t1ix/other")).wait_all()
            h.events.clear()
            await (await h.send(State, "ui_draft_ask", form="IxNote.file_note")).wait_all()
            other_page = handed(h)
            h.sign_in("bert")
            await h.open_tab(NOTE)
            await (await h.send(State, "ui_open", page=NOTE)).wait_all()
            h.events.clear()
            await (await h.send(State, "ui_draft_ask", form="IxNote.file_note")).wait_all()
            return mine, elsewhere, after_refusal, after_send, after_drop, other_page, handed(h)

        mine, elsewhere, after_refusal, after_send, after_drop, other_page, stranger = _session(steps, NOTE)
        self.assertEqual(other_page, [], "another page's address gets nothing")
        self.assertEqual(len(mine), 1)
        script = json.dumps(mine[0])
        for kept in ("Budget review", "urgent", "points.1.what", "Hiring"):
            self.assertIn(kept, script)
        for never in ("481 516", "doc__files", "stranger"):
            self.assertNotIn(never, script)
        self.assertEqual(elsewhere, [], "another tab of the same person gets nothing")
        self.assertEqual(len(after_refusal), 1, "a refused send keeps the draft")
        self.assertEqual(after_send, [], "a sent form's draft goes")
        self.assertEqual(after_drop, [], "Discard drops it, and an oversized draft is not kept")
        self.assertEqual(stranger, [], "another person on the tab gets nothing")
        self.assertEqual(SAVED, ["Budget review"])
        # The browser draws the form from what the server handed over: each field's start, a box, a repeat's rows.
        from lex.lex_app.reflex.ui import drafts

        parts = [drafts.started("f", "title", "", "text"), drafts.started("f", "urgent", True, "bool"),
                 *drafts.rows_started("f", "points", [0], 1, 20),
                 drafts.started("f", "steps.0", "x", "text", row_key="'venue'")]
        shown = ", ".join(str(one) for one in parts)
        drawn = _node("const window = {location: {pathname: '/p'}, __lexDraft: {'f|/p': {title: 'Kept', 'points.0.what': 'a', 'points.3.what': 'b', "
                      "'steps.0': 'Hall C', 'steps.0.__key': 'seats'}}};"
                      f"console.log(JSON.stringify([{shown}]));")
        self.assertEqual(json.loads(drawn), ["Kept", False, [0, 3], 4, "x"], "a row's draft counts for its key only")
        fresh = _node(f"const window = {{location: {{pathname: '/p'}}}}; console.log(JSON.stringify([{shown}]));")
        self.assertEqual(json.loads(fresh), ["", True, [0], 1, "x"])


# -- G63: each file handed on as it arrives ----------------------------------------------------------------------------

class IxBatch(ui.State):
    """Many attendance sheets dropped at once; each is the field's as soon as it arrived."""

    @ui.action
    def file_sheets(self, values):
        SAVED.append([one.name for one in values["sheets"]])

    @ui.action
    def file_all(self, values):
        SAVED.append([one.name for one in values["sheets"]])


def _held_counts(updates) -> list[int]:
    """How many files the field held in each update the browser was sent, in order."""
    found: list[int] = []

    def walk(value):
        if isinstance(value, dict):
            for name, one in value.items():
                if str(name).startswith("ui_uploads") and isinstance(one, dict):
                    found.append(sum(len(files) for files in one.values()))
                else:
                    walk(one)
        elif isinstance(value, list):
            for one in value:
                walk(one)

    for update in updates:
        walk(update)
    return found


class TestCluster01ix_OneByOne(SimpleTestCase):
    """1.2065: ui.field(kind="file", one_by_one=True)."""

    def setUp(self) -> None:
        SAVED.clear()

    def test_1_2065_each_file_of_a_drop_is_the_fields_as_it_arrives(self) -> None:
        """
        Scenario 1.2065: one_by_one=True on a field taking several files
        Given: attendance sheets, one by one; the same field without one_by_one
        When:  three sheets and a fourth of the wrong kind are dropped at once on each; the forms are sent;
               one_by_one is given to a field taking one file
        Then:  one by one, the browser is told 1, 2, then 3 files as they arrive, the fourth is refused in words and
               the three stay; without it the drop is refused as a whole and nothing stays; one_by_one with one file
               is refused when declared
        """
        page = ui.form(title="Sheets", submit=IxBatch.file_sheets, fields=[
            ui.field("sheets", kind="file", accept=[".txt"], max_files=10, one_by_one=True)])
        page.build(Build(page="t1ix_sheets", route="/t1ix/sheets"))
        whole = ui.form(title="All", submit=IxBatch.file_all, fields=[
            ui.field("sheets", kind="file", accept=[".txt"], max_files=10)])
        whole.build(Build(page="t1ix_all", route="/t1ix/all"))
        drop = [("monday.txt", b"a" * 100), ("tuesday.txt", b"b" * 100), ("wednesday.txt", b"c" * 100),
                ("photo.png", b"d" * 100)]

        async def steps(h):
            await h.upload(IxBatch.file_sheets, "sheets", drop, chunk=50)
            counts = _held_counts(h.updates)
            said = dict((await h.fields(State))["ui_invalid"]).get("IxBatch.file_sheets|sheets", "")
            await (await h.send(IxBatch, "file_sheets", values={})).wait_all()
            return counts, said

        async def at_once(h):
            await h.upload(IxBatch.file_all, "sheets", drop, chunk=50)
            await (await h.send(IxBatch, "file_all", values={})).wait_all()

        counts, said = _session(steps, "/t1ix/sheets")
        _session(at_once, "/t1ix/all", token="tab-ix-2")
        self.assertEqual([one for one in counts if one], [1, 2, 3])
        self.assertIn("photo.png", said)
        self.assertEqual(SAVED, [["monday.txt", "tuesday.txt", "wednesday.txt"], []])
        with self.assertRaises(TypeError):
            ui.field("sheet", kind="file", accept=[".txt"], one_by_one=True)


# -- G69 / G70: a dialog's check that offers a reload; an e-mail field -------------------------------------------------

class IxInvite(ui.State):
    """Invitations: the dialog's check refuses when the page is out of date and offers to reload it."""

    stale: bool = True

    @ui.action
    def may_invite(self):
        if self.stale:
            raise ui.Refuse("This page is out of date.", action=ui.button("Reload page", IxInvite.reload_page))

    @ui.action
    def reload_page(self):
        SEEN.append("reloaded")
        self.stale = False

    @ui.action
    def invite(self, values):
        SAVED.append(values["email"])

    @ui.action
    def invite_form(self, values):
        SAVED.append(values["email"])


INVITE = ui.dialog("Invite", fields=[ui.field("email", kind="email", required=True)], submit=IxInvite.invite,
                   check=IxInvite.may_invite)


class TestCluster01ix_DialogsAndEmail(SimpleTestCase):
    """1.2066-1.2067: a dialog's opening check offers an action; an e-mail field."""

    def setUp(self) -> None:
        SAVED.clear()
        SEEN.clear()

    def test_1_2066_a_dialogs_check_refuses_and_offers_a_reload(self) -> None:
        """
        Scenario 1.2066: ui.dialog(check=) raising ui.Refuse(..., action=ui.button("Reload page", ...))
        Given: an invite dialog whose check refuses while the page is out of date
        When:  the dialog is opened; the toast's button is pressed (the browser sends only its place); it is
               opened again
        Then:  the dialog stays closed and the refusal's toast offers "Reload page" by its place; the server runs
               the declared handler; the next opening opens the dialog
        """
        text = _text(ui.record(title="Invitations", sections=[ui.section("Invite", ui.button(
            "Invite", opens=INVITE))]).build(Build(page="t1ix_invite", route="/t1ix/invite")))
        ident = _ident(text)

        async def steps(h):
            await (await h.send(State, "ui_dialog", dialog=ident, args=[])).wait_all()
            closed = (await h.fields(State))["ui_asking"]
            toasts = [one for one in h.results if isinstance(one, results.Toast)]
            await (await h.send(State, "ui_offered", place=toasts[-1].offer)).wait_all()
            await (await h.send(State, "ui_dialog", dialog=ident, args=[])).wait_all()
            return closed, toasts, (await h.fields(State))["ui_asking"]

        closed, toasts, opened = _session(steps, "/t1ix/invite")
        self.assertEqual(closed, "")
        self.assertEqual(toasts[-1].description or toasts[-1].message, "This page is out of date.")
        self.assertEqual(toasts[-1].action[0], "Reload page")
        self.assertIs(toasts[-1].action[1], State.ui_offered)
        self.assertEqual(SEEN, ["reloaded"])
        self.assertEqual(opened, ident)

    def test_1_2067_an_email_field_takes_an_address_and_refuses_anything_else(self) -> None:
        """
        Scenario 1.2067: ui.field("email", kind="email")
        Given: an invitation form with a required e-mail field
        When:  it is built; it is sent with " ada@example.org ", "ada@example", "a b@example.org",
               "ada@@example.org", "ada@example..org" and nothing
        Then:  the input is the browser's e-mail input (e-mail keyboard, autocomplete); the address is saved trimmed;
               each other shape is marked "Enter an e-mail address, such as name@example.com.", nothing "Enter a
               value."
        """
        form = ui.form(title="Invite", submit=IxInvite.invite_form,
                       fields=[ui.field("email", kind="email", required=True)])
        text = _text(form.build(Build(page="t1ix_email", route="/t1ix/email")))
        for needle in ('type:"email"', 'inputMode:"email"', 'autoComplete:"email"'):
            self.assertIn(needle, text.replace('"type":', 'type:').replace('"inputMode":', 'inputMode:')
                          .replace('"autoComplete":', 'autoComplete:'))

        async def steps(h):
            said = []
            for sent in (" ada@example.org ", "ada@example", "a b@example.org", "ada@@example.org",
                         "ada@example..org", ""):
                await (await h.send(IxInvite, "invite_form", values={"email": sent})).wait_all()
                said.append(dict((await h.fields(State))["ui_invalid"]).get("IxInvite.invite_form|email", ""))
            return said

        said = _session(steps, "/t1ix/email")
        self.assertEqual(SAVED, ["ada@example.org"])
        shape = "Enter an e-mail address, such as name@example.com."
        self.assertEqual(said, ["", shape, shape, shape, shape, "Enter a value."])
