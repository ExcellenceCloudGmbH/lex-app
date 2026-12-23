"""How a calculation on a Celery worker leaves its record, and the process that waited for it.

Intent
------
Where a calculation runs is no matter for its record: after a run that failed or was cancelled the record holds the state,
the reason and what the calculation had set until then, with Celery as without it. The process that started the run waits
for it with a copy of the record from before. It must not store that copy: the worker has stored the end already, and where
it has not (it died, or was never reached) the state and the reason are all that is missing. A run that is over does not keep
the record from being calculated again.

A worker is another process. Here a task gets copies of its arguments, as through the broker, and a list of running
calculations of its own; Celery runs it at once.

Cluster 8o -- scenarios 8.186-8.203. Type: I.
Covers: lex/core/models/CalculationModel.py (calculate_hook, _end_run_on_worker),
        lex/core/calculation_start.py (run_goes, mark_calculation_started), lex/api/views/model_entries/One.py (update),
        lex/core/signals/ActiveCalculationStateStore.py (forget), lex/lex_app/celery_recovery/supervisor.py,
        lex/lex_app/celery_tasks.py (CallbackTask).
Run: python -m lex pytest lex/test_project/tests/celery_async/test_8o_end_of_a_run_on_a_worker.py -v
"""

from __future__ import annotations

import os
import pickle
from unittest import mock

import pytest
from celery.app.task import Task
from celery.backends.base import DisabledBackend
from celery.exceptions import TaskRevokedError, TimeLimitExceeded

from lex.audit_logging.models.AuditLogStatus import AuditLogStatus
from lex.audit_logging.utils.ModelContext import ModelContext
from lex.core.calculation_start import calculation_record_id
from lex.core.models.CalculationModel import CalculationCancelled, CalculationModel
from lex.core.signals.ActiveCalculationStateStore import ActiveCalculationStateStore
from lex.lex_app.celery import app as celery_app
from lex.lex_app.celery_recovery import supervisor
from lex.lex_app.celery_tasks import FireAndForget, calc_and_save, register_task_with_context
from lex.test_project.tests._e2e_test_case import E2ETestCase

from .models import ALL_MODELS, AuditCeleryChild, AuditDecoratedFailingCalc, AuditReferringCalc, AuditUndecoratedCalc

pytestmark = pytest.mark.celery_async

RUNNING, ERROR, CANCELLED = CalculationModel.IN_PROGRESS, CalculationModel.ERROR, CalculationModel.CANCELLED


def _on_a_worker(task, args=None, kwargs=None, **options):
    """``Task.apply_async`` with a worker that is done at once."""
    args, kwargs = pickle.loads(pickle.dumps((args or (), kwargs or {})))
    with mock.patch.object(ActiveCalculationStateStore, "_state_map", {}), \
            mock.patch.object(type(task), "backend", DisabledBackend(app=celery_app)):
        return task.apply(args, kwargs, throw=False)


class TestCluster08o_EndOfARunOnAWorker(E2ETestCase):
    """8.186-8.192: the record after a run that did not succeed."""

    e2e_models = [*ALL_MODELS, AuditUndecoratedCalc, AuditDecoratedFailingCalc, AuditCeleryChild, AuditReferringCalc]

    def _run(self, calculate, *, celery=True, send=_on_a_worker) -> AuditUndecoratedCalc:
        """The record as it is stored after its calculation ``calculate(record)`` has raised."""
        row = AuditUndecoratedCalc.objects.create(name="Run")
        with mock.patch.object(AuditUndecoratedCalc, "calculate", calculate), mock.patch.object(Task, "apply_async", send), \
                mock.patch.dict(os.environ, {"CELERY_ACTIVE": str(celery).lower()}):
            row.is_calculated = RUNNING
            with self.assertRaises(Exception):
                row.save()
        return AuditUndecoratedCalc.objects.get(pk=row.pk)

    # -- 8.186 ------------------------------------------------------------------------------
    def test_8_186_a_failed_run_leaves_the_same_with_celery_and_without(self) -> None:
        """
        Scenario 8.186: a calculation sets a field of its record, saves it or not, and then fails or is cancelled.
        Given: the same record and calculation, with Celery and without.
        When:  it is calculated.
        Then:  each time the record holds the state, the reason and the field, and its history ends with just that.
        """
        for error, state in ((ValueError("the reason"), ERROR), (CalculationCancelled("the reason"), CANCELLED)):
            for saved in (True, False):
                def calculate(record):
                    record.result = 7
                    if saved:
                        record.save()
                    raise error

                for celery in (False, True):
                    with self.subTest(state=state, saved=saved, celery=celery):
                        row = self._run(calculate, celery=celery)
                        self.assertEqual((row.is_calculated, row.result), (state, 7))
                        self.assertIn("the reason", row.calculation_error_message)
                        ends = [past for past in row.history.all() if past.is_calculated == state]
                        self.assertEqual([(past.result, "the reason" in past.calculation_error_message) for past in ends], [(7, True)])

    # -- 8.187 ------------------------------------------------------------------------------
    def test_8_187_a_task_of_its_own_keeps_what_it_stored(self) -> None:
        """
        Scenario 8.187: the same for a ``calculate`` with ``@lex_shared_task``, which is a task of its own.
        Given: a calculation that saves a result and fails.
        When:  it runs on a worker.
        Then:  the record holds the result, ERROR and the reason.
        """
        row = AuditDecoratedFailingCalc.objects.create(name="Run")
        with mock.patch.object(Task, "apply_async", _on_a_worker), mock.patch.dict(os.environ, {"CELERY_ACTIVE": "true"}):
            row.is_calculated = RUNNING
            with self.assertRaises(Exception):
                row.save()
        row = AuditDecoratedFailingCalc.objects.get(pk=row.pk)
        self.assertEqual((row.is_calculated, row.result), (ERROR, 1))
        self.assertIn("failing on purpose", row.calculation_error_message)

    # -- 8.188 ------------------------------------------------------------------------------
    def test_8_188_somebody_elses_change_during_the_run_stays(self) -> None:
        """
        Scenario 8.188: somebody renames the record while it is calculated on a worker, and the run does not succeed.
        Given: a calculation during which the name is changed; it sets the result and fails, is cancelled, or is lost with
               its worker (Celery then runs no callback).
        When:  it is over.
        Then:  the record has the new name, the state and a reason.
        """
        def during(error):
            def calculate(record):
                AuditUndecoratedCalc.objects.filter(pk=record.pk).update(name="Theirs")
                record.result = 7
                raise error
            return calculate

        for error, state in ((ValueError("the reason"), ERROR), (CalculationCancelled("the reason"), CANCELLED)):
            with self.subTest(state):
                row = self._run(during(error))
                self.assertEqual((row.name, row.result, row.is_calculated), ("Theirs", 7, state))

        def lost(task, *args, **options):
            AuditUndecoratedCalc.objects.update(name="Theirs")
            raise ConnectionError("no broker")

        with self.subTest("the worker stored nothing"):
            row = self._run(during(None), send=lost)
            self.assertEqual((row.name, row.is_calculated), ("Theirs", ERROR))
            self.assertIn("no broker", row.calculation_error_message)

    # -- 8.189 ------------------------------------------------------------------------------
    def test_8_189_a_stopped_run_keeps_what_stop_wrote(self) -> None:
        """
        Scenario 8.189: Stop is pressed while the calculation runs on a worker, which has stored a result by then.
        Given: Stop has written CANCELLED and its reason; Celery tells the waiting process that the task was revoked.
        When:  that process ends the run.
        Then:  the record keeps the result, CANCELLED and the reason of Stop, and its history has no further entry.
        """
        def stopped(task, *args, **options):
            row = AuditUndecoratedCalc.objects.get()
            row.result, row.is_calculated, row.calculation_error_message = 7, CANCELLED, "stopped by Ada"
            row.save(skip_hooks=True)
            result = mock.Mock(id="task")
            result.get.side_effect = TaskRevokedError("revoked")
            return result

        row = self._run(lambda record: None, send=stopped)
        self.assertEqual((row.result, row.is_calculated, row.calculation_error_message), (7, CANCELLED, "stopped by Ada"))
        self.assertEqual([past.is_calculated for past in row.history.all()].count(CANCELLED), 1)

    # -- 8.190 ------------------------------------------------------------------------------
    def test_8_190_a_value_the_database_refuses_does_not_hide_the_end(self) -> None:
        """
        Scenario 8.190: a calculation sets a value its field cannot hold, and nobody waits for the run.
        Given: a name that is too long, or a word where a number belongs.
        When:  the run fails on the worker for that reason; it was started within ``FireAndForget``.
        Then:  the record is in ERROR with a reason, and keeps the value it had.
        """
        for field, value in (("name", "n" * 300), ("result", "not a number")):
            def calculate(record):
                setattr(record, field, value)

            with self.subTest(field):
                row = AuditUndecoratedCalc.objects.create(name="Run")
                with mock.patch.object(AuditUndecoratedCalc, "calculate", calculate), mock.patch.object(
                        Task, "apply_async", _on_a_worker), mock.patch.dict(os.environ, {"CELERY_ACTIVE": "true"}), FireAndForget():
                    row.is_calculated = RUNNING
                    row.save()
                row = AuditUndecoratedCalc.objects.get(pk=row.pk)
                self.assertEqual((row.is_calculated, row.name, row.result), (ERROR, "Run", 0))
                self.assertTrue(row.calculation_error_message)

    # -- 8.191 ------------------------------------------------------------------------------
    def test_8_191_whatever_cannot_be_stored_the_end_is(self) -> None:
        """
        Scenario 8.191: something fails while the end of a failed run is written.
        Given: a calculation that refers its record to a new one and is taken back with it, so the reference leads nowhere;
               or pages that cannot be told of the end.
        When:  the run fails on the worker; nobody waits for it, or somebody does.
        Then:  the record is in ERROR with the reason, and refers to nothing.
        """
        for case in ("a reference taken back", "nobody can be told"):
            for waited in (False, True):
                with self.subTest(case, waited=waited):
                    model = AuditReferringCalc if case == "a reference taken back" else AuditDecoratedFailingCalc
                    row = model.objects.create(name="Run")
                    with mock.patch.object(Task, "apply_async", _on_a_worker), mock.patch.dict(os.environ, {"CELERY_ACTIVE": "true"}), \
                            mock.patch("lex.lex_app.celery_tasks.update_calculation_status",
                                       side_effect=ConnectionError if case == "nobody can be told" else None):
                        row.is_calculated = RUNNING
                        if waited:
                            with self.assertRaises(Exception):
                                row.save()
                        else:
                            with FireAndForget():
                                row.save()
                    row = model.objects.get(pk=row.pk)
                    self.assertEqual((row.is_calculated, getattr(row, "child_id", None)), (ERROR, None))
                    self.assertIn("the reason" if model is AuditReferringCalc else "failing on purpose", row.calculation_error_message)

    # -- 8.192 ------------------------------------------------------------------------------
    def test_8_192_an_end_that_is_stored_stays(self) -> None:
        """
        Scenario 8.192: the process that waits loses its connection to the results.
        Given: by then the worker has stored SUCCESS with the result, or Stop has stored CANCELLED.
        When:  that process ends the run.
        Then:  the record keeps the state and the result, and gets no reason of a failure.
        """
        for state in (CalculationModel.SUCCESS, CANCELLED):
            def lost(task, *args, **options):
                AuditUndecoratedCalc.objects.filter(is_calculated=RUNNING).update(is_calculated=state, result=7)
                result = mock.Mock(id="task")
                result.get.side_effect = ConnectionError("no results")
                return result

            with self.subTest(state):
                row = self._run(lambda record: None, send=lost)
                self.assertEqual((row.is_calculated, row.result, row.calculation_error_message), (state, 7, ""))



class TestCluster08o_CalculatedAgain(E2ETestCase):
    """8.193-8.203: the next run of the same record, asked for over the API."""

    e2e_models = [*ALL_MODELS, AuditUndecoratedCalc]
    e2e_unpatch = {"mark_in_progress", "ensure_terminal_calculation_audit"}

    def setUp(self) -> None:
        super().setUp()
        ActiveCalculationStateStore.clear_all()
        self.addCleanup(ActiveCalculationStateStore.clear_all)
        self.row = AuditUndecoratedCalc.objects.create(name="Again")
        self.key = calculation_record_id(self.row)

    def _accepted(self, run) -> bool:
        """Whether Calculate starts ``run``; it goes elsewhere, and this process hears nothing of its end."""
        with mock.patch("lex.api.views.model_entries.One._calculation_executor") as executor:
            answer = self.client.patch(self.url_detail("auditundecoratedcalc", self.row.pk, calc_id=run), {"calculate": "true"}, format="json")
        self.assertEqual((answer.status_code, executor.submit.call_count), (202, 1) if answer.status_code == 202 else (200, 0))
        if executor.submit.call_count:
            ActiveCalculationStateStore.set_task_id(self.key, f"task of {run}")
        return answer.status_code == 202

    def _ends(self, run, state, audit) -> None:
        AuditUndecoratedCalc.objects.filter(pk=self.row.pk).update(is_calculated=state)
        AuditLogStatus.objects.filter(audit_log__calculation_id=run).update(status=audit)

    def _known(self):
        return ActiveCalculationStateStore.get_calculation_id(self.key), ActiveCalculationStateStore.get_task_id(self.key)

    # -- 8.193 ------------------------------------------------------------------------------
    def test_8_193_a_record_is_calculated_again_when_its_run_is_over(self) -> None:
        """
        Scenario 8.193: a client without WebSockets calculates a record again and again.
        Given: a calculation that counts its runs, on a Celery worker; nobody has a page open.
        When:  ``PATCH`` with ``calculate=true`` is sent three times, each after the run before has succeeded, and once more
               while a run goes.
        Then:  each of the three starts a run (202); the one during a run starts none (200).
        """
        row = AuditUndecoratedCalc.objects.create(name="Run")

        def ask():
            return self.client.patch(self.url_detail("auditundecoratedcalc", row.pk, calc_id="run"), {"calculate": "true"}, format="json")

        def at_once(work):
            work()
            return mock.Mock()

        during = []

        def asked_during_the_run(task, *args, **options):
            during.append(ask().status_code)
            return _on_a_worker(task, *args, **options)

        with mock.patch("lex.api.views.model_entries.One._calculation_executor") as executor, \
                mock.patch.object(Task, "apply_async", _on_a_worker), mock.patch.dict(os.environ, {"CELERY_ACTIVE": "true"}):
            executor.submit.side_effect = at_once
            for turn in (1, 2, 3):
                with self.subTest(turn=turn):
                    self.assertEqual(ask().status_code, 202)
                    row.refresh_from_db()
                    self.assertEqual((row.is_calculated, row.result), (CalculationModel.SUCCESS, turn))
            with mock.patch.object(Task, "apply_async", asked_during_the_run):
                self.assertEqual(ask().status_code, 202)
        row.refresh_from_db()
        self.assertEqual((during, row.result), ([200], 4))

    # -- 8.194 ------------------------------------------------------------------------------
    def test_8_194_a_run_that_ended_unheard_does_not_block_the_next(self) -> None:
        """
        Scenario 8.194: a run ends elsewhere, and nobody in this process waited for it.
        Given: a run this process remembers. It succeeded; or failed; or the record is CANCELLED or ABORTED, while the
               run's audit entry is still open.
        When:  Calculate is pressed.
        Then:  the next run starts, and the process remembers that one, without the old one's task.
        """
        for number, (state, audit) in enumerate((("SUCCESS", "success"), (ERROR, "failure"), (CANCELLED, "pending"), ("ABORTED", "pending"))):
            with self.subTest(state):
                self.assertTrue(self._accepted(f"old{number}"))
                self._ends(f"old{number}", state, audit)
                with mock.patch.object(ActiveCalculationStateStore, "set_task_id"):
                    self.assertTrue(self._accepted(f"new{number}"))
                self.assertEqual(self._known(), (f"new{number}", None))
                self._ends(f"new{number}", "SUCCESS", "success")

    # -- 8.195 ------------------------------------------------------------------------------
    def test_8_195_a_run_the_record_does_not_show_yet_is_not_doubled(self) -> None:
        """
        Scenario 8.195: a run goes inside a transaction, so its record still says what it said before.
        Given: this process remembers the run. Its audit entry is open, or there is none to be seen yet.
        When:  Calculate is pressed.
        Then:  no second run starts, and the first stays known, with its task.
        """
        self.assertTrue(self._accepted("first"))
        AuditUndecoratedCalc.objects.filter(pk=self.row.pk).update(is_calculated=CalculationModel.SUCCESS)
        for entry in ("open", "none"):
            with self.subTest(entry):
                if entry == "none":
                    AuditLogStatus.objects.all().delete()
                self.assertFalse(self._accepted("second"))
                self.assertEqual(self._known(), ("first", "task of first"))

    # -- 8.196 ------------------------------------------------------------------------------
    def test_8_196_a_late_end_leaves_the_next_run_known(self) -> None:
        """
        Scenario 8.196: whoever waited for a run hears of its end after the next one has started.
        Given: the second run of a record goes.
        When:  the first run is forgotten, then one without an id, then the second.
        Then:  the second stays known, with its task, until it is forgotten itself.
        """
        self.assertTrue(self._accepted("second"))
        for run in ("first", "", None):
            ActiveCalculationStateStore.forget(self.key, run)
            self.assertEqual(self._known(), ("second", "task of second"))
        ActiveCalculationStateStore.forget(self.key, "second")
        self.assertEqual(self._known(), (None, None))

    # -- 8.197 ------------------------------------------------------------------------------
    def test_8_197_a_run_given_up_by_the_recovery_ends_its_audit_entry(self) -> None:
        """
        Scenario 8.197: a worker is gone, and the recovery gives its run up. The record is edited, which resets it.
        Given: a run started on this record; one that was stopped, whose worker could not say so any more; both also with the
               edit before the recovery; one that had ended before the edit; and one started on another record, of which
               this one is a part.
        When:  the recovery gives each up.
        Then:  the audit entry says "aborted", for a stopped run "cancelled", and Calculate works after the edit. The entry of
               the run that had ended keeps its end, the one of the other record stays open.
        """
        top = AuditUndecoratedCalc.objects.create(name="Top")
        reset = CalculationModel.NOT_CALCULATED
        # the record and the entry when the recovery comes by, what it writes, the record and the entry after it
        for run, above, before, ends, after in (
                ("own", [], (RUNNING, "pending"), "ABORTED", ("ABORTED", "aborted")),
                ("own, edited", [], (reset, "pending"), "ABORTED", (reset, "aborted")),
                ("stopped", [], (CANCELLED, "pending"), CANCELLED, (CANCELLED, "cancelled")),
                ("stopped, edited", [], (reset, "pending"), CANCELLED, (reset, "cancelled")),
                ("ended, edited", [], (reset, "success"), CANCELLED, (reset, "success")),
                ("part", [top], (RUNNING, "pending"), "ABORTED", ("ABORTED", "pending"))):
            with self.subTest(run):
                self.assertTrue(self._accepted(run))
                self._ends(run, *before)
                supervisor._finalize_calculation_rows({"args": ([self.row],), "kwargs": {
                    "context": {"calculation_id": run}, "model_context": ModelContext([*above, self.row])}}, ends, "gone")
                self.row.refresh_from_db()
                self.assertEqual((self.row.is_calculated, AuditLogStatus.objects.get(audit_log__calculation_id=run).status), after)
                if not above:
                    AuditUndecoratedCalc.objects.filter(pk=self.row.pk).update(is_calculated=reset)
                    self.assertTrue(self._accepted(f"after {run}"))
                    self._ends(f"after {run}", "SUCCESS", "success")

    # -- 8.198 ------------------------------------------------------------------------------
    def test_8_198_the_end_of_an_earlier_run_does_not_end_the_next(self) -> None:
        """
        Scenario 8.198: a run was stopped, and its worker, or the process that waited for it, comes to its end late.
        Given: the record has been started again since.
        When:  the first run fails, succeeds or is given up by the recovery; then the second fails.
        Then:  the record stays in progress for the second run, with the values it had, and that is the run this process
               knows, with its task. The second one's end is stored. So is the end of a third run which a client starts
               under the id of the first, though the audit entry of the second was left open by a lost worker.
        """
        self.assertTrue(self._accepted("first"))
        self._ends("first", CANCELLED, "cancelled")
        self.assertTrue(self._accepted("second"))
        old = AuditUndecoratedCalc.objects.get(pk=self.row.pk)

        def of(run):
            return {"context": {"calculation_id": run}, "model_context": ModelContext([old])}

        for how in ("fails", "succeeds", "is waited for", "is given up"):
            with self.subTest(how):
                calc_and_save.before_start("t", ([old],), of("first"))
                old.result = 7
                if how == "fails":
                    calc_and_save.on_failure(ValueError("late"), "t", ([old],), of("first"), None)
                elif how == "succeeds":
                    calc_and_save.on_success(None, "t", ([old],), of("first"))
                elif how == "is waited for":
                    old._end_run_on_worker(ERROR, "late", "first")
                else:
                    supervisor._finalize_calculation_rows({"args": ([old],), "kwargs": of("first")}, "ABORTED", "late")
                self.row.refresh_from_db()
                self.assertEqual((self.row.is_calculated, self.row.result, self.row.calculation_error_message), (RUNNING, 0, ""))
                old.result = 0
        calc_and_save.on_failure(ValueError("its own"), "t", ([old],), of("second"), None)
        self.row.refresh_from_db()
        self.assertEqual((self.row.is_calculated, self.row.calculation_error_message), (ERROR, "its own"))
        AuditLogStatus.objects.filter(audit_log__calculation_id="second").update(status="pending")
        self.assertTrue(self._accepted("first"))
        calc_and_save.on_success(None, "t", ([old],), of("first"))
        self.row.refresh_from_db()
        self.assertEqual(self.row.is_calculated, CalculationModel.SUCCESS)

    # -- 8.199 ------------------------------------------------------------------------------
    def test_8_199_who_waited_for_a_stopped_run_does_not_speak_for_the_next(self) -> None:
        """
        Scenario 8.199: a run is stopped and the record started again, before the process that waited hears of the first end.
        Given: this process waits for "first"; while it does, the run is stopped and "second" is started.
        When:  Celery says that the first task was revoked.
        Then:  the process knows "second" with its task, and the record stays in progress for it.
        """
        def stopped_while_waiting(**options):
            self._ends("first", CANCELLED, "cancelled")
            ActiveCalculationStateStore.clear(self.key)
            self.assertTrue(self._accepted("second"))
            raise TaskRevokedError("revoked")

        def sent(task, *args, **options):
            result = mock.Mock(id="task of first")
            result.get.side_effect = stopped_while_waiting
            return result

        def at_once(work):
            executor.submit.side_effect = None
            with self.assertRaises(Exception):
                work()
            return mock.Mock()

        with mock.patch("lex.api.views.model_entries.One._calculation_executor") as executor, \
                mock.patch.object(Task, "apply_async", sent), mock.patch.dict(os.environ, {"CELERY_ACTIVE": "true"}):
            executor.submit.side_effect = at_once
            self.client.patch(self.url_detail("auditundecoratedcalc", self.row.pk, calc_id="first"), {"calculate": "true"}, format="json")
        self.assertIsNone(executor.submit.side_effect, "the first run was sent")
        self.row.refresh_from_db()
        self.assertEqual((self.row.is_calculated, self._known()), (RUNNING, ("second", "task of second")))

    # -- 8.200 ------------------------------------------------------------------------------
    def _calculated_by(self, worker, run) -> None:
        """Calculate is pressed for ``run``, which goes to ``worker(record)`` as to Celery; this process waits for its end."""
        def at_once(work):
            work()
            return mock.Mock()

        with mock.patch("lex.api.views.model_entries.One._calculation_executor") as executor, mock.patch.object(
                AuditUndecoratedCalc, "dispatch_calculation_task", worker), mock.patch.dict(os.environ, {"CELERY_ACTIVE": "true"}):
            executor.submit.side_effect = at_once
            answer = self.client.patch(self.url_detail("auditundecoratedcalc", self.row.pk, calc_id=run), {"calculate": "true"}, format="json")
        self.assertEqual(answer.status_code, 202)

    def _task(self, run, *answers, ended=True):
        """A task that a worker took; whoever waits for it gets ``answers``. ``ended``: whether its result says so."""
        ActiveCalculationStateStore.set_task_id(self.key, f"task of {run}")
        task = mock.Mock(id=f"task of {run}")
        task.get.side_effect = answers
        task.ready.side_effect = [True] if ended else ConnectionError("no results")
        return register_task_with_context(task)

    def _stopped(self, run) -> None:
        with mock.patch.object(CalculationModel, "_revoke_celery_task") as revoke:
            answer = self.client.patch(self.url_detail("auditundecoratedcalc", self.row.pk, calc_id="stop"), {"cancel": "true"}, format="json")
        self.assertEqual((answer.status_code, [call.args[0] for call in revoke.call_args_list]), (202, [f"task of {run}"]))

    def test_8_200_a_run_nobody_could_wait_for_can_be_stopped(self) -> None:
        """
        Scenario 8.200: the wait for a run returns at once, because it was told of no task.
        Given: a run on a worker.
        When:  Stop is pressed.
        Then:  it ends the run's task: the record is in progress, so this process still knows the run.
        """
        def worker(record):
            ActiveCalculationStateStore.set_task_id(self.key, "task of first")
            return mock.Mock(id="task of first")

        self._calculated_by(worker, "first")
        self.assertEqual(self._known(), ("first", "task of first"))
        self._stopped("first")

    # -- 8.201 ------------------------------------------------------------------------------
    def test_8_201_the_result_is_there_before_the_end(self) -> None:
        """
        Scenario 8.201: Celery hands over the result of a task before its worker has stored the end of the run.
        Given: a run whose record is still in progress when the wait for it is over.
        When:  the worker stores the end, and Calculate is pressed again.
        Then:  the next run starts, and is the one that this process knows.
        """
        for run in ("first", "second", "third"):
            self._calculated_by(lambda record: self._task(run, None), run)
            self.assertEqual(self._known(), (run, f"task of {run}"))
            self._ends(run, CalculationModel.SUCCESS, "success")

    # -- 8.202 ------------------------------------------------------------------------------
    def test_8_202_a_run_whose_result_is_out_of_reach_goes_on(self) -> None:
        """
        Scenario 8.202: the connection to the store of the results is lost while the worker calculates.
        Given: a run on a worker, for which this process waits.
        When:  the wait ends with a connection error. Calculate is pressed, then Stop; and once more, but the worker ends the
               run instead.
        Then:  the record stays in progress, without that error as its reason; its audit entry stays open and no second run
               starts. Stop ends the run's task. After the end that the worker stored, the next run starts.
        """
        for run in ("first", "second"):
            with self.subTest(run):
                self._calculated_by(lambda record: self._task(run, ConnectionError("no results"), ended=False), run)
                self.row.refresh_from_db()
                self.assertEqual(self.row.is_calculated, RUNNING)
                self.assertNotIn("no results", self.row.calculation_error_message)
                self.assertEqual(AuditLogStatus.objects.get(audit_log__calculation_id=run).status, "pending")
                self.assertFalse(self._accepted("beside"))
                self.assertEqual(self._known(), (run, f"task of {run}"))
                if run == "first":
                    self._stopped(run)
        self._ends("second", CalculationModel.SUCCESS, "success")
        self.assertTrue(self._accepted("after"))

    # -- 8.203 ------------------------------------------------------------------------------
    def test_8_203_a_task_that_is_over_answers_for_itself(self) -> None:
        """
        Scenario 8.203: the wait ends with an error, and the result can be read by then and says that the task is over.
        Given: a run on a worker, for which this process waits. The task succeeded; hit its time limit; or was revoked.
        When:  the connection is lost for a moment, or the wait ends with the task's own error.
        Then:  the record holds how the task ended, and the next run starts.
        """
        lost = ConnectionError("no results")
        for number, (answers, state) in enumerate((
                ((lost, None), CalculationModel.SUCCESS), ((lost, TimeLimitExceeded(60)), ERROR),
                ((TimeLimitExceeded(60),) * 2, ERROR), ((TaskRevokedError("revoked"),) * 2, CANCELLED))):
            with self.subTest(answers=answers):
                run = f"run{number}"

                def worker(record):
                    if state == CalculationModel.SUCCESS:
                        self._ends(run, state, "success")
                    return self._task(run, *answers)

                self._calculated_by(worker, run)
                self.row.refresh_from_db()
                self.assertEqual(self.row.is_calculated, state)
                self.assertTrue(self._accepted(f"after{number}"))
                self._ends(f"after{number}", CalculationModel.SUCCESS, "success")
