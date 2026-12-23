"""The reason a record shows is its last run's, also when the runs go on a Celery worker.

Intent
------
As in batch 7y: a new run starts without the reason of the run before. A worker gets a copy of the record and stores a
success as the state alone, so the old reason has to be gone before the run is sent off, in the record and in that copy.

Cluster 8p -- scenarios 8.204-8.205. Type: I.
Covers: lex/core/models/CalculationModel.py (clear_last_reason, save), lex/core/calculation_start.py (mark_calculation_started).
Run: python -m lex pytest lex/test_project/tests/celery_async/test_8p_the_last_runs_reason_on_a_worker.py -v
"""

from __future__ import annotations

import os
from unittest import mock

import pytest
from celery.app.task import Task

from lex.core.models.CalculationModel import CalculationCancelled, CalculationModel
from lex.core.signals.ActiveCalculationStateStore import ActiveCalculationStateStore
from lex.lex_app.celery_tasks import WaitForTasks
from lex.test_project.tests._e2e_test_case import E2ETestCase

from .models import ALL_MODELS, AuditUndecoratedCalc
from .test_8o_end_of_a_run_on_a_worker import _on_a_worker

pytestmark = pytest.mark.celery_async

RUNNING, SUCCESS = CalculationModel.IN_PROGRESS, CalculationModel.SUCCESS
ENDS = ((ValueError("the reason"), CalculationModel.ERROR), (CalculationCancelled("the reason"), CalculationModel.CANCELLED))


class TestCluster08p_TheLastRunsReasonOnAWorker(E2ETestCase):
    """8.204-8.205"""

    e2e_models = [*ALL_MODELS, AuditUndecoratedCalc]
    e2e_unpatch = {"mark_in_progress", "ensure_terminal_calculation_audit"}

    def setUp(self) -> None:
        super().setUp()
        ActiveCalculationStateStore.clear_all()
        self.addCleanup(ActiveCalculationStateStore.clear_all)
        for patch in (mock.patch.object(Task, "apply_async", _on_a_worker), mock.patch.dict(os.environ, {"CELERY_ACTIVE": "true"})):
            patch.start()
            self.addCleanup(patch.stop)

    def _start(self, row, by_api, *errors) -> None:
        """Calculate ``row``, over the API or from code; the calculation raises ``errors`` and is over at once."""
        def at_once(work):
            try:
                work()
            except Exception:  # noqa: BLE001 - the record says how the run ended
                pass
            return mock.Mock()

        def calculate(record):
            record.result = (record.result or 0) + 1
            for error in errors:
                raise error

        with mock.patch.object(AuditUndecoratedCalc, "calculate", calculate), \
                mock.patch("lex.api.views.model_entries.One._calculation_executor") as executor:
            executor.submit.side_effect = at_once
            if by_api:
                answer = self.client.patch(
                    self.url_detail("auditundecoratedcalc", row.pk, calc_id=f"run {len(errors)}"), {"calculate": "true"}, format="json")
                self.assertEqual(answer.status_code, 202)
            else:
                again = AuditUndecoratedCalc.objects.get(pk=row.pk)
                again.is_calculated = RUNNING
                at_once(again.save)
        row.refresh_from_db()

    # -- 8.204 ------------------------------------------------------------------------------
    def test_8_204_a_success_on_a_worker_says_nothing_of_the_run_before(self) -> None:
        """
        Scenario 8.204: a record whose run on a worker failed or was stopped is calculated again, and succeeds.
        Given: the record in ERROR or CANCELLED with its reason.
        When:  it is started over the API, or from code.
        Then:  it is SUCCESS without a reason, and the history has the reason at the earlier end only.
        """
        for by_api in (True, False):
            for error, state in ENDS:
                with self.subTest(by_api=by_api, state=state):
                    row = AuditUndecoratedCalc.objects.create(name="Again")
                    self._start(row, by_api, error)
                    self.assertEqual(row.is_calculated, state)
                    self.assertIn("the reason", row.calculation_error_message)
                    self._start(row, by_api)
                    self.assertEqual((row.is_calculated, row.calculation_error_message), (SUCCESS, ""))
                    past = [(p.is_calculated, bool(p.calculation_error_message)) for p in row.history.order_by("history_id")]
                    self.assertEqual({p for p in past if p[1]}, {(state, True)})
                    self.assertEqual(past[-1], (SUCCESS, False))

    # -- 8.205 ------------------------------------------------------------------------------
    def test_8_205_a_nested_run_on_a_worker_too(self) -> None:
        """
        Scenario 8.205: the same for a run that a calculation on a worker starts, on a task of its own.
        Given: a child whose run failed, and with it its parent's.
        When:  the parent is calculated again and the child succeeds.
        Then:  both are SUCCESS without a reason.
        """
        child = AuditUndecoratedCalc.objects.create(name="Child")
        parent = AuditUndecoratedCalc.objects.create(name="Parent")
        for error in (ValueError("the reason"), None):
            def calculate(record):
                if record.pk == parent.pk:
                    nested = AuditUndecoratedCalc.objects.get(pk=child.pk)
                    nested.is_calculated = RUNNING
                    with WaitForTasks():     # a worker's own; here the scope of who waits for the parent is still open
                        nested.save()
                elif error:
                    raise error

            with mock.patch.object(AuditUndecoratedCalc, "calculate", calculate):
                again = AuditUndecoratedCalc.objects.get(pk=parent.pk)
                again.is_calculated = RUNNING
                try:
                    again.save()
                except Exception:  # noqa: BLE001 - the record says how the run ended
                    pass
            for row in (parent, child):
                row.refresh_from_db()
                if error:
                    self.assertEqual(row.is_calculated, CalculationModel.ERROR)
                    self.assertIn("the reason", row.calculation_error_message)
                else:
                    self.assertEqual((row.is_calculated, row.calculation_error_message), (SUCCESS, ""))
