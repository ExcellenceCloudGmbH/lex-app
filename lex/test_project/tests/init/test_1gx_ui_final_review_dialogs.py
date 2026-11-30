"""The final review of lex.ui, dialogs and reviews: a reviewed job only where its review opens, dialog ids the same in
every process, a dialog sent twice runs once, a new visit closes an open review.

Intent: a reviewed job (``@ui.job(confirm=ui.review(...))``) must never run without its review -- a dialog's or a
form's submit, a toast's button, a card's switch, a table's group action or ticked-rows action would run it straight,
so each is refused where it is written. The browser names a dialog by its id, and a production server has several
processes that build pages in different orders (a dashboard or an embed only when first shown): the id must be the
same in every one of them, or the server finds another dialog, or none. A dialog sent twice before its handler
started must run the handler once. A review left open belongs to the visit that opened it. A regression runs a
reviewed write unreviewed, opens the wrong dialog in another process, runs a guarded write twice, or keeps a
review's key alive after the person left.
Cluster 1gx -- scenarios 1.1347-1.1350. Type: U.
Covers: lex/lex_app/reflex/ui/review.py (is_reviewed, no_review_here, refuse_unreviewed, arm_for, spend_bound),
lex/lex_app/reflex/ui/pages/parts.py (digest, dialog_id), lex/lex_app/reflex/ui/pages/dialogs.py (dialog, opened),
lex/lex_app/reflex/ui/pages/forms.py (form, dialog), lex/lex_app/reflex/ui/pages/jobparts.py (review_dialog),
lex/lex_app/reflex/ui/pages/table_parts.py (toggle, checked, rows_options), lex/lex_app/reflex/ui/results.py (toast),
lex/lex_app/reflex/ui/pages/rows_table.py (state_for: class names), lex/lex_app/reflex/ui/state.py (ui_open),
lex/lex_app/reflex/data.py (stable: code constants, sets, bound methods, no address).
Run: python -m lex pytest lex/test_project/tests/init/test_1gx_ui_final_review_dialogs.py -v
"""

from __future__ import annotations

import asyncio
import os
import re
import subprocess
import sys

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, review, testing, workspace
from lex.lex_app.reflex.ui.pages import dialogs, rows_table
from lex.lex_app.reflex.ui.pages import forms as page_forms
from lex.lex_app.reflex.ui.pages.jobparts import ReviewView
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

PURGED: list = []
SENT: list = []
REFUSED = "runs a reviewed job (`@ui.job(confirm=ui.review(...))`), and its review cannot open there."


class Plans(ui.State):
    """Reviewed jobs, each written where its review cannot open, and rows for a table."""

    def _summary(self, *args):
        return [ui.fact("Plan", "P-1")]

    @ui.job(confirm=ui.review("Send the plan", summary="_summary"))
    def send(self, values):
        SENT.append(values)

    @ui.job(confirm=ui.review("Undo the change", summary="_summary"))
    def undo(self):
        SENT.append("undo")

    @ui.job(confirm=ui.review("Turn it", summary="_summary"))
    def turn(self, key, on):
        SENT.append((key, on))

    @ui.job(confirm=ui.review("Approve the group", summary="_summary"))
    def approve(self, group):
        SENT.append(group)

    @ui.job(confirm=ui.review("Send the rows", summary="_summary"))
    def send_rows(self, keys):
        SENT.append(keys)

    @ui.job(confirm=ui.review("Send one plan", summary="_summary"))
    def send_plan(self, plan_id: str):
        SENT.append(plan_id)

    @ui.rows
    def rows(self):
        return [{"id": 1, "name": "One", "kind": "a"}]


class Entries(ui.State):
    """A guarded dialog, a confirmation behind a tick and a plain question."""

    saved: list = []

    @ui.action
    def may_edit(self, key: int):
        return None

    @ui.action
    def set_amount(self, key: int, values):
        self.saved = [*self.saved, [key, values["amount"]]]

    @ui.action
    def purge(self, key: int):
        PURGED.append(key)

    @ui.action
    def close(self, key: int):
        return None


AMOUNT = ui.dialog("Change the amount", fields=[ui.field("amount", kind="number", required=True)],
                   submit=Entries.set_amount, check=Entries.may_edit)


def part_one():
    return ui.section("One", ui.button("Change", 1, opens=AMOUNT),
                      ui.button("Purge", Entries.purge, 3, confirm=ui.confirm("Purge this entry?",
                                                                              acknowledge=["I exported it"])),
                      ui.button("Send", Plans.send_plan, "P-1"),
                      # A question whose body holds a set: its members' order follows PYTHONHASHSEED.
                      ui.button("Close", Entries.close, 4, confirm=ui.confirm("Close this entry?", body=[
                          ui.fact("Kinds", {"alpha", "beta", "gamma", "delta", "epsilon"}, kind="choices")])))


def part_two():
    return ui.section("Two", ui.button("Close", Entries.close, 2, confirm="Close this entry?"),
                      ui.button("Change", 2, opens=AMOUNT))


def table_one():
    return ui.table(Plans.rows, columns=["name"], select="many")


def table_two():
    # A show= function whose code holds a set literal (a frozenset constant, ordered by PYTHONHASHSEED).
    return ui.table(Plans.rows, columns=["name", ui.column("kind", show=lambda row: ui.text(
        "{kind}", kind=row["kind"]) if "beta" in {"alpha", "beta", "gamma", "delta", "epsilon"} else ui.text("-"))])


def ids(order: str) -> list:
    """The dialogs' ids and the tables' state names as the parts build them, in ``order`` ("12" or "21")."""
    made = {"1": lambda: str(ui.embed(part_one(), name="one")), "2": lambda: str(ui.embed(part_two(), name="two"))}
    text = {one: made[one]() for one in order}
    found = []
    for one in "12":
        found += re.findall(r'\["dialog"\] : "([^"]+)"', text[one])
    tables = {"1": table_one, "2": table_two}
    names = {}
    for one in order:
        table = tables[one]()
        table.build(Build(page=f"t{one}", route=f"/t1gx/t{one}"))
        names[one] = rows_table._CACHE_BY_TABLE[table].__name__
    return found + [names["1"], names["2"]]


def _toasts(h) -> list:
    return [one.message for one in h.results if hasattr(one, "tone")]


class TestCluster01gx_FinalReviewDialogs(SimpleTestCase):
    """Cluster 1gx: the final review, dialogs and reviews."""

    def setUp(self):
        review.clear()
        workspace.clear()
        private.clear()
        PURGED.clear()
        SENT.clear()

    def test_01_1347_a_reviewed_job_is_refused_where_its_review_cannot_open(self):
        """
        Scenario 1.1347 (I-1): one refusal, written where the job is placed, at every place that runs it straight
        Given: reviewed jobs taking what each place gives
        When: one is a ui.dialog's submit, a ui.form's submit, a ui.toast's button, a ui.toggle's handler, a
              ui.table's group action; a table built with a ticked-rows action (needs=) running one
        Then: each is refused, naming the place and saying its review cannot open there, with what to write instead;
              the group action never reaches a build where it would open a review with the table's token; a plain
              ui.button running the same job builds its review dialog
        """
        places = {
            "ui.dialog('Send', submit=)": lambda: ui.dialog("Send", fields=[ui.field("note")], submit=Plans.send),
            "ui.form(submit=)": lambda: ui.form(title="Send", fields=[ui.field("note")], submit=Plans.send),
            "ui.toast(action=ui.button('Undo', ...))": lambda: ui.toast("Changed.",
                                                                       action=ui.button("Undo", Plans.undo)),
            "ui.toggle('on', ...)": lambda: ui.toggle("on", Plans.turn),
            "ui.table(group_actions=[ui.button('Approve all', ...)])": lambda: ui.table(
                Plans.rows, columns=["name"], group_by="kind",
                group_actions=[ui.button("Approve all", Plans.approve)]),
        }
        for where, make in places.items():
            with self.subTest(where=where), self.assertRaises(TypeError) as caught:
                make()
            self.assertIn(f"{where} {REFUSED}", str(caught.exception))
            self.assertIn("ui.button", str(caught.exception), "what to write instead")
        table = ui.table(Plans.rows, columns=["name"], select="many",
                         actions=[ui.button("Send", Plans.send_rows, needs="many")])
        with self.assertRaises(PageError) as caught:
            table.build(Build(page="needs", route="/t1gx/needs"))
        self.assertIn(f"the button `Send` with `needs=` {REFUSED}", str(caught.exception))
        self.assertIn("the button's `confirm=`", str(caught.exception))
        page = str(ui.embed(ui.section("Plan", ui.button("Send", Plans.send_plan, "P-1")), name="plan"))
        self.assertIn("-review-", page, "a page's button opens the review")

    def test_02_1348_dialog_ids_are_the_same_in_every_process(self):
        """
        Scenario 1.1348 (I-3): a dialog's id, and a table state's name, come from where and what it is
        Given: two parts, each with dialogs (a guarded ui.dialog, a ui.confirm with a tick, a reviewed job, a plain
               question), and two tables over one rows handler
        When: they are built in one order, again in the other order, and in a second Python process; then a tab
              opens the guarded dialog and confirms the tick by the ids of the first build
        Then: every build gives the same ids and names (the page's or part's name first, no counter) -- also with a
              confirmation whose body holds a set and a table column whose show= code holds a set literal, in two
              processes with other string hashing (C-1); the dialog opens and the confirmation runs its handler: the
              server finds them by those ids; two different ui.dialogs behind the same words on one part get two ids,
              each finding its own dialog (M-1)
        """
        first = ids("12")
        again = ids("21")
        self.assertEqual(first, again)
        self.assertEqual(len(set(first)), len(first), first)
        self.assertTrue(all(re.fullmatch(r"(one|two)-(dialog|ask|review)-[0-9a-f]{10}", one) for one in first[:-2]),
                        first)
        script = ("import django; django.setup()\n"
                  f"m = __import__({__name__!r}, fromlist=['ids'])\n"
                  "print('|'.join(m.ids('21')))\n")
        for seed in ("7", "123"):           # string hashing differs: a set's order differs, the ids may not
            env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p), "PYTHONHASHSEED": seed}
            there = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, env=env,
                                   cwd=os.getcwd(), timeout=300)
            self.assertEqual(there.returncode, 0, there.stderr[-2000:])
            self.assertEqual(there.stdout.strip().splitlines()[-1].split("|"), first, f"PYTHONHASHSEED={seed}")
        guarded = next(one for one in first if one.startswith("one-dialog-"))
        confirm = next(one for one in first if one.startswith("one-ask-"))
        dialogs._OPENED.clear()                 # a fresh process: nothing registered until a part is built
        page_forms._ACKNOWLEDGED.clear()
        ids("21")

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab()
                await (await h.send(State, "ui_dialog", dialog=guarded, args=[1]))
                opened = (await h._state(State)).ui_asking
                await (await h.send(State, "ui_ask_close", open=False))
                await (await h.send(State, "ui_ask", dialog=confirm, args=[3]))
                await (await h.send(State, "ui_confirm", dialog=confirm, values={"ack_0": "on"})).wait_all()
                await asyncio.sleep(0.05)
                return opened, list(PURGED)

        self.assertEqual(asyncio.run(scenario()), (guarded, [3]))
        about_a = ui.dialog("About", ui.text("Plans are sent at night."))
        about_b = ui.dialog("About", ui.text("Entries are kept a year."))
        text = str(ui.embed(ui.section("About", ui.button("About", opens=about_a), ui.button("About", opens=about_b)),
                            name="about"))
        both = re.findall(r'\["dialog"\] : "([^"]+)"', text)
        self.assertEqual(len(set(both)), 2, both)
        self.assertEqual(both[1], both[0] + "-2", "the second, in build order, gets -2")
        self.assertIs(dialogs.registered(both[0]), about_a)
        self.assertIs(dialogs.registered(both[1]), about_b)

    def test_03_1349_a_dialog_sent_twice_runs_once(self):
        """
        Scenario 1.1349 (M1): an armed key for the same call replaces the one not yet spent
        Given: the guarded dialog open for entry 1
        When: it is sent twice before its handler has run; and, on the server, two keys are armed for one call
        Then: the amount is saved once; of the two keys only one can be spent, the second spend is "spent"
        """
        guarded = ids("12")[0]

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab()
                await (await h.send(State, "ui_dialog", dialog=guarded, args=[1]))
                first = await h.send(State, "ui_dialog_submit", dialog=guarded, values={"amount": "5"})
                second = await h.send(State, "ui_dialog_submit", dialog=guarded, values={"amount": "5"})
                await first.wait_all()
                await second.wait_all()
                await asyncio.sleep(0.05)
                return list((await h.fields(Entries))["saved"])

        self.assertEqual(asyncio.run(scenario()), [[1, 5]])
        bound = dict(tab="t", owner="anna", job="m.S.h", call="c")
        review.arm_for(**bound)
        review.arm_for(**bound)
        self.assertEqual([review.spend_bound(**bound), review.spend_bound(**bound)], ["ok", "spent"])

    def test_04_1350_a_new_visit_closes_an_open_review(self):
        """
        Scenario 1.1350 (M2): a review open on the last visit ends with it
        Given: anna opened the review of Send one plan (its facts shown, its key issued)
        When: the page is opened anew (a real visit)
        Then: the review is closed (nothing asked, no facts) and its key is no longer live
        """
        job = f"{__name__}.Plans.send_plan"

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/t1gx/review")
                await (await h.send(ReviewView, "open", dialog="plan-review", job=job, args=["P-1"])).wait_all()
                view = await h._state(ReviewView)
                before = (view.asking, list(view.facts), view._key)
                data = {**testing._router_data("/t1gx/other"), "sid": "s1"}
                await (await h.send(State, "ui_open", _router_data=data, page="/t1gx/other")).wait_all()
                view = await h._state(ReviewView)
                return before, (view.asking, list(view.facts), view._key), review.live(before[2], tab=h.token,
                                                                                       owner="anna")

        before, after, live = asyncio.run(scenario())
        self.assertEqual(before[:2], ("plan-review", [{"label": "Plan", "value": "P-1"}]))
        self.assertTrue(before[2])
        self.assertEqual((after, live), (("", [], ""), False))
