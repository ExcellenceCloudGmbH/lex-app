"""lex.ui batch O: a dialog's second write, a searched choice that speaks, buttons in a dialog.

Intent: a dialog must be able to ask a follow-up question whose answer is a second write -- read what it will reach on
the server (a slow read off the tab's lock, its progress in the dialog), read it again without closing, write once
however often it is sent, and keep what happened to each item in the dialog. A dialog may hold buttons that run a
handler with the values only the server holds, without sending the dialog, and place notes between its fields. A
searched choice may say something about the list it searched, group its options, give an option a second line and
offer one disabled with its reason -- never pickable, on the server too. A reviewed job may keep a small reviewed
value without a workspace; a job may declare the dialog it opens after it; a confirmation without fields runs only
from the server; a dialog's submit words may follow a state value.

A regression brings back what an internal tool had to keep raw. Data in these tests is invented (events, rooms,
bookings, guests).
Cluster 1iz -- scenarios 1.2106-1.2116. Type: U (Reflex's own event processor through ui.testing; parts built and
compiled).
Covers: lex/lex_app/reflex/ui/pages/dialogs.py (buttons, parts among fields, load=, once=, field-less submit,
submit_label as a value), lex/lex_app/reflex/ui/state.py (ui_dialog_press, ui_dialog_written, ui_dialog_results,
ui_matches_said), lex/lex_app/reflex/ui/forms.py (matches, groups, notes, disabled options), lex/lex_app/reflex/ui/
pages/forms.py (the searched choice's line and headings), lex/lex_app/reflex/ui/rows.py (ui.matches),
lex/lex_app/reflex/ui/review.py (a snapshot in the key's record), lex/lex_app/reflex/ui/handlers.py (opens_after=, the
reviewed value without a workspace, results in the dialog), lex/lex_app/reflex/ui/pages/vocab.py (opens_after= built).
Run: python -m lex pytest lex/test_project/tests/init/test_1iz_ui_batch_o.py -v
"""

from __future__ import annotations

import asyncio
import re
import threading
import time
from pathlib import Path

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import results, review, testing
from lex.lex_app.reflex.ui.pages import dialogs, jobparts
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

SAVED: list = []
SEEN: list = []
GO = threading.Event()
BOOKED: dict = {"r2": False}


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _toasts(h) -> list:
    return [one.message for one in h.results if isinstance(one, results.Toast)]


def _ident(text: str) -> str:
    found = re.findall(r'ui_dialog", \(\{ \["dialog"\] : "([^"]+)"', text)
    assert found, "a button opens the dialog through State.ui_dialog"
    return found[0]


def _page(route: str, *parts, overlays=()):
    return ui.record(title="Bookings", sections=[ui.section("Bookings", *parts)], overlays=list(overlays)).build(
        Build(page=route.strip("/").replace("/", "_"), route=route))


def _session(steps, route, user="anna", token="tab-iz"):
    async def scenario():
        async with testing.Harness(user=user, token=token) as h:
            await h.open_tab(route)
            await (await h.send(State, "ui_open", page=route)).wait_all()
            return await steps(h)

    return asyncio.run(scenario())


async def _ui(h) -> object:
    return await h._state(State)


async def _until(h, test, seconds: float = 5.0) -> None:
    deadline = time.monotonic() + seconds
    while not test(await _ui(h)) and time.monotonic() < deadline:
        await asyncio.sleep(0.02)


# -- G73: a button inside a dialog, parts between its fields ------------------------------------------------------------

class IzRooms(ui.State):
    """A booking moved to another room: the dialog reads the free rooms again, or lets the room be typed by hand."""

    free: list[str] = []
    by_hand: bool = False

    @ui.action
    def may_move(self, key):
        if key == "closed":
            raise ui.Refuse("This booking is closed.")

    @ui.action
    def read_rooms(self, key):
        SEEN.append(("read", key))
        self.free = [f"{key}: Room 4", f"{key}: Room 9"]

    @ui.action
    def type_by_hand(self, key):
        SEEN.append(("hand", key))
        self.by_hand = True

    @ui.action
    def move(self, key, values):
        SAVED.append((key, values["room"]))


MOVE = ui.dialog("Move the booking", ui.text("Free rooms are read when the dialog opens."),
                 ui.button("Read again", IzRooms.read_rooms),
                 fields=[ui.field("room", required=True), ui.note("The guests are told by mail."),
                         ui.button("Enter by hand", IzRooms.type_by_hand)],
                 submit=IzRooms.move, check=IzRooms.may_move)
ROOMS = "/t1iz/rooms"


class TestCluster01iz_DialogButtons(SimpleTestCase):
    """1.2106-1.2107: a button inside a dialog runs a checked handler; parts between the fields."""

    def setUp(self) -> None:
        SAVED.clear()
        SEEN.clear()

    def test_1_2106_a_dialogs_button_runs_its_handler_with_the_servers_values(self) -> None:
        """
        Scenario 1.2106: ui.button(label, handler) in a ui.dialog's body and fields=
        Given: a move dialog with "Read again" in its body and "Enter by hand" among its fields, a check refusing a
               closed booking
        When:  the page is built; the dialog opens for "b-1"; each button is pressed (the browser sends the dialog
               and the button's place only); the handler is sent straight with a key the browser picked; a place no
               button holds is pressed; the dialog is closed and a button pressed; the dialog is opened for a closed
               booking
        Then:  the buttons send State.ui_dialog_press; each handler runs with "b-1", the dialog stays open and
               nothing is saved; the straight event and the unknown place run nothing; a closed dialog's button runs
               nothing; a refused check keeps it closed
        """
        text = _text(_page(ROOMS, ui.button("Move", "b-1", opens=MOVE)))
        self.assertIn("ui_dialog_press", text)
        ident = _ident(text)

        async def steps(h):
            await (await h.send(State, "ui_dialog", dialog=ident, args=["b-1"])).wait_all()
            await (await h.send(State, "ui_dialog_press", dialog=ident, number=0)).wait_all()
            await (await h.send(State, "ui_dialog_press", dialog=ident, number=1)).wait_all()
            still = (await _ui(h)).ui_asking
            await (await h.send(IzRooms, "read_rooms", key="picked-by-browser")).wait_all()
            await (await h.send(State, "ui_dialog_press", dialog=ident, number=7)).wait_all()
            await (await h.send(State, "ui_ask_close", open=False)).wait_all()
            await (await h.send(State, "ui_dialog_press", dialog=ident, number=0)).wait_all()
            await (await h.send(State, "ui_dialog", dialog=ident, args=["closed"])).wait_all()
            return still, (await _ui(h)).ui_asking, (await h.fields(IzRooms))

        still, closed, rooms = _session(steps, ROOMS)
        self.assertEqual(still, ident, "a button never sends the dialog")
        self.assertEqual(SEEN, [("read", "b-1"), ("hand", "b-1")])
        self.assertEqual(rooms["free"], ["b-1: Room 4", "b-1: Room 9"])
        self.assertTrue(rooms["by_hand"])
        self.assertEqual(SAVED, [])
        self.assertEqual(closed, "")

    def test_1_2107_parts_stand_between_the_fields_and_a_wrong_button_is_refused(self) -> None:
        """
        Scenario 1.2107: fields=[ui.field, ui.note, ui.button] drawn in order; a dialog's button declared wrongly
        Given: the move dialog
        When:  it is built; dialogs are declared with a button passing values of its own, asking first, opening a
               dialog, or running a reviewed job
        Then:  the note and the button stand after the field, in the order written; each wrong button is a TypeError
               saying what a dialog's button takes
        """
        text = _text(_page("/t1iz/order", ui.button("Move", "b-1", opens=MOVE)))
        field, note, button = (text.find('"room"'), text.find("The guests are told by mail."),
                               text.find("Enter by hand"))
        self.assertTrue(0 < field < note < button, (field, note, button))
        for wrong in (ui.button("Read", IzRooms.read_rooms, "x"),
                      ui.button("Read", IzRooms.read_rooms, confirm="Read again?"),
                      ui.button("Open", opens=MOVE)):
            with self.subTest(button=wrong.label), self.assertRaisesRegex(TypeError, "dialog's button"):
                ui.dialog("Wrong", wrong, fields=[ui.field("room")], submit=IzRooms.move, check=IzRooms.may_move)
        with self.assertRaisesRegex(TypeError, "dialog's button"):
            ui.dialog("Wrong", ui.button("Send", IzReview.invite), fields=[ui.field("room")], submit=IzRooms.move,
                      check=IzRooms.may_move)


# -- G71: a follow-up question whose answer is a second write -----------------------------------------------------------

class IzMove(ui.State):
    """A booking saved; the other bookings of the same event may move with it, once."""

    reached: list[str] = []

    @ui.action
    def may_move_others(self, key):
        SEEN.append(("check", key))

    @ui.action
    def reach_others(self, key):
        SEEN.append(("reach", key))
        self.reached = [f"{key}/2", f"{key}/3"]

    @ui.action
    def move_others(self, key, values):
        SAVED.append(key)
        return ui.results([{"label": f"{key}/2", "tone": "success", "text": "Moved."},
                           {"label": f"{key}/3", "tone": "warning", "text": "Kept: the room is full."}],
                          title="Other bookings")

    @ui.action
    def save(self, key):
        SAVED.append(("first", key))
        return ui.open_dialog(OTHERS, key)


OTHERS = ui.dialog("Move the other bookings too?", ui.each(IzMove.reached, lambda one: ui.text(one)),
                   ui.button("Read again", IzMove.reach_others),
                   submit=IzMove.move_others, check=IzMove.may_move_others, load=IzMove.reach_others, once=True,
                   submit_label="Move them")
SAVE = "/t1iz/save"


class IzSlow(ui.State):
    """What a move would reach is read slowly, by a job; the move itself is a job too."""

    reached: list[str] = []

    @ui.action
    def may(self, key):
        return None

    @ui.job
    def reach_slowly(self, key):
        yield ui.progress(0.5, "Reading the bookings")
        GO.wait(5)
        self.reached = [f"{key}/2"]

    @ui.job
    def move_all(self, key, values):
        SAVED.append(("job", key))
        return ui.results([{"label": f"{key}/2", "tone": "success", "text": "Moved."}])


SLOW = ui.dialog("Move every booking?", ui.each(IzSlow.reached, lambda one: ui.text(one)),
                 submit=IzSlow.move_all, check=IzSlow.may, load=IzSlow.reach_slowly, once=True)


class IzPlain(ui.State):
    @ui.action
    def write(self, key, values):
        SAVED.append(key)


class TestCluster01iz_SecondWrite(SimpleTestCase):
    """1.2108-1.2110: read what a second write reaches, write once, keep what happened in the dialog."""

    def setUp(self) -> None:
        SAVED.clear()
        SEEN.clear()
        GO.clear()

    def test_1_2108_a_dialog_reads_what_it_reaches_and_reads_again_without_closing(self) -> None:
        """
        Scenario 1.2108: ui.dialog(load=State.reach_others) and a "Read again" button with the same handler
        Given: a save whose handler asks ui.open_dialog(OTHERS, key); OTHERS reads what it reaches with load=
        When:  the booking is saved; "Read again" is pressed; the load's event is sent straight with another key
        Then:  the dialog opens after the check, the load ran with the server's key and filled the body; "Read
               again" read again without closing; the straight event ran nothing
        """
        _page(SAVE, ui.button("Save", IzMove.save, "b-7"), overlays=[OTHERS])

        async def steps(h):
            await (await h.send(IzMove, "save", key="b-7")).wait_all()
            ident = (await _ui(h)).ui_asking
            await (await h.send(State, "ui_dialog_press", dialog=ident, number=0)).wait_all()
            await (await h.send(IzMove, "reach_others", key="other")).wait_all()
            return ident, (await _ui(h)).ui_asking, (await h.fields(IzMove))["reached"]

        ident, still, reached = _session(steps, SAVE)
        self.assertTrue(ident)
        self.assertEqual(still, ident)
        self.assertEqual(SEEN, [("check", "b-7"), ("reach", "b-7"), ("check", "b-7"), ("reach", "b-7")])
        self.assertEqual(reached, ["b-7/2", "b-7/3"])

    def test_1_2109_the_second_write_runs_once_and_its_results_stay_in_the_dialog(self) -> None:
        """
        Scenario 1.2109: ui.dialog(once=True) and the submit's ui.results
        Given: the open OTHERS dialog for "b-7"
        When:  it is sent; sent again; "Read again" is pressed after the write; it is closed; a dialog with
               once=True and no check is opened by a button
        Then:  the write ran once; the dialog stays open, written, and holds the two result lines (not the results
               dialog); the second send and the button run nothing; Close empties what it held; the page without a
               check is refused (PageError naming check=)
        """
        _page(SAVE, ui.button("Save", IzMove.save, "b-7"), overlays=[OTHERS])

        async def steps(h):
            await (await h.send(IzMove, "save", key="b-7")).wait_all()
            ident = (await _ui(h)).ui_asking
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={})).wait_all()
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={})).wait_all()
            await (await h.send(State, "ui_dialog_press", dialog=ident, number=0)).wait_all()
            held = await _ui(h)
            after = (held.ui_asking, held.ui_dialog_written, list(held.ui_dialog_results))
            shown = (await h._state(jobparts.ResultsView)).asking
            await (await h.send(State, "ui_ask_close", open=False)).wait_all()
            held = await _ui(h)
            return ident, after, shown, (held.ui_asking, held.ui_dialog_written, list(held.ui_dialog_results))

        ident, after, shown, closed = _session(steps, SAVE)
        self.assertEqual(SAVED, [("first", "b-7"), "b-7"])
        self.assertEqual(after[0], ident)
        self.assertEqual(after[1], ident)
        self.assertEqual([one["label"] for one in after[2]], ["b-7/2", "b-7/3"])
        self.assertEqual(after[2][1]["text"], "Kept: the room is full.")
        self.assertFalse(shown, "the results stay in the dialog, not in the results dialog")
        self.assertEqual(SEEN.count(("reach", "b-7")), 1, "a written dialog's button runs nothing")
        self.assertEqual(closed, ("", "", []))
        once = ui.dialog("Write once", fields=[ui.field("note")], submit=IzPlain.write, once=True)
        with self.assertRaisesRegex(PageError, "check="):
            _page("/t1iz/once", ui.button("Write", "k", opens=once))

    def test_1_2110_a_slow_read_and_a_job_write_show_their_progress_in_the_dialog(self) -> None:
        """
        Scenario 1.2110: load= an @ui.job; submit= an @ui.job with once=True
        Given: SLOW, whose read waits and whose move is a job returning ui.results
        When:  the page is built; the dialog opens; it is sent while the read runs; the read ends; it is sent
        Then:  the dialog draws the read's progress and the submit greyed while it runs; the send during the read
               is refused in words ("Still checking.") and writes nothing; the dialog opens without waiting for the
               read; after the read the move runs once, the dialog stays open and holds its result line
        """
        text = _text(_page("/t1iz/slow", ui.button("Move all", "e-1", opens=SLOW)))
        self.assertIn("Still checking.", text)
        self.assertIn("rfds-progress", text)
        ident = _ident(text)

        async def steps(h):
            opening = await h.send(State, "ui_dialog", dialog=ident, args=["e-1"])
            await _until(h, lambda s: dict(s.ui_running).get("IzSlow.reach_slowly"))
            opened = (await _ui(h)).ui_asking
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={})).wait_all()
            early, toasts = list(SAVED), _toasts(h)
            GO.set()
            await opening.wait_all()
            await _until(h, lambda s: not dict(s.ui_running).get("IzSlow.reach_slowly"))
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={})).wait_all()
            await _until(h, lambda s: list(s.ui_dialog_results))
            held = await _ui(h)
            return opened, early, toasts, (held.ui_asking, held.ui_dialog_written, list(held.ui_dialog_results))

        opened, early, toasts, after = _session(steps, "/t1iz/slow")
        self.assertEqual(opened, ident)
        self.assertEqual(early, [])
        self.assertIn("Still checking.", toasts)
        self.assertEqual(SAVED, [("job", "e-1")])
        self.assertEqual(after[0], ident)
        self.assertEqual(after[1], ident)
        self.assertEqual([one["label"] for one in after[2]], ["e-1/2"])


# -- G72: a searched choice that speaks about its list ------------------------------------------------------------------

class IzPick(ui.State):
    """A room picked for an event: rooms by wing, one with its seats, one booked."""

    @ui.rows
    def rooms(self, search):
        rows = [{"id": "r1", "label": "Room 1", "group": "North wing", "note": "12 seats"},
                {"id": "r2", "label": "Room 2", "group": "North wing"},
                {"id": "r3", "label": "Room 3", "group": "South wing"}]
        if BOOKED["r2"]:
            rows[1]["disabled"] = "Booked all day."
        found = [one for one in rows if search.lower() in one["label"].lower()]
        return ui.matches(found, note="Showing 3 of 40 rooms.")

    @ui.action
    def book(self, values):
        SAVED.append(values["room"])


PICK = "/t1iz/pick"


def pick_form():
    return ui.form(title="Book a room", submit=IzPick.book,
                   fields=[ui.field("room", options=IzPick.rooms, required=True, help="Rooms of this site.")])


class TestCluster01iz_SearchedChoice(SimpleTestCase):
    """1.2111: a searched choice says something about its list, groups, notes and disables its options."""

    def setUp(self) -> None:
        SAVED.clear()
        BOOKED["r2"] = False

    def test_1_2111_a_searched_choice_speaks_and_a_disabled_option_is_refused_on_the_server(self) -> None:
        """
        Scenario 1.2111: ui.matches(rows, note=) and rows with "group", "note" and "disabled"
        Given: rooms in two wings, one with a second line; room 2 offered, then booked
        When:  the form is built; the field is searched; room 2 is booked and the field searched again; the form
               is sent with room 2, then room 1
        Then:  the field shows the server's line under it and draws a heading per wing; the matches carry each
               wing once (on its first room), the second line and, once booked, room 2 disabled with its reason;
               room 2, offered before, is refused at the field in the reason's words and nothing is booked; room 1
               is booked
        """
        text = _text(pick_form().build(Build(page="t1iz_pick", route=PICK)))
        self.assertIn("ui_matches_said", text)
        self.assertIn("lex-choice-heading", text)

        async def steps(h):
            first = await h.search(IzPick.book, "room", "")
            BOOKED["r2"] = True
            second = await h.search(IzPick.book, "room", "")
            said = dict((await _ui(h)).ui_matches_said)
            await (await h.send(IzPick, "book", values={"room": "r2", "room__shown": "Room 2"})).wait_all()
            invalid = dict((await _ui(h)).ui_invalid)
            await (await h.send(IzPick, "book", values={"room": "r1", "room__shown": "Room 1"})).wait_all()
            return first, second, said, invalid

        first, second, said, invalid = _session(steps, PICK)
        self.assertEqual([one.get("heading", "") for one in first], ["North wing", "", "South wing"])
        self.assertEqual(set(first[2]), {"value", "label", "heading", "group"}, "only what the row gives")
        self.assertEqual(first[0]["description"], "12 seats")
        self.assertFalse(first[1].get("disabled"))
        self.assertTrue(second[1]["disabled"])
        self.assertEqual(second[1]["description"], "Booked all day.")
        self.assertEqual(list(said.values()), ["Showing 3 of 40 rooms."])
        self.assertEqual(invalid.get("IzPick.book|room"), "Booked all day.")
        self.assertEqual(SAVED, ["r1"])
        with self.assertRaises(TypeError):
            ui.matches([{"id": 1, "label": "One"}], note=3)


# -- G74: a reviewed snapshot without a workspace ------------------------------------------------------------------------

class IzReview(ui.State):
    """Invitations sent after a review; the reviewed guest list is what is sent."""

    def _guests(self, event_id: str):
        return ui.summary(ui.fact("Event", event_id), value={"event": event_id, "guests": ["g-1", "g-2"]})

    def _too_many(self, event_id: str):
        return ui.summary(ui.fact("Event", event_id), value="g" * (review.SNAPSHOT_BYTES + 1))

    @ui.job(confirm=ui.review("Send the invitations", summary="_guests", snapshot=True))
    def invite(self, event_id: str, reviewed=None):
        SAVED.append((event_id, reviewed))

    @ui.job(confirm=ui.review("Send every invitation", summary="_too_many", snapshot=True))
    def invite_all(self, event_id: str, reviewed=None):
        SAVED.append((event_id, reviewed))


class TestCluster01iz_ReviewedValue(SimpleTestCase):
    """1.2112: a reviewed job keeps a small reviewed value without a workspace."""

    def setUp(self) -> None:
        SAVED.clear()
        review.clear()

    def test_1_2112_a_small_reviewed_value_is_kept_in_the_reviews_own_record(self) -> None:
        """
        Scenario 1.2112: @ui.job(confirm=ui.review(..., snapshot=True)) without workspace=
        Given: a reviewed invitation job and one whose reviewed value is larger than review.SNAPSHOT_BYTES
        When:  the first review opens and is confirmed; the second review opens; values are kept past a person's
               budget
        Then:  the job receives the reviewed value as it was shown; the large value is the summary's failure (a
               toast naming workspace=) and no review opens; a person's oldest kept values go first, never another
               person's
        """
        async def steps(h):
            job = f"{__name__}.IzReview.invite"
            await (await h.send(jobparts.ReviewView, "open", dialog="iz-review", job=job, args=["e-1"])).wait_all()
            await (await h.send(jobparts.ReviewView, "confirm")).wait_all()
            await _until(h, lambda s: not dict(s.ui_running).get("IzReview.invite"))
            big = f"{__name__}.IzReview.invite_all"
            await (await h.send(jobparts.ReviewView, "open", dialog="iz-review", job=big, args=["e-2"])).wait_all()
            return (await h._state(jobparts.ReviewView)).asking, _toasts(h)

        asking, toasts = _session(steps, "/t1iz/review")
        self.assertEqual(SAVED, [("e-1", {"event": "e-1", "guests": ["g-1", "g-2"]})])
        self.assertEqual(asking, "")
        self.assertTrue(toasts)
        kept = [review.issue(tab="t", owner="ada", job="j", call=str(n), value="v" * 1000) for n in range(3)]
        other = review.issue(tab="u", owner="bo", job="j", call="0", value="v" * 1000)
        old = review.SNAPSHOT_PERSON_BYTES
        review.SNAPSHOT_PERSON_BYTES = 2500
        try:
            review.issue(tab="t", owner="ada", job="j", call="3", value="v" * 1000)
        finally:
            review.SNAPSHOT_PERSON_BYTES = old
        self.assertFalse(review.live(kept[0], tab="t", owner="ada"), "the person's oldest kept value went")
        self.assertTrue(review.live(kept[2], tab="t", owner="ada"))
        self.assertTrue(review.live(other, tab="u", owner="bo"), "never another person's")


# -- G75: a dialog declared by the job that opens it ---------------------------------------------------------------------

class IzAfter(ui.State):
    """A job books the rooms, then asks where to go next."""

    @ui.action
    def go_to_rooms(self, key):
        return ui.goto(f"/t1iz/rooms?booking={key}")


NEXT = ui.dialog("Rooms booked", ui.text("The rooms are booked."), ui.button("Open the rooms", IzAfter.go_to_rooms))


class IzBook(ui.State):
    @ui.job(opens_after=NEXT)
    def book_all(self):
        SAVED.append("booked")
        return ui.open_dialog(NEXT, "e-5")


class TestCluster01iz_OpensAfter(SimpleTestCase):
    """1.2113: a job declares the dialog it opens after it; that dialog's button navigates."""

    def setUp(self) -> None:
        SAVED.clear()

    def test_1_2113_a_jobs_dialog_opens_on_a_page_that_does_not_list_it(self) -> None:
        """
        Scenario 1.2113: @ui.job(opens_after=NEXT) and a page holding only the job's button
        Given: a page with "Book all" (no overlays=); NEXT holds a button that goes to the rooms
        When:  the page is built; the job runs; the dialog's button is pressed; the dialog is opened by its id from
               the browser; opens_after= is not a dialog
        Then:  the page holds NEXT; the job's ui.open_dialog opens it with its value; the button's handler gets
               "e-5" and goes to the rooms; a browser naming the dialog opens nothing; a wrong opens_after= is a
               TypeError
        """
        route = "/t1iz/book"
        _page(route, ui.button("Book all", IzBook.book_all))
        self.assertIsNotNone(dialogs.on_page(dialogs.name_of(NEXT), route))

        async def steps(h):
            await (await h.send(IzBook, "book_all")).wait_all()
            await _until(h, lambda s: s.ui_asking)
            ident = (await _ui(h)).ui_asking
            await (await h.send(State, "ui_dialog_press", dialog=ident, number=0)).wait_all()
            gone = [one.path for one in h.results if isinstance(one, results.Goto)]
            await (await h.send(State, "ui_ask_close", open=False)).wait_all()
            await (await h.send(State, "ui_dialog", dialog=ident, args=["picked"])).wait_all()
            return ident, gone, (await _ui(h)).ui_asking

        ident, gone, reopened = _session(steps, route)
        self.assertTrue(ident)
        self.assertEqual(SAVED, ["booked"])
        self.assertEqual(gone, ["/t1iz/rooms?booking=e-5"])
        self.assertEqual(reopened, "")
        with self.assertRaises(TypeError):
            ui.job(opens_after="NEXT")


# -- G76: a field-less confirmation only the server runs; G77: words that follow a value --------------------------------

class IzCancel(ui.State):
    """Bookings cancelled together; the dialog lists what it reaches and its words follow the flow."""

    reached: list[str] = []
    flow_title: str = "Cancel the bookings?"
    flow_action: str = "Cancel them"

    @ui.action
    def may_cancel(self, key):
        self.reached = [f"{key}/1", f"{key}/2"]

    @ui.action
    def cancel_all(self, key, values):
        SAVED.append((key, dict(values)))

    @ui.action
    def cancel_plain(self, key, values):
        SAVED.append(("plain", key))


CANCEL = ui.dialog(IzCancel.flow_title, ui.each(IzCancel.reached, lambda one: ui.text(one)),
                   submit=IzCancel.cancel_all, check=IzCancel.may_cancel, submit_label=IzCancel.flow_action)


class TestCluster01iz_ConfirmAndWords(SimpleTestCase):
    """1.2114-1.2115: a field-less confirmation runs only from the server; its words follow state values."""

    def setUp(self) -> None:
        SAVED.clear()

    def test_1_2114_a_field_less_confirmation_lists_what_it_reaches_and_runs_only_from_its_dialog(self) -> None:
        """
        Scenario 1.2114: ui.dialog(title, ui.each(...), submit=, check=) without fields
        Given: CANCEL, whose check works out the bookings it reaches
        When:  the page is built; the dialog opens for "e-3"; it is sent; its submit is sent straight; a dialog
               without fields and without check= is opened by a button
        Then:  it builds; the body lists e-3/1 and e-3/2; the submit runs once with an empty values dict; the
               straight event runs nothing; the check-less one is refused when the page is built (PageError naming
               check=)
        """
        text = _text(_page("/t1iz/cancel", ui.button("Cancel bookings", "e-3", opens=CANCEL)))
        ident = _ident(text)

        async def steps(h):
            await (await h.send(State, "ui_dialog", dialog=ident, args=["e-3"])).wait_all()
            reached = (await h.fields(IzCancel))["reached"]
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={})).wait_all()
            await (await h.send(IzCancel, "cancel_all", key="e-9", values={})).wait_all()
            return reached

        reached = _session(steps, "/t1iz/cancel")
        self.assertEqual(reached, ["e-3/1", "e-3/2"])
        self.assertEqual(SAVED, [("e-3", {})])
        plain = ui.dialog("Cancel?", ui.text("Every booking."), submit=IzCancel.cancel_plain)
        with self.assertRaisesRegex(PageError, "check="):
            _page("/t1iz/cancel-plain", ui.button("Cancel", "e-4", opens=plain))

    def test_1_2115_a_dialogs_title_and_submit_words_follow_state_values(self) -> None:
        """
        Scenario 1.2115: ui.dialog(State.flow_title, ..., submit_label=State.flow_action)
        Given: CANCEL
        When:  it is built
        Then:  the submit's words are the state value (named by the handler while it is empty), as the title is
        """
        text = _text(_page("/t1iz/words", ui.button("Cancel bookings", "e-3", opens=CANCEL)))
        self.assertIn(str(IzCancel.flow_action), text)
        self.assertIn(str(IzCancel.flow_title), text)
        self.assertIn("Cancel all", text, "the handler's name while the value is empty")


# -- the docs --------------------------------------------------------------------------------------------------------------

class TestCluster01iz_Docs(SimpleTestCase):
    """1.2116: the docs say what batch O added."""

    def test_1_2116_the_docs_name_each_new_part(self) -> None:
        """
        Scenario 1.2116: lex.ui's docstring and the docs pages
        Given: the repository's docs
        When:  they are read
        Then:  lex.ui names ui.matches, load=, once=, opens_after=; the dialogs page names the dialog's buttons,
               load=, once=, field-less confirmations and submit_label as a value; the fields page names
               ui.matches, "group", "note" and "disabled"; the jobs page names opens_after= and snapshot without
               workspace=
        """
        root = Path(__file__).resolve().parents[4]
        lex_ui = (root / "lex" / "ui.py").read_text()
        for word in ("ui.matches", "load=", "once=", "opens_after="):
            self.assertIn(word, lex_ui)
        pages = "\n".join(one.read_text() for one in (root / "docs_site" / "content").rglob("*.md"))
        for word in ("ui_dialog_press", "once=True", "load=", "ui.matches", '"disabled"', "opens_after=",
                     "snapshot=True"):
            self.assertIn(word, pages)
