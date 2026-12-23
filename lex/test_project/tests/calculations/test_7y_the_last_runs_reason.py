"""The reason a record shows is its last run's: a new run starts without the one of the run before.

Intent
------
``calculation_error_message`` (or ``error_message``) says why the last run failed or was stopped. A record that is calculated
again says nothing until this run has ended, and nothing after it has succeeded. Else a success still reads "Calculation
cancelled by user". What the earlier run said stays in the record's history.

A run starts in two places: the server marks the record (the Calculate button, a create, a scheduled job), or code saves it
IN_PROGRESS, on its own or inside another calculation. Runs on a Celery worker: batch 8p. A scheduled job: 7.277.

Cluster 7y -- scenarios 7.279-7.283. Type: E.
Covers: lex/core/models/CalculationModel.py (clear_last_reason, save), lex/core/calculation_start.py (mark_calculation_started).
Run: python -m lex pytest lex/test_project/tests/calculations/test_7y_the_last_runs_reason.py -v
"""

from __future__ import annotations

from unittest import mock

import pytest

from lex.core.models.CalculationModel import CalculationModel
from lex.core.signals.ActiveCalculationStateStore import ActiveCalculationStateStore
from lex.test_project.tests._e2e_test_case import E2ETestCase

from .models import AtomicCalc, ClosableCalc, ClosingParentCalc, NonAtomicCalc, NullReasonCalc

pytestmark = pytest.mark.calculations

RUNNING, SUCCESS, ERROR, CANCELLED = (
    CalculationModel.IN_PROGRESS, CalculationModel.SUCCESS, CalculationModel.ERROR, CalculationModel.CANCELLED)
STOPPED = "Calculation cancelled by user"


class TestCluster07y_TheLastRunsReason(E2ETestCase):
    """7.279-7.283"""

    e2e_models = [AtomicCalc, NonAtomicCalc, ClosableCalc, ClosingParentCalc, NullReasonCalc]
    e2e_unpatch = {"mark_in_progress"}

    def setUp(self) -> None:
        super().setUp()
        ActiveCalculationStateStore.clear_all()
        self.addCleanup(ActiveCalculationStateStore.clear_all)

    def _calculate(self, row, **save):
        """Start ``row`` from code; the row as it is stored after the run."""
        row = type(row).objects.get(pk=row.pk)
        row.is_calculated = RUNNING
        try:
            row.save(**save)
        except Exception:  # noqa: BLE001 - the stored state says how the run ended
            pass
        return type(row).objects.get(pk=row.pk)

    def _past(self, row, name="calculation_error_message"):
        """The states in the history of ``row`` since it was created, each with whether it has a reason."""
        return [(past.is_calculated, bool(getattr(past, name))) for past in row.history.order_by("history_id")][1:]

    # -- 7.279 ------------------------------------------------------------------------------
    def test_7_279_a_success_says_nothing_of_the_failure_before(self) -> None:
        """
        Scenario 7.279: a failed record is calculated again from code, and succeeds.
        Given: a record in ERROR with its reason, atomic or not.
        When:  it is saved IN_PROGRESS again.
        Then:  the reason is gone while the run goes and after it; the history still has it at the failed run.
        """
        for model in (AtomicCalc, NonAtomicCalc):
            with self.subTest(model=model.__name__):
                row = self._calculate(model.objects.create(name="Again", should_fail=True))
                self.assertEqual(row.is_calculated, ERROR)
                self.assertIn("failing on purpose", row.calculation_error_message)
                during = []

                def calculate(record):
                    during.append((record.calculation_error_message, model.objects.get(pk=record.pk).calculation_error_message))

                with mock.patch.object(model, "calculate", calculate):
                    row = self._calculate(row)
                self.assertEqual((during, row.is_calculated, row.calculation_error_message), ([("", "")], SUCCESS, ""))
                self.assertEqual(self._past(row), [(RUNNING, False), (ERROR, True), (RUNNING, False), (SUCCESS, False)])

    # -- 7.280 ------------------------------------------------------------------------------
    def test_7_280_a_nested_run_too(self) -> None:
        """
        Scenario 7.280: the same for a calculation inside another one.
        Given: a parent and its child, both in ERROR because the child failed; atomic or not.
        When:  the parent is calculated again and the child succeeds.
        Then:  both are SUCCESS without a reason.
        """
        for atomic in (True, False):
            with self.subTest(atomic=atomic), mock.patch.object(ClosableCalc, "is_atomic", atomic, create=True), \
                    mock.patch.object(ClosingParentCalc, "is_atomic", atomic, create=True):
                child = ClosableCalc.objects.create(name="Child")
                parent = ClosingParentCalc.objects.create(name="Parent", child_pk=child.pk)
                with mock.patch.object(ClosableCalc, "calculate", side_effect=ValueError("the child's reason")):
                    parent = self._calculate(parent)
                child.refresh_from_db()
                for row in (parent, child):
                    self.assertEqual(row.is_calculated, ERROR)
                    self.assertIn("the child's reason", row.calculation_error_message)
                parent = self._calculate(parent)
                child.refresh_from_db()
                for row in (parent, child):
                    self.assertEqual((row.is_calculated, row.calculation_error_message), (SUCCESS, ""))

    # -- 7.281 ------------------------------------------------------------------------------
    def test_7_281_the_calculate_button(self) -> None:
        """
        Scenario 7.281: a stopped record is calculated again over the API.
        Given: a record in CANCELLED with the reason of Stop.
        When:  ``PATCH`` with ``calculate=true`` is sent, and the run succeeds.
        Then:  the answer, the record during the run and the record after it have no reason.
        """
        row = AtomicCalc.objects.create(name="Stopped")
        AtomicCalc.objects.filter(pk=row.pk).update(is_calculated=CANCELLED, calculation_error_message=STOPPED)
        with mock.patch("lex.api.views.model_entries.One._calculation_executor") as executor:
            answer = self.client.patch(self.url_detail("atomiccalc", row.pk, calc_id="run"), {"calculate": "true"}, format="json")
        self.assertEqual((answer.status_code, answer.json()["is_calculated"], answer.json()["calculation_error_message"]), (202, RUNNING, ""))
        row.refresh_from_db()
        self.assertEqual((row.is_calculated, row.calculation_error_message), (RUNNING, ""))
        executor.submit.call_args.args[0]()
        row.refresh_from_db()
        self.assertEqual((row.is_calculated, row.calculation_error_message), (SUCCESS, ""))

    # -- 7.282 ------------------------------------------------------------------------------
    def test_7_282_whatever_the_field_and_the_save_look_like(self) -> None:
        """
        Scenario 7.282: the other name of the field, empty as NULL; and a save that names its fields.
        Given: a failed record.
        When:  it is started with ``save()`` or with ``save(update_fields=["is_calculated"])``.
        Then:  each time its reason is what a new record has. A second failure leaves the second reason alone.
        """
        for model, name, empty in ((NullReasonCalc, "error_message", None), (AtomicCalc, "calculation_error_message", "")):
            for save in ({}, {"update_fields": ["is_calculated"]}):
                with self.subTest(model=model.__name__, save=save):
                    row = model.objects.create(name="Again")
                    for reason in ("the first", "the second"):
                        with mock.patch.object(model, "calculate", side_effect=ValueError(reason)):
                            row = self._calculate(row, **save)
                        self.assertIn(reason, getattr(row, name))
                    self.assertNotIn("the first", getattr(row, name))
                    row = self._calculate(row, **save)
                    self.assertEqual((row.is_calculated, getattr(row, name)), (SUCCESS, empty))
                    self.assertEqual(self._past(row, name)[-2:], [(RUNNING, False), (SUCCESS, False)])

    # -- 7.283 ------------------------------------------------------------------------------
    def test_7_283_without_a_run_the_reason_stays(self) -> None:
        """
        Scenario 7.283: nothing starts, so nothing is cleared.
        Given: a failed record.
        When:  code changes another field of it; or it is closed and somebody tries to calculate it, in code or over the API.
        Then:  it keeps its state and its reason.
        """
        for closed in (False, True):
            row = ClosableCalc.objects.create(name="Failed", closed=closed)
            ClosableCalc.objects.filter(pk=row.pk).update(is_calculated=ERROR, calculation_error_message="the reason")
            with self.subTest(closed=closed):
                if closed:
                    self._calculate(row)
                    answer = self.client.patch(self.url_detail("closablecalc", row.pk, calc_id="run"), {"calculate": "true"}, format="json")
                    self.assertEqual(answer.status_code, 409)
                else:
                    row.refresh_from_db()
                    row.note = "looked at"
                    row.save()
                row.refresh_from_db()
                self.assertEqual((row.is_calculated, row.calculation_error_message), (ERROR, "the reason"))
