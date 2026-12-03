"""lex.ui family G, the gaps the second adoption pass found: a reviewed job on a table's rows, a summary that writes, a
toned figure, a help that holds more than a sentence.

Intent: "send these ticked rows" and "approve this group" are exactly the writes a person must review first, so a
reviewed job (@ui.job(confirm=ui.review(...))) is a table's ticked-rows or group action: the review shows what the
server found for the ticked rows (never the table's token), the one-time key binds to that exact set, and the job
runs with the same rows, checked against the table again as it starts. A summary may write fields of its own state
that the page shows when asked to (summary_writes=True) and never otherwise. ui.stat takes RFDS's status tone, a
state value too; ui.help takes lines, ui.text, ui.note and ui.each over a state list. A regression opens the review
with the table's token, lets a key armed for one selection start another, runs the job on a row that went, writes
state from a read-only summary, or draws a tone with a raw class name.
Cluster 1hf -- scenarios 1.1382-1.1399. Type: U.
Covers: lex/lex_app/reflex/ui/pages/jobparts.py (ReviewView.open), lex/lex_app/reflex/ui/handlers.py (job: the review's
call after the table's rows are given), lex/lex_app/reflex/ui/review.py (review(summary_writes=)),
lex/lex_app/reflex/ui/pages/table_parts.py (reviewed jobs allowed), lex/lex_app/reflex/ui/pages/vocab.py (stat tone,
help parts), lex/lex_app/reflex/_js/lex_rfds.css (the tone's colour).
Run: python -m lex pytest lex/test_project/tests/init/test_1hf_ui_adoption_gaps.py -v
"""

from __future__ import annotations

import asyncio
import re

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex._js import HERE
from lex.lex_app.reflex.ui import private, review, table_actions, testing, workspace
from lex.lex_app.reflex.ui.pages import jobparts, rows_table
from lex.lex_app.reflex.ui.pages.parts import Build

pytestmark = pytest.mark.init

SENT: list = []
SEEN: list = []
HIDDEN: set = set()
STALE = "This review is no longer current. Open it again."
ROWS = [{"id": 1, "name": "Ada", "folder": "x"}, {"id": 2, "name": "Grace", "folder": "x"},
        {"id": 3, "name": "Alan", "folder": "y"}]


class SendState(ui.State):
    """People to pay: reviewed jobs for the ticked rows, one row, a group; and summaries that write."""

    note: str = ""
    plan: str = ""

    @ui.rows
    def people(self):
        return [row for row in ROWS if row["id"] not in HIDDEN]

    def _rows_summary(self, keys):
        SEEN.append(("keys", keys))
        return [ui.fact("People", len(keys)), ui.fact("Keys", ", ".join(keys))]

    @ui.job(confirm=ui.review("Send the payments", summary="_rows_summary", acknowledge=["I checked them"]))
    def pay(self, keys):
        SENT.append(("pay", list(keys)))

    def _one_summary(self, key):
        SEEN.append(("key", key))
        return [ui.fact("Person", key)]

    @ui.job(confirm=ui.review("Pay one", summary="_one_summary"))
    def pay_one(self, key):
        SENT.append(("pay_one", key))

    def _group_summary(self, group):
        SEEN.append(("group", group))
        return [ui.fact("Folder", group)]

    @ui.job(confirm=ui.review("Pay the folder", summary="_group_summary"))
    def pay_group(self, group):
        SENT.append(("pay_group", group))

    def _writing_summary(self, ident: str):
        self.plan = f"plan for {ident}"
        return [ui.fact("Plan", self.plan)]

    @ui.job(confirm=ui.review("Send writing", summary="_writing_summary", summary_writes=True))
    def send_writing(self, ident: str):
        SENT.append(("writing", ident))

    @ui.job(confirm=ui.review("Send reading", summary="_writing_summary"))
    def send_reading(self, ident: str):
        SENT.append(("reading", ident))

    def _failing_summary(self, ident: str):
        self.plan = "half done"
        raise RuntimeError("the other system is away")

    @ui.job(confirm=ui.review("Send failing", summary="_failing_summary", summary_writes=True))
    def send_failing(self, ident: str):
        SENT.append(("failing", ident))


JOB = f"{__name__}.SendState"
DIALOG = "pay-review"


def people_table():
    return ui.table(SendState.people, columns=["name"], select="many", group_by="folder", actions=[
        ui.button("Pay", SendState.pay, needs="many"), ui.button("Pay one", SendState.pay_one, needs="one")],
        group_actions=[ui.button("Pay folder", SendState.pay_group)])


def _built(route: str = "/pay"):
    table = people_table()
    text = str(table.build(Build(page="pay", route=route, caption="Pay")))
    return text, rows_table._CACHE_BY_TABLE[table]


def _token(state, rest: str = "") -> str:
    return table_actions.TOKEN + state.get_full_name() + rest


def _session(state, steps, route="/pay"):
    async def scenario():
        async with testing.Harness(user="anna") as h:
            await h.open_tab(route)
            await (await h.send(state, "open"))
            return await steps(h)

    return asyncio.run(scenario())


async def _tick(h, state, *keys):
    for key in keys:
        await (await h.send(state, "toggle_row", row_id=key))


async def _open(h, job, args):
    await (await h.send(jobparts.ReviewView, "open", dialog=DIALOG, job=f"{JOB}.{job}", args=args)).wait_all()
    return await h._state(jobparts.ReviewView)


async def _open_job(h, job_id, args):
    await (await h.send(jobparts.ReviewView, "open", dialog=DIALOG, job=job_id, args=args)).wait_all()


async def _confirm(h, ticks=1):
    for index in range(ticks):
        await (await h.send(jobparts.ReviewView, "tick", index=index, value=True))
    await (await h.send(jobparts.ReviewView, "confirm")).wait_all()


def _told(h) -> list:
    return [one.message for one in h.results if hasattr(one, "message")] + [o.message for o in h.outcomes
                                                                         if o.kind == "refused"]


class TestCluster01hf_AdoptionGaps(SimpleTestCase):
    """Cluster 1hf: family G."""

    def setUp(self):
        review.clear()
        workspace.clear()
        private.clear()
        SENT.clear()
        SEEN.clear()
        HIDDEN.clear()

    def test_01_1382_a_reviewed_job_builds_as_a_tables_ticked_rows_and_group_action(self):
        """
        Scenario 1.1382 (G-1): the build refusal is gone for exactly these two places
        Given: reviewed jobs taking keys, key and group
        When: a table with select="many", pay (needs="many"), pay one (needs="one") and a group action is built
        Then: it builds, with a review dialog for each button; the click names the table, the review is opened by
              the server (ReviewView.open); a ui.dialog's submit with the same job is still refused
        """
        text, state = _built()
        # Four review references since batch T (1.2017): the group action's button is drawn twice -- on the wide
        # table's group row and on the narrow view's group card (a phone). Only one of the two is on screen, and both
        # open the same single review dialog, so one press is one review and one run.
        self.assertEqual(text.count("-review-"), 4, "a review reference for each button as drawn: 2 toolbar, 2 group")
        ids = set(re.findall(r'[\w]+-review-[\w-]+', text))
        self.assertEqual(len(ids), 3, f"three review dialogs (pay, pay one, the group action), not one per drawing: {sorted(ids)}")
        self.assertIn('"data-lex-group-card"', text.replace('": "', '":"'), "the narrow view's group card")
        self.assertIn(_token(state), text, "the click names the table")
        with self.assertRaises(TypeError) as caught:
            ui.dialog("Pay", fields=[ui.field("note")], submit=SendState.pay)
        self.assertIn("review cannot open there", str(caught.exception))

    def test_02_1383_the_review_shows_facts_for_the_ticked_rows_and_never_the_token(self):
        """
        Scenario 1.1383: the summary's argument is what the server found
        Given: the table open with Ada, Grace and Alan; Ada and Grace ticked
        When: the review of pay opens (the browser sends the table's token); then of pay_one with one tick; of
              pay_group for the folder "x" (the token and the group's value)
        Then: the summaries got ["1", "2"], "3" and "x", never the token; the facts show them
        """
        _, state = _built()

        async def steps(h):
            await _tick(h, state, "1", "2")
            many = await _open(h, "pay", [_token(state)])
            shown = [(f["label"], f["value"]) for f in many.facts]
            await (await h.send(jobparts.ReviewView, "cancel", open=False))
            await (await h.send(state, "clear_selection"))
            await _tick(h, state, "3")
            await _open(h, "pay_one", [_token(state)])
            await (await h.send(jobparts.ReviewView, "cancel", open=False))
            group = await _open(h, "pay_group", [_token(state, "|x")])
            return shown, [(f["label"], f["value"]) for f in group.facts]

        shown, group = _session(state, steps)
        self.assertEqual(shown, [("People", "2"), ("Keys", "1, 2")])
        self.assertEqual(SEEN, [("keys", ["1", "2"]), ("key", "3"), ("group", "x")])
        self.assertEqual(group, [("Folder", "x")])
        self.assertFalse([one for one in SEEN if table_actions.TOKEN in repr(one)], "the token is never an argument")

    def test_03_1384_the_job_runs_with_exactly_the_reviewed_keys(self):
        """
        Scenario 1.1384: confirm starts the job with what was reviewed
        Given: Ada and Grace ticked, the review of pay opened
        When: the box is ticked and Confirm pressed; the same for pay_one (Alan) and the group "y"
        Then: pay ran once with ["1", "2"], pay_one with "3", pay_group with "y"; nothing else ran
        """
        _, state = _built()

        async def steps(h):
            await _tick(h, state, "1", "2")
            await _open(h, "pay", [_token(state)])
            await _confirm(h)
            await (await h.send(state, "clear_selection"))
            await _tick(h, state, "3")
            await _open(h, "pay_one", [_token(state)])
            await _confirm(h, ticks=0)
            await _open(h, "pay_group", [_token(state, "|y")])
            await _confirm(h, ticks=0)

        _session(state, steps)
        self.assertEqual(SENT, [("pay", ["1", "2"]), ("pay_one", "3"), ("pay_group", "y")])

    def test_04_1385_a_key_armed_for_one_selection_cannot_start_another(self):
        """
        Scenario 1.1385: the key is bound to the exact key set
        Given: Ada and Grace ticked and the review of pay open
        When: Grace is unticked while it is open and Confirm pressed; then a script sends pay's event with the
              table's token and a key armed for the other selection
        Then: the job does not run either time; the person is told the review is no longer current
        """
        _, state = _built()

        async def steps(h):
            await _tick(h, state, "1", "2")
            view = await _open(h, "pay", [_token(state)])
            held = view._key
            await _tick(h, state, "2")
            await _confirm(h)
            first = _told(h).count(STALE)
            await (await h.send(state, "clear_selection"))
            await _tick(h, state, "1", "3")                     # another selection, the key of the first review
            await (await h.send(SendState, "pay", keys=_token(state), ui_review=held)).wait_all()
            return first, _told(h).count(STALE)

        first, second = _session(state, steps)
        self.assertEqual(SENT, [])
        self.assertGreaterEqual(first, 1, "the changed selection was told")
        self.assertGreater(second, first, "the forged start with the old key was told again")

    def test_05_1386_a_row_gone_between_review_and_confirm_is_refused(self):
        """
        Scenario 1.1386: the rows are checked against the table again as the job starts
        Given: Ada and Grace ticked and the review of pay open
        When: Grace leaves the rows the table holds, and Confirm is pressed
        Then: the job does not run; the person is told "A row you chose is no longer in the table. ..."; the
              review's key is gone (pressing again runs nothing)
        """
        _, state = _built()

        async def steps(h):
            await _tick(h, state, "1", "2")
            view = await _open(h, "pay", [_token(state)])
            held = view._key
            HIDDEN.add(2)
            rows_table._KEPT.clear()
            await _confirm(h)
            gone = list(_told(h))
            HIDDEN.clear()                                      # the row is back: only the ended key can refuse
            rows_table._KEPT.clear()
            await _tick(h, state, "2")
            await (await h.send(SendState, "pay", keys=_token(state), ui_review=held)).wait_all()
            return gone, _told(h), held in review._KEYS

        gone, after, alive = _session(state, steps)
        self.assertEqual(SENT, [], "the review's key ended with the refusal: it starts nothing even with the row back")
        self.assertTrue(any(one.startswith("A row you chose is no longer in the table.") for one in gone), gone)
        self.assertGreater(after.count(STALE), gone.count(STALE), "the old key is refused as no longer current")
        self.assertFalse(alive)

    def test_06_1387_a_summary_writes_its_state_only_when_declared_to(self):
        """
        Scenario 1.1387 (G-2): summary_writes=True
        Given: two jobs whose summary sets self.plan, one declared with summary_writes=True
        When: each review opens; then a third, declared to write, whose summary sets a field and fails
        Then: the page's state holds "plan for A" after the writing review opened, nothing after the reading one;
              the failed summary wrote nothing (the field keeps the earlier plan) and told the person; the review of the writing job shows its fact
        """
        async def steps(h):
            await _open(h, "send_reading", ["A"])
            after_read = (await h._state(SendState)).plan
            await (await h.send(jobparts.ReviewView, "cancel", open=False))
            view = await _open(h, "send_writing", ["A"])
            after_write = (await h._state(SendState)).plan
            facts = [(f["label"], f["value"]) for f in view.facts]
            await (await h.send(jobparts.ReviewView, "cancel", open=False))
            await _open(h, "send_failing", ["A"])
            return after_read, after_write, facts, (await h._state(SendState)).plan, _told(h)

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                return await steps(h)

        after_read, after_write, facts, after_fail, told = asyncio.run(scenario())
        self.assertEqual(after_read, "", "a summary only reads unless declared otherwise")
        self.assertEqual(after_write, "plan for A")
        self.assertEqual(facts, [("Plan", "plan for A")])
        self.assertEqual(after_fail, "plan for A", "a summary that failed wrote nothing: the earlier value stays")
        self.assertTrue(told, "the failure was told")

    def test_07_1388_summary_writes_is_a_boolean(self):
        """
        Scenario 1.1388: the option is checked where it is written
        When: ui.review(summary_writes="yes") and summary_writes=True are written
        Then: the first is a TypeError saying True or False; the second is a review that may write
        """
        with self.assertRaises(TypeError) as caught:
            ui.review("Send", summary="_s", summary_writes="yes")
        self.assertIn("True or False", str(caught.exception))
        self.assertTrue(ui.review("Send", summary="_s", summary_writes=True).summary_writes)
        self.assertFalse(ui.review("Send", summary="_s").summary_writes)

    def test_08_1389_a_stat_takes_a_tone_from_rfds_tokens(self):
        """
        Scenario 1.1389 (G-3): ui.stat(tone=)
        When: a stat is built with tone="warning", one with a state value as its tone, one without, and one with
              tone="great"; lex-app's stylesheet is read
        Then: the tile carries the tone as data (never a class name); the state's value is bound; a stat without
              a tone carries none; "great" is refused naming the four tones; the stylesheet colours each tone's
              value with RFDS's status token of that name
        """
        class Gaps(ui.State):
            tone: str = "danger"

        warned = str(ui.stat("Rows without a date", 2, tone="warning").build(Build(page="s", route="/s")))
        self.assertIn("data-lex-stat-tone", warned)
        self.assertIn("warning", warned)
        bound = str(ui.stat("Gaps", 2, tone=Gaps.tone).build(Build(page="s", route="/s")))
        self.assertRegex(bound, r'"data-lex-stat-tone":[\w]+gaps\.tone', "the state's value is bound")
        plain = str(ui.stat("Rows", 2).build(Build(page="s", route="/s")))
        self.assertNotIn("data-lex-stat-tone", plain)
        with self.assertRaises(ValueError) as caught:
            ui.stat("Rows", 2, tone="great")
        self.assertIn("success, warning, danger, info", str(caught.exception))
        css = (HERE / "lex_rfds.css").read_text(encoding="utf-8")
        for tone in ("success", "warning", "danger", "info"):
            with self.subTest(tone=tone):
                self.assertIn(f'[data-lex-stat-tone="{tone}"]', css)
                self.assertIn(f"var(--rfds-color-status-{tone}-fg)", css)

    def test_09_1390_a_help_takes_lines_text_and_a_list_from_the_state(self):
        """
        Scenario 1.1390 (G-4): ui.help(parts)
        Given: a state holding a list of hints
        When: ui.help is built with a sentence, a list of lines, a ui.text, a ui.each over the state's list and a
              list mixing a line and a ui.note
        Then: each builds a toggletip holding its lines (a paragraph each) and parts; the list from the state is a
              foreach; the sentence builds as before
        """
        class Hints(ui.State):
            lines: list[str] = ["Rows without a date are skipped."]

        build = lambda part: str(part.build(Build(page="h", route="/h")))  # noqa: E731
        sentence = build(ui.help("Net of fees."))
        listed = build(ui.help(["First line.", "Second line."]))
        text = build(ui.help(ui.text("A text part.")))
        each = build(ui.help(ui.each(Hints.lines, lambda line: ui.text(line))))
        mixed = build(ui.help(["A line.", ui.note("A note part.")]))
        self.assertIn("Net of fees.", sentence)
        self.assertTrue("First line." in listed and "Second line." in listed)
        self.assertIn("A text part.", text)
        self.assertIn("Array.prototype.map.call", each.replace("array.prototype", "Array.prototype"))
        self.assertIn("hints", each.lower(), "the list comes from the state")
        self.assertTrue("A line." in mixed and "A note part." in mixed)

    def test_10_1391_a_help_refuses_what_it_cannot_show(self):
        """
        Scenario 1.1391: ui.help is checked where it is written
        When: ui.help([]), ui.help(ui.button(...)), ui.help(3) are written
        Then: each is refused saying what a help takes
        """
        for make, word in ((lambda: ui.help([]), "at least one line"),
                           (lambda: ui.help(ui.button("Go", SendState.pay_one, "1")), "ui.text, ui.note"),
                           (lambda: ui.help(3), "a sentence, a list of lines")):
            with self.subTest(word=word), self.assertRaises((TypeError, ValueError)) as caught:
                make()
            self.assertIn(word, str(caught.exception))

    def test_11_1392_the_same_rows_ticked_in_another_order_are_one_review(self):
        """
        Scenario 1.1392: the key is bound to the rows, not to the order they were ticked in
        Given: Grace then Ada ticked, the review of pay open
        When: the ticks are cleared and the same two rows ticked as Ada then Grace, and Confirm pressed
        Then: the summary got ["1", "2"], and pay ran once with ["1", "2"]
        """
        _, state = _built()

        async def steps(h):
            await _tick(h, state, "2", "1")
            await _open(h, "pay", [_token(state)])
            await (await h.send(state, "clear_selection"))
            await _tick(h, state, "1", "2")
            await _confirm(h)

        _session(state, steps)
        self.assertEqual(SEEN, [("keys", ["1", "2"])])
        self.assertEqual(SENT, [("pay", ["1", "2"])])

    def test_12_1393_another_tables_selection_cannot_spend_the_key(self):
        """
        Scenario 1.1393: the key is bound to the table as well as the rows
        Given: two tables holding the job pay, Ada ticked in each; the review of pay opened from the first
        When: pay is sent with the second table's token and the first review's key; then with the first's
        Then: the first is refused as no longer current and runs nothing; the refusal ended the review, so the second
              runs nothing either
        """
        _, state = _built()
        other = people_table()
        other.build(Build(page="pay2", route="/pay2", caption="Pay"))
        second = rows_table._CACHE_BY_TABLE[other]

        async def steps(h):
            await _tick(h, state, "1")
            await (await h.send(second, "open"))
            await _tick(h, second, "1")
            held = (await _open(h, "pay", [_token(state)]))._key
            await (await h.send(SendState, "pay", keys=_token(second), ui_review=held)).wait_all()
            refused = _told(h)
            await (await h.send(SendState, "pay", keys=_token(state), ui_review=held)).wait_all()
            return refused

        refused = _session(state, steps)
        self.assertIn(STALE, refused)
        self.assertEqual(SENT, [], "refused, and the refusal ended the review: the first table's start runs nothing")

    def test_13_1394_a_group_that_is_forged_or_has_vanished_is_refused(self):
        """
        Scenario 1.1394: a group's value is checked against the groups the table holds
        Given: the table with folders x (Ada, Grace) and y (Alan)
        When: the review of pay_group opens for the folder "nope"; then for "x", the rows of x leave, Confirm pressed
        Then: the first opens no review and tells the person; the second runs nothing and ends its review
        """
        _, state = _built()

        async def steps(h):
            forged = await _open(h, "pay_group", [_token(state, "|nope")])
            asking = forged.asking
            told = list(_told(h))
            view = await _open(h, "pay_group", [_token(state, "|x")])
            held = view._key
            HIDDEN.update({1, 2})
            rows_table._KEPT.clear()
            await _confirm(h, ticks=0)
            return asking, told, held in review._KEYS

        asking, told, alive = _session(state, steps)
        self.assertEqual(asking, "", "no review opened for a group the table does not hold")
        self.assertTrue(told, "the person was told")
        self.assertEqual(SENT, [])
        self.assertFalse(alive, "the refused start ended the review")

    def test_14_1395_a_start_without_a_key_or_from_no_table_runs_nothing(self):
        """
        Scenario 1.1395: the job's event sent straight
        Given: Ada ticked
        When: pay is sent with the table's token and no key; with a token naming no table and a made-up key
        Then: neither runs; each is refused
        """
        _, state = _built()

        async def steps(h):
            await _tick(h, state, "1")
            await (await h.send(SendState, "pay", keys=_token(state))).wait_all()
            await (await h.send(SendState, "pay", keys=table_actions.TOKEN + "no.such.table",
                                ui_review="made-up")).wait_all()
            return _told(h)

        told = _session(state, steps)
        self.assertEqual(SENT, [])
        self.assertTrue(len(told) >= 2, told)

    def test_15_1396_needs_one_with_two_ticked_is_refused_and_no_review_opens(self):
        """
        Scenario 1.1396: needs="one" takes one row
        Given: Ada and Grace ticked
        When: the review of pay_one opens
        Then: no review opens and "Choose one row." is told; the summary never ran
        """
        _, state = _built()

        async def steps(h):
            await _tick(h, state, "1", "2")
            view = await _open(h, "pay_one", [_token(state)])
            return view.asking, _told(h)

        asking, told = _session(state, steps)
        self.assertEqual(asking, "")
        self.assertIn("Choose one row.", told)
        self.assertEqual(SEEN, [])

    def test_16_1397_a_spent_key_started_again_runs_nothing(self):
        """
        Scenario 1.1397: a confirmed review runs once
        Given: Ada ticked, the review of pay confirmed, the job run
        When: the job's event is sent again with the same key
        Then: it runs nothing more
        """
        _, state = _built()

        async def steps(h):
            await _tick(h, state, "1")
            held = (await _open(h, "pay", [_token(state)]))._key
            await _confirm(h)
            await (await h.send(SendState, "pay", keys=_token(state), ui_review=held)).wait_all()

        _session(state, steps)
        self.assertEqual(SENT, [("pay", ["1"])])

    def test_17_1398_a_summary_may_not_write_lex_uis_own_fields(self):
        """
        Scenario 1.1398: summary_writes=True merges the project's fields only
        Given: a state declaring a ui_ prefixed field and a summary that sets it
        When: the review opens
        Then: it fails as a toast, the review stays closed and the field is not written
        """
        class Own(ui.State):
            ui_mine: str = ""

            def _own_summary(self, ident: str):
                self.ui_mine = "taken"
                return [ui.fact("Plan", ident)]

            @ui.job(confirm=ui.review("Send own", summary="_own_summary", summary_writes=True))
            def send_own(self, ident: str):
                SENT.append(("own", ident))

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                await _open_job(h, f"{__name__}.Own.send_own", ["A"])
                shown = await h._state(jobparts.ReviewView)
                return shown.asking, (await h._state(Own)).ui_mine, _told(h)

        asking, written, told = asyncio.run(scenario())
        self.assertEqual(asking, "")
        self.assertEqual(written, "")
        self.assertTrue(told)

    def test_18_1399_a_button_inside_a_help_each_is_refused_at_build(self):
        """
        Scenario 1.1399: ui.help checks the parts a ui.each makes
        When: ui.help(ui.each(...)) whose function returns a ui.text, then a ui.button, is built
        Then: the text builds; the button stops the page naming a help
        """
        class Lines(ui.State):
            hints: list[str] = ["One."]

        build = lambda part: part.build(Build(page="h", route="/h"))  # noqa: E731
        build(ui.help(ui.each(Lines.hints, lambda line: ui.text(line))))
        with self.assertRaises(Exception) as caught:
            build(ui.help(ui.each(Lines.hints, lambda line: ui.button("Go", SendState.pay_one, "1"))))
        self.assertIn("inside a `ui.help`", str(caught.exception))
