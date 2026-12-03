"""lex.ui batch O, review round 1: a second write once per opening, a read that holds the send, a disabled option.

Intent: a ``once=True`` dialog must write at most once for its opening whatever the timing -- also when a second send
armed a key while the first job write was starting -- because the opening's own key is spent when the write is
recorded and the write itself refuses a written opening. A dialog's ``load=`` must hold the send from the moment the
server dispatched it, not only once the browser has sent its event back and the run has started. A disabled option
of a searched choice must never be accepted, also as text the person typed (``allow_new=True``), and its reason must
not be kept with the stored state. A job's follow-up dialog (``opens_after=``) must be built wherever the job runs: a
button, a form's submit, a dialog's submit, a dialog's button. A reviewed value kept without a workspace is bounded in
the whole process too, and is never pickled whole past its limit.

A regression brings back a double write, a send acting on the last opening's body, a disabled option taken as typed
text, row data in Redis, a follow-up that finds no dialog, or an unbounded pickling. Data is invented (events, rooms).
Cluster 1iz -- scenarios 1.2117-1.2123. Type: U (Reflex's own event processor through ui.testing; parts built).
Covers: lex/lex_app/reflex/ui/forms.py (receive, read_ended, the disabled digests), lex/lex_app/reflex/ui/state.py
(ui_dialog_reading, the opening key spent), lex/lex_app/reflex/ui/handlers.py (the read's end), lex/lex_app/reflex/ui/
pages/forms.py (_receiver builds opens_after), lex/lex_app/reflex/ui/pages/dialogs.py (a dialog's buttons and load),
lex/lex_app/reflex/ui/review.py (the process cap, the capped pickling).
Run: python -m lex pytest lex/test_project/tests/init/test_1iz_ui_batch_o_review.py -v
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
from pathlib import Path

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import context, handlers, results, review, testing
from lex.lex_app.reflex.ui import state as ui_state_module
from lex.lex_app.reflex.ui.pages import dialogs
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

SAVED: list = []
GATE = threading.Event()


def _toasts(h) -> list:
    return [one.message for one in h.results if isinstance(one, results.Toast)]


def _page(route: str, *parts, overlays=()):
    return ui.record(title="Rooms", sections=[ui.section("Rooms", *parts)], overlays=list(overlays)).build(
        Build(page=route.strip("/").replace("/", "_"), route=route))


def _session(steps, route, user="anna", token="tab-iz-r"):
    async def scenario():
        async with testing.Harness(user=user, token=token) as h:
            await h.open_tab(route)
            await (await h.send(State, "ui_open", page=route)).wait_all()
            return await steps(h)

    return asyncio.run(scenario())


async def _until(h, test, seconds: float = 5.0) -> None:
    deadline = time.monotonic() + seconds
    while not test(await h._state(State)) and time.monotonic() < deadline:
        await asyncio.sleep(0.02)


# -- O-1: the opening's key is the write's ---------------------------------------------------------------------------

class IzOnce(ui.State):
    """The other bookings of an event moved by a job, once per opening."""

    @ui.action
    def may(self, key: str):
        return None

    @ui.job
    def write_all(self, key: str, values):
        SAVED.append(("write", key))
        return ui.results([{"label": f"{key}/2", "tone": "success", "text": "Moved."}])

    @ui.action
    def save(self, key: str):
        return ui.open_dialog(ONCE, key)


ONCE = ui.dialog("Move the other bookings?", ui.text("Two more bookings."), submit=IzOnce.write_all,
                 check=IzOnce.may, once=True)


class TestCluster01iz_ReviewOnce(SimpleTestCase):
    """1.2117: a once=True job write runs once for its opening, whatever the timing."""

    def setUp(self) -> None:
        SAVED.clear()

    def test_1_2117_a_key_armed_before_the_write_was_recorded_writes_nothing(self) -> None:
        """
        Scenario 1.2117: once=True with an @ui.job submit; a second key armed in the window before "written"
        Given: ONCE opened for "e-8" by a save's ui.open_dialog
        When:  it is sent; while its job starts -- after its key was spent, before "written" is recorded -- a second
               send arms a key for the same write (as the reviewer's window allows); the dialog is closed and that
               start arrives; then, the dialog opened and written again, a key is armed after the write and its start
               arrives while the dialog is open
        Then:  the opening's own key is spent once the write is recorded; neither late start writes -- one write per
               opening
        """
        from lex.lex_app.reflex.ui import forms as rules

        route = "/t1iz/once"
        _page(route, ui.button("Save", IzOnce.save, "e-8"), overlays=[ONCE])
        call = ui_state_module._guarded_call(IzOnce.write_all, ["e-8"])
        job = handlers.load_id(IzOnce.write_all)
        armed: list = []
        real = rules.owner_of

        async def in_the_window(state, receives):
            if armed and not armed[-1]:             # the first start, between its spend and its receive
                armed[-1] = True
                review.arm_for(tab=armed[0].tab, owner=armed[0].user.id, job=job, call=call)
            return await real(state, receives)

        async def steps(h):
            await (await h.send(IzOnce, "save", key="e-8")).wait_all()
            held = await h._state(State)
            ident, opening = held.ui_asking, held._ui_asking_key
            session = await context.resolve(held)
            armed.extend([session, False])
            rules.owner_of = in_the_window
            try:
                await (await h.send(State, "ui_dialog_submit", dialog=ident, values={})).wait_all()
                await _until(h, lambda s: list(s.ui_dialog_results))
            finally:
                rules.owner_of = real
            live = review.live(opening, tab=session.tab, owner=session.user.id)
            await (await h.send(State, "ui_ask_close", open=False)).wait_all()
            await (await h.send(IzOnce, "write_all", key="e-8", values={})).wait_all()
            await asyncio.sleep(0.3)
            first = list(SAVED)
            await (await h.send(IzOnce, "save", key="e-8")).wait_all()
            ident = (await h._state(State)).ui_asking
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={})).wait_all()
            await _until(h, lambda s: list(s.ui_dialog_results))
            review.arm_for(tab=session.tab, owner=session.user.id, job=job, call=call)
            await (await h.send(IzOnce, "write_all", key="e-8", values={})).wait_all()
            await asyncio.sleep(0.3)
            return live, armed[-1], first

        live, window, first = _session(steps, route)
        self.assertTrue(window, "a key was armed in the window")
        self.assertEqual(first, [("write", "e-8")], "the start armed in the window writes nothing")
        self.assertEqual(SAVED, [("write", "e-8"), ("write", "e-8")], "one write per opening")
        self.assertFalse(live, "the opening's key is spent once the write is recorded")


# -- O-2: the read holds the send from its dispatch -------------------------------------------------------------------

@ui.rule
def iz_gated(user, params):
    """Held until the test lets it go: the load's start waits here, before it is marked running."""
    GATE.wait(5)
    return True


class IzGated(ui.State):
    reached: list[str] = []

    @ui.action
    def may(self, key: str):
        return None

    @ui.job(requires=iz_gated)
    def reach(self, key: str):
        self.reached = [f"{key}/2"]

    @ui.action
    def write(self, key: str, values):
        SAVED.append(key)


GATED = ui.dialog("Move them?", ui.each(IzGated.reached, lambda one: ui.text(one)), submit=IzGated.write,
                  check=IzGated.may, load=IzGated.reach)


class TestCluster01iz_ReviewReading(SimpleTestCase):
    """1.2118: a send between the load's dispatch and its start is refused."""

    def setUp(self) -> None:
        SAVED.clear()
        GATE.clear()

    def tearDown(self) -> None:
        GATE.set()

    def test_1_2118_a_send_before_the_load_has_started_is_refused(self) -> None:
        """
        Scenario 1.2118: ui.dialog(load=) whose job has been dispatched but not started
        Given: GATED, whose load waits in its rule before it is marked running
        When:  the dialog opens; it is sent before the load started; the load is let go and ends; it is sent
        Then:  the dialog is marked reading on the server at once (ui_dialog_reading); the early send is refused
               "Still checking." and writes nothing; once the load ended the mark is gone and the send writes
        """
        route = "/t1iz/gated"
        text = str(_page(route, ui.button("Move", "e-9", opens=GATED)))
        ident = next(one for one, declared in dialogs._OPENED.items() if declared is GATED)

        async def steps(h):
            opening = await h.send(State, "ui_dialog", dialog=ident, args=["e-9"])
            await _until(h, lambda s: s.ui_asking == ident)
            held = await h._state(State)
            early_mark, early_running = getattr(held, "ui_dialog_reading", ""), dict(held.ui_running).get("IzGated.reach")
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={})).wait_all()
            early = (list(SAVED), list(_toasts(h)))
            GATE.set()
            await opening.wait_all()
            await _until(h, lambda s: not getattr(s, "ui_dialog_reading", "") and not dict(s.ui_running).get("IzGated.reach"))
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={})).wait_all()
            return early_mark, early_running, early, getattr(await h._state(State), "ui_dialog_reading", "")

        early_mark, early_running, early, after = _session(steps, route)
        self.assertFalse(early_running, "the gap is reproduced: the load had not started")
        self.assertEqual(early[0], [], "a send before the load started writes nothing")
        self.assertIn("Still checking.", early[1])
        self.assertEqual(early_mark, ident, "reading from the dispatch")
        self.assertIn("ui_dialog_reading", text, "the submit greyed from the dispatch")
        self.assertEqual(after, "")
        self.assertEqual(SAVED, ["e-9"])


# -- O-3 / O-4: a disabled option as typed text; its reason not stored ------------------------------------------------

class IzTyped(ui.State):
    """A room picked, or typed when it is not listed; room 2 is booked."""

    @ui.rows
    def rooms(self, search):
        return [{"id": "r1", "label": "Room 1"}, {"id": "r2", "label": "Room 2", "disabled": "Booked all day."}]

    @ui.action
    def book(self, values):
        SAVED.append(values["room"])


class TestCluster01iz_ReviewDisabled(SimpleTestCase):
    """1.2119-1.2120: a disabled option is never accepted, and its reason is not stored."""

    def setUp(self) -> None:
        SAVED.clear()

    def _form(self):
        return ui.form(title="Book a room", submit=IzTyped.book,
                       fields=[ui.field("room", options=IzTyped.rooms, allow_new=True, required=True)])

    def test_1_2119_a_disabled_option_is_refused_as_typed_text_too(self) -> None:
        """
        Scenario 1.2119: ui.field(options=..., allow_new=True) with a disabled option
        Given: room 2 offered disabled, "Booked all day."
        When:  the form is sent with r2 as the person's own text, with "Room 2" typed, with " room  2 " typed, then
               with "Room 7" typed
        Then:  the first three are refused at the field in the reason's words and nothing is booked; "Room 7" is
               booked as typed
        """
        self._form().build(Build(page="t1iz_typed", route="/t1iz/typed"))

        async def steps(h):
            await h.search(IzTyped.book, "room", "")
            refused = []
            for typed in ("r2", "Room 2", " room  2 "):
                await (await h.send(IzTyped, "book", values={"room": typed, "room__new": "true"})).wait_all()
                refused.append(dict((await h._state(State)).ui_invalid).get("IzTyped.book|room"))
            await (await h.send(IzTyped, "book", values={"room": "Room 7", "room__new": "true"})).wait_all()
            return refused

        refused = _session(steps, "/t1iz/typed")
        self.assertEqual(refused, ["Booked all day."] * 3)
        self.assertEqual(SAVED, [{"value": "Room 7", "new": True}])

    def test_1_2120_a_disabled_reason_is_not_kept_with_the_stored_state(self) -> None:
        """
        Scenario 1.2120: the state as Reflex stores it after a search offered a disabled option
        Given: room 2 offered disabled
        When:  the field is searched and the state is stored (__getstate__)
        Then:  neither the reason nor the option's label is in what is stored; the option is still refused
        """
        self._form().build(Build(page="t1iz_stored", route="/t1iz/stored"))

        async def steps(h):
            await h.search(IzTyped.book, "room", "")
            stored = (await h._state(State)).__getstate__()
            await (await h.send(IzTyped, "book", values={"room": "r2", "room__shown": "Room 2"})).wait_all()
            return json.dumps(stored, default=str), dict((await h._state(State)).ui_invalid)

        stored, invalid = _session(steps, "/t1iz/stored")
        self.assertNotIn("Booked all day.", stored)
        self.assertNotIn("Room 2", stored)
        self.assertEqual(invalid.get("IzTyped.book|room"), "Booked all day.")
        self.assertEqual(SAVED, [])


# -- O-5: a job's follow-up wherever the job runs ----------------------------------------------------------------------

NEXT_FORM = ui.dialog("Booked from the form", ui.text("The rooms are booked."))
NEXT_DIALOG = ui.dialog("Booked from the dialog", ui.text("The rooms are booked."))
NEXT_BUTTON = ui.dialog("Booked from a dialog's button", ui.text("The rooms are booked."))


class IzFollow(ui.State):
    @ui.job(opens_after=NEXT_FORM)
    def book_form(self, values):
        SAVED.append("form")
        return ui.open_dialog(NEXT_FORM, "e-1")

    @ui.job(opens_after=NEXT_DIALOG)
    def book_dialog(self, key: str, values):
        SAVED.append("dialog")
        return ui.open_dialog(NEXT_DIALOG, key)

    @ui.job(opens_after=NEXT_BUTTON)
    def book_button(self, key: str):
        SAVED.append("button")
        return ui.open_dialog(NEXT_BUTTON, key)

    @ui.action
    def may(self, key: str):
        return None


ASKING = ui.dialog("Book the rooms?", ui.button("Book from here", IzFollow.book_button),
                   fields=[ui.field("note")], submit=IzFollow.book_dialog, check=IzFollow.may)


class TestCluster01iz_ReviewOpensAfter(SimpleTestCase):
    """1.2121: opens_after= is built for a form's submit, a dialog's submit and a dialog's button."""

    def setUp(self) -> None:
        SAVED.clear()

    def test_1_2121_a_jobs_follow_up_is_built_wherever_the_job_runs(self) -> None:
        """
        Scenario 1.2121: @ui.job(opens_after=) run by a form's submit, a dialog's submit and a dialog's button
        Given: three jobs, each with its own follow-up dialog, and pages without overlays=
        When:  the pages are built; the form is sent
        Then:  each page holds its job's follow-up; the form's job opens its follow-up; job-options.md says so
        """
        ui.form(title="Book", submit=IzFollow.book_form, fields=[ui.field("note")]).build(
            Build(page="t1iz_follow_form", route="/t1iz/follow-form"))
        _page("/t1iz/follow-dialog", ui.button("Book", "e-2", opens=ASKING))
        self.assertIsNotNone(dialogs.on_page(dialogs.name_of(NEXT_FORM), "/t1iz/follow-form"))
        self.assertIsNotNone(dialogs.on_page(dialogs.name_of(NEXT_DIALOG), "/t1iz/follow-dialog"))
        self.assertIsNotNone(dialogs.on_page(dialogs.name_of(NEXT_BUTTON), "/t1iz/follow-dialog"))

        async def steps(h):
            await (await h.send(IzFollow, "book_form", values={"note": "x"})).wait_all()
            await _until(h, lambda s: s.ui_asking)
            return (await h._state(State)).ui_asking

        opened = _session(steps, "/t1iz/follow-form")
        self.assertEqual(SAVED, ["form"])
        self.assertTrue(opened)
        docs = (Path(__file__).resolve().parents[4] / "docs_site" / "content" / "long-running-work" /
                "job-options.md").read_text()
        self.assertIn("a form's or a dialog's submit", " ".join(docs.split()))


# -- O-6 / O-7: the process cap, a value never pickled whole past the limit --------------------------------------------

class Counted:
    """A part of a reviewed value that counts how often it was pickled."""

    reduced = 0

    def __reduce__(self):
        Counted.reduced += 1
        return (Counted, ())


class TestCluster01iz_ReviewSnapshot(SimpleTestCase):
    """1.2122-1.2123: the process-wide cap; the pickling stops at the limit."""

    def setUp(self) -> None:
        review.clear()

    def test_1_2122_the_process_cap_drops_the_oldest_kept_value_of_anyone(self) -> None:
        """
        Scenario 1.2122: review.SNAPSHOT_PROCESS_BYTES
        Given: two of ada's kept values, then one of bo's, past a small process cap but within each person's
        When:  bo's value is kept
        Then:  the oldest kept value in the process (ada's first) goes, ada's second and bo's stay; a key without a
               value is never dropped for the cap
        """
        plain = review.issue(tab="t", owner="ada", job="j", call="plain")
        first = review.issue(tab="t", owner="ada", job="j", call="1", value="v" * 1000)
        second = review.issue(tab="t", owner="ada", job="j", call="2", value="v" * 1000)
        old = review.SNAPSHOT_PROCESS_BYTES
        review.SNAPSHOT_PROCESS_BYTES = 2500
        try:
            other = review.issue(tab="u", owner="bo", job="j", call="1", value="v" * 1000)
        finally:
            review.SNAPSHOT_PROCESS_BYTES = old
        self.assertFalse(review.live(first, tab="t", owner="ada"))
        self.assertTrue(review.live(second, tab="t", owner="ada"))
        self.assertTrue(review.live(other, tab="u", owner="bo"))
        self.assertTrue(review.live(plain, tab="t", owner="ada"))

    def test_1_2123_a_value_past_the_limit_is_not_pickled_whole(self) -> None:
        """
        Scenario 1.2123: review.issue(value=) of a value far over review.SNAPSHOT_BYTES
        Given: a list of 50,000 parts that count their pickling
        When:  it is kept
        Then:  a ValueError naming workspace=; the pickling stopped near the limit, long before the last part
        """
        Counted.reduced = 0
        with self.assertRaisesRegex(ValueError, "workspace="):
            review.issue(tab="t", owner="ada", job="j", call="big", value=[Counted() for _ in range(50000)])
        self.assertLess(Counted.reduced, 50000)
