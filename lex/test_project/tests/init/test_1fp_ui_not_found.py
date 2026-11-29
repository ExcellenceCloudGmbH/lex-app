"""A lex.ui load can say "not found": lex-app's not-found page for that address.

Intent: a page about a record that is not there must show the not-found page, as an address that does not exist
does, not "This page could not be opened" with an error -- and no project should send the browser to /404 by hand.
ui.Refuse keeps meaning "refused, in these words". A regression shows the not-found case as an error with an
incident reference, loses the load's own sentence, or sends a section's not-found to another page.
Cluster 1fp -- scenarios 1.1205-1.1207. Type: U.
Covers: lex/lex_app/reflex/ui/results.py (NotFound), lex/lex_app/reflex/ui/handlers.py (_classify, load wind-up,
_toast), lex/lex_app/reflex/ui/state.py (error_page), lex/lex_app/reflex/shell.py (not_found_notice).
Run: python -m lex pytest lex/test_project/tests/init/test_1fp_ui_not_found.py -v
"""

from __future__ import annotations

import asyncio

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import handlers, results, testing
from lex.lex_app.reflex.ui import state as ui_state

pytestmark = pytest.mark.init


class Report(ui.State):
    """A page's load that finds nothing, in its own words or in lex-app's."""

    title: str = ""

    @ui.load
    def open(self):
        raise ui.NotFound("This report no longer exists.")

    @ui.load
    def open_plainly(self):
        raise ui.NotFound()

    @ui.load(optional=True)
    def open_notes(self):
        raise ui.NotFound("These notes were deleted.")

    @ui.action
    def archive(self):
        raise ui.NotFound("This report was already archived.")


async def _open(h, url, route):
    data = {**testing._router_data(url), "sid": "s1"}
    await h.open_tab(url)
    await (await h.send(ui.State, "ui_open", _router_data=data, page=route)).wait_all()
    return await h.fields(ui.State)


class TestCluster01fp_NotFound(SimpleTestCase):
    """Cluster 1fp: ui.NotFound."""

    def test_01_1205_a_page_load_that_finds_nothing_shows_the_not_found_page(self):
        """
        Scenario 1.1205: raise ui.NotFound("...") in a page's load: the not-found page, with the sentence
        Given: a page /t1fp/reports/[key] whose load raises ui.NotFound("This report no longer exists.")
        When: the browser opens /t1fp/reports/7
        Then: the browser goes to the error page, which is told kind "missing", the sentence, and the address the
              page was opened at; nothing is logged as an error and no incident reference is made
        """
        handlers.register_page("/t1fp/reports/[key]", [Report.open], [], "")

        async def scenario():
            async with testing.Harness(user="anna") as h:
                fields = await _open(h, "/t1fp/reports/7", "/t1fp/reports/[key]")
                return (fields["ui_error"], [r for r in h.results if isinstance(r, results.Goto)], list(h.outcomes),
                        h.not_found)

        error, gone, outcomes, not_found = asyncio.run(scenario())
        self.assertEqual(error, {"kind": "missing", "title": "", "message": "This report no longer exists.",
                                 "path": "/t1fp/reports/7"})
        self.assertEqual([one.path for one in gone], [ui_state.ERROR_ROUTE])
        self.assertEqual(not_found, "This report no longer exists.", "the harness sees it as not_found")
        self.assertEqual([(one.kind, one.reference) for one in outcomes], [("missing", "")], "no incident")

    def test_02_1206_elsewhere_it_is_said_in_place_or_as_a_toast(self):
        """
        Scenario 1.1206: without a sentence, lex-app's; in a section's load, in place; in an action, a toast
        Given: a page load raising ui.NotFound(); a page whose optional load raises ui.NotFound("These notes were
               deleted."); an action raising ui.NotFound("This report was already archived.")
        When: each runs
        Then: the plain one says "This does not exist, or no longer does."; the optional load's sentence is its
              failure in place and the browser stays; the action's is a warning toast; ui.NotFound is a ui.Refuse
        """
        handlers.register_page("/t1fp/plain", [Report.open_plainly], [], "")
        handlers.register_page("/t1fp/notes", [], [Report.open_notes], "")

        async def scenario():
            async with testing.Harness(user="anna") as h:
                plain = (await _open(h, "/t1fp/plain", "/t1fp/plain"))["ui_error"]
            async with testing.Harness(user="anna") as h:
                notes = await _open(h, "/t1fp/notes", "/t1fp/notes")
                stayed = not [r for r in h.results if isinstance(r, results.Goto)]
            return plain, notes["ui_failed"].get("Report.open_notes"), notes["ui_error"], stayed

        plain, failed, error, stayed = asyncio.run(scenario())
        self.assertEqual((plain["kind"], plain["message"]), ("missing", "This does not exist, or no longer does."))
        self.assertEqual(failed, "These notes were deleted.")
        self.assertEqual(error, {}, "a section's not-found stays in its place")
        self.assertTrue(stayed)
        action = testing.run(Report, "archive", user="anna")
        self.assertEqual([(t.message, t.tone) for t in action.toasts], [("This report was already archived.", "warning")])
        self.assertEqual(action.not_found, "This report was already archived.", "a test sees it as not_found")
        self.assertEqual(action.refused, "", "not as a refusal")
        self.assertIsInstance(ui.NotFound(), ui.Refuse)

    def test_03_1207_the_error_page_draws_lex_apps_not_found_page(self):
        """
        Scenario 1.1207: the error page shows the not-found page for kind "missing"
        Given: the error page as built
        When: it is rendered
        Then: for kind "missing" its header says "Page not found" and its body is lex-app's not-found notice ("This
              page does not exist", the way to the overview) with the load's sentence; the other kinds keep their
              own content ("Try again" for an error)
        """
        page = str(ui_state.error_page())
        for needle in ('rfdsI18n.t("Page not found", "Page not found"', '"missing"',
                       'rfdsI18n.t("This page could not be opened", "This page could not be opened"',
                       'rfdsI18n.t("This page does not exist", "This page does not exist"',
                       'rfdsI18n.t("Overview", "Overview"', 'ui_error_rx_state_?.["message"]', "Try again"):
            with self.subTest(needle=needle):
                self.assertTrue(needle in page, f"the error page has {needle}")
