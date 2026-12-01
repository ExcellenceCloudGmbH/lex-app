"""lex.ui final review, fix batch B13, fix round 1: Stop only for a job whose own run can be stopped (B13 review m-1).

Intent: Stop is offered for a job exactly when pressing it can end the run: the job yields, calls `self.progress`
(itself or in a method of its state it calls), or returns a generator method's run, which the runner goes through.
A job that only loops over a generator method of its state (`for chunk in self._chunks(): ...`, `",".join(...)`)
runs it as ordinary Python: no yield ever reaches the runner, so a Stop there would do nothing until the end and is
not drawn. A regression offers a Stop that does nothing, or hides one a job would obey.
Cluster 1ij -- scenario 1.1827. Type: U (runs.can_stop; a form's job progress built).
Covers: lex/lex_app/reflex/ui/runs.py (can_stop), lex/lex_app/reflex/ui/pages/forms.py (job_progress).
Run: python -m lex pytest lex/test_project/tests/init/test_1ij_ui_b13_review_round_1.py -v
"""

from __future__ import annotations

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import runs

pytestmark = pytest.mark.init


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


class B13rJobs(ui.State):
    """Jobs that use a generator method of their state in different ways."""

    note: str = ""

    def _chunks(self):
        yield "a"
        yield "b"

    def _names(self):
        yield "x"

    def _ticking(self):
        for one in ("a", "b"):
            self.progress(0.5, one)
            yield one

    def _delegate(self):
        return self._chunks()

    @ui.job
    def looped(self):
        for chunk in self._chunks():
            self.note = chunk

    @ui.job
    def joined(self):
        self.note = ",".join(self._names())

    @ui.job
    def listed(self):
        self.note = str(list(self._chunks()))

    @ui.job
    def returned(self):
        return self._chunks()

    @ui.job
    def returned_through(self):
        return self._delegate()

    @ui.job
    def looped_reporting(self):
        for chunk in self._ticking():
            self.note = chunk

    @ui.job
    def yielding(self):
        for chunk in self._chunks():
            yield ui.progress(0.5, chunk)


class TestCluster01ij_B13ReviewRound1(SimpleTestCase):
    """B13 review m-1: Stop only for a job whose run can be stopped."""

    # -- 1.1827 --------------------------------------------------------------------------------------------------------
    def test_01_1827_stop_only_for_a_job_whose_own_run_can_stop(self):
        """
        Scenario 1.1827: a job that loops over a generator method gets no Stop (B13 review, m-1)
        Given: jobs that loop over, join or list a generator method of their state without yielding or reporting
               progress; and jobs that return a generator method's run (directly, or through a method returning it),
               loop over a generator method that calls self.progress, or yield themselves
        When: whether each can stop is asked, and its progress is drawn (a form's submit)
        Then: the first three cannot stop and draw no Stop; the others can, and draw Stop
        """
        from lex.lex_app.reflex.ui.pages import forms

        cases = ((B13rJobs.looped, False), (B13rJobs.joined, False), (B13rJobs.listed, False),
                 (B13rJobs.returned, True), (B13rJobs.returned_through, True), (B13rJobs.looped_reporting, True),
                 (B13rJobs.yielding, True))
        for job, stops in cases:
            with self.subTest(job=job.fn.__name__):
                self.assertIs(runs.can_stop(job), stops)
                drawn = _text(forms.job_progress(job))
                self.assertEqual("ui_cancel" in drawn, stops, "Stop is drawn exactly when the job can stop")
