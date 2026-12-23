import logging
import os
import traceback
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager, nullcontext
from contextvars import ContextVar
from copy import deepcopy
from typing import Optional

from django.db import models
from django.db import transaction
from django.utils import timezone
from django_lifecycle import (
    hook,
    AFTER_UPDATE,
    AFTER_CREATE,
    BEFORE_SAVE,
)
from django_lifecycle.conditions import WhenFieldValueIs
from lex.api.utils import operation_context, OperationContext
from lex.audit_logging.utils.CacheManager import CacheManager
from lex.audit_logging.utils.ContextResolver import ContextResolver
from lex.core.calculation_closing import calculation_closed_reason, report_skipped
from lex.core.exceptions import (
    ensure_list,
    find_exception_artifacts,
    resolve_exception_detail,
    resolve_exception_traceback,
    select_preferred_exception_detail,
    select_preferred_stack_trace,
)
from lex.core.models.LexModel import LexModel
from rest_framework.exceptions import APIException

logger = logging.getLogger(__name__)

# ContextVar that is True while user code (calculate/update) is executing
# inside a calculation cycle.  Child record saves that happen during this
# window should NOT update edited_by / edited_at because the change is
# system-triggered, not a direct user edit.
_in_calculation_execution: ContextVar[bool] = ContextVar(
    '_in_calculation_execution', default=False,
)

# Dedicated thread pool for calculations.  This keeps long-running
# calculations OFF the ASGI single_thread_executor so they don't starve
# other sync operations (API views, WS auth, DB queries).
# Unbounded (default) so concurrent calculations on different records
# never block each other — the GIL serializes CPU work regardless.
_calculation_executor = ThreadPoolExecutor(
    max_workers=int(os.environ.get("LEX_CALCULATION_THREADS", "10")),
    thread_name_prefix="lex-calc",
)


@contextmanager
def calculation_execution_context():
    """Mark the current thread as inside a calculation's user-code execution."""
    token = _in_calculation_execution.set(True)
    try:
        yield
    finally:
        _in_calculation_execution.reset(token)


@contextmanager
def child_calculation_context(instance):
    """The context a model is calculated in, beneath the calculation that started it.

    Every consumer that runs a ``create()`` batch — the streaming and
    materialising sync paths and the Celery ``calc_and_save`` task — uses
    this for each generated row, and ``calculate_hook`` uses it for a
    ``CalculationModel`` it runs or dispatches to Celery, so that they cannot
    drift apart again. It sets two independent things:

    - ``calculation_execution_context()``: writes made while the model is
      calculated belong to the calculation, so they leave ``edited_by`` and
      ``edited_at`` alone.
    - ``model_logging_context(instance)``: the model goes on top of the model
      context stack, so what its ``calculate()`` logs is filed under the model
      itself, with the calculation that started it as its parent.

    Pass the instance that is saved. For a combination that already exists,
    ``delete_models_with_same_defining_fields()`` returns the stored row, not
    the generated copy, and the log has to be keyed by the stored row's pk. A
    new row is calculated before it has a pk; its log is linked to it once it
    is saved, which is why the save happens inside this block.

    An instance that already is the top frame is not pushed again. The API
    pushes the record a Calculate click runs, a caller may wrap a save in
    ``model_logging_context`` as the docs show, and a calculation that
    ``calculate_hook`` dispatched to the generic Celery ``calc_and_save``
    task arrives with its own frame on top of the stack it was shipped with.
    A ``@lex_shared_task`` ``calculate()`` is not run through this helper on
    the worker: the stack it is shipped with already has the model on top.
    """
    from lex.audit_logging.utils.ModelContext import _model_context, model_logging_context

    stack = _model_context.get()['model_context']
    frame = nullcontext() if stack.has_on_top(instance) else model_logging_context(instance)
    with calculation_execution_context(), frame:
        yield


class CalculationModelException(APIException):
    @staticmethod
    def _ensure_list(value):
        return ensure_list(value)

    def __init__(self, *args, **kwargs):
        self.calc_obj = self._ensure_list(kwargs.get("calc_obj", None))
        self.exception_details = self._ensure_list(
            kwargs.get("exception_details", None)
        )
        self.stack_trace = self._ensure_list(kwargs.get("stack_trace", None))

        preferred_detail = select_preferred_exception_detail(self.exception_details)
        api_args = args
        if not api_args and preferred_detail:
            api_args = (preferred_detail,)

        super().__init__(*api_args)


class CalculationCancelled(Exception):
    """Raised inside a worker when the caller revoked the calculation.

    A small marker exception so :class:`CallbackTask.on_failure` (and any
    in-process error handlers) can distinguish a user-initiated cancel
    from an unrelated runtime ``Exception`` and persist ``CANCELLED``
    instead of ``ERROR``. Carries an optional ``reason`` for the audit
    trail.
    """

    def __init__(self, reason: str = "Calculation cancelled by user"):
        super().__init__(reason)
        self.reason = reason


class CalculationModel(LexModel):

    _TERMINAL_STATE_PERSISTENCE_ATTR = "_persisted_terminal_calculation_state"
    _IN_PROGRESS_STATE_PERSISTENCE_ATTR = "_persisted_in_progress_calculation_state"
    _PENDING_IN_PROGRESS_HISTORY_ATTR = "_pending_in_progress_history_snapshot"

    IN_PROGRESS = "IN_PROGRESS"
    ERROR = "ERROR"
    SUCCESS = "SUCCESS"
    NOT_CALCULATED = "NOT_CALCULATED"
    # Two distinct "non-success" terminal states:
    #   ABORTED   — server-side recovery: a row was found stuck in IN_PROGRESS
    #               at startup (worker crashed / process killed mid-run) and is
    #               flipped here by ``process_admin.utils.model_registration``.
    #               No human cancelled it; the framework gave up on its behalf.
    #   CANCELLED — explicit user-initiated cancel via ``CalculationModel.cancel()``
    #               (or the cooperative ``CalculationCancelled`` exception raised
    #               from inside ``calculate()``). A person/operator deliberately
    #               stopped a running calculation.
    # Both are non-success and both audit as ``failure``, but they answer
    # different "what happened?" questions in the compliance trail, so the
    # state machine keeps them separate.
    ABORTED = "ABORTED"
    CANCELLED = "CANCELLED"
    STATUSES = [
        (IN_PROGRESS, "IN_PROGRESS"),
        (ERROR, "ERROR"),
        (SUCCESS, "SUCCESS"),
        (NOT_CALCULATED, "NOT_CALCULATED"),
        (ABORTED, "ABORTED"),
        (CANCELLED, "CANCELLED"),
    ]

    is_calculated = models.CharField(
        max_length=50, choices=STATUSES, default=NOT_CALCULATED, editable=False
    )

    #: Opt-in. When true, a record created through the app (the create form,
    #: the REST API, an embedded form) starts its calculation as soon as it
    #: exists, in the background, exactly as if Calculate had been clicked:
    #: the create answers straight away and the run reports over the usual
    #: status channel. Records created in code (scripts, initial data,
    #: uploads, other calculations) are left alone. Read from the instance,
    #: so a subclass can make it a property and decide per record.
    calculate_on_create = False

    #: An edit through the app normally resets the status to NOT_CALCULATED: the
    #: stored result no longer matches the edited inputs. A model whose status is
    #: not a result of its fields — a scheduled job, whose status is its last
    #: run's outcome — sets this to ``False`` and keeps its status through edits.
    #: A run in progress then also stays visibly in progress while it is edited.
    reset_calculation_on_edit = True

    class Meta:
        abstract = True

    def calculation_closed_reason(self):
        """Why this record must not be calculated again, or ``None`` while it may be.

        Override it to close a record, for instance once its result has been
        posted elsewhere::

            def calculation_closed_reason(self):
                if self.sap_posted:
                    return "Already posted to SAP, so it can't be calculated again."

        A closed record is never calculated, and its status never changes:
        its Calculate button is greyed and shows this message (the record's
        rows carry it as ``lex_reserved_calculation_closed_reason``), and a
        click that slips through is refused with it; a save that sets it
        IN_PROGRESS keeps its previous status; a calculation that would start
        it skips it and says so in its own log. Closing stops only the
        calculation: the record's other fields stay editable, and an edit
        through the app keeps its status, where an open record's edit resets
        it to NOT_CALCULATED. Answer ``True`` to close it with a default
        message. Keep it cheap: the grid asks it for every row it shows.

        It always sees the record as it was before the run was asked for, so
        a record that may only ever calculate once can close itself on its
        own status::

            def calculation_closed_reason(self):
                if self.is_calculated == self.SUCCESS:
                    return "Already calculated."
        """
        return None

    def _status_before_trigger(self):
        """The status this record had before something set it IN_PROGRESS."""
        if self._state.adding:
            return self.NOT_CALCULATED
        return self.initial_value("is_calculated")

    def clear_last_reason(self) -> list:
        """Take off why the run before failed or was stopped, as a new run starts; the record's history keeps it.

        Only on this copy: the save that stores IN_PROGRESS stores it. Returns the names of the fields.
        """
        fields = [f for f in self._meta.concrete_fields if f.name in ("error_message", "calculation_error_message")]
        for field in fields:
            setattr(self, field.name, field.get_default())
        return [field.name for field in fields]

    def save(self, *args, **kwargs):
        skip_hooks = kwargs.get("skip_hooks", False)
        # Detect when this save is the trigger for a new calculation cycle.
        # We split it into two phases:
        #   Phase 1: persist IN_PROGRESS (inside LexModel.save's atomic)
        #   Phase 2: run calculate_hook (outside the atomic, so the
        #            IN_PROGRESS history survives even if the calculation fails)
        is_calculation_trigger = (
            not skip_hooks
            and getattr(self, "is_calculated", None) == self.IN_PROGRESS
            and not getattr(self, "_calculation_hook_in_progress", False)
            and not getattr(self, "_defer_calculate_hook", False)
        )

        if is_calculation_trigger:
            # Ask with the status the record had before this save, as the
            # Calculate button does: "closed once calculated" holds here too.
            requested_status = self.is_calculated
            self.is_calculated = self._status_before_trigger()
            closed_reason = calculation_closed_reason(self)
            if closed_reason:
                # A closed record keeps its status; the rest of the save goes ahead.
                report_skipped(self, closed_reason)
                is_calculation_trigger = False
            else:
                self.is_calculated = requested_status

        if is_calculation_trigger:
            if not self._state.adding:     # a new record has no earlier run
                cleared = self.clear_last_reason()
                if kwargs.get("update_fields"):
                    kwargs["update_fields"] = {*kwargs["update_fields"], *cleared}

            # Phase 1: Save IN_PROGRESS with calculate_hook deferred.
            # LexModel.save wraps base_save + hooks in transaction.atomic().
            # By deferring calculate_hook, the atomic commits IN_PROGRESS
            # to the DB (or to the enclosing savepoint) *before* the
            # calculation runs.
            self._defer_calculate_hook = True
            self._is_calculation_triggered_save = True
            try:
                result = super().save(*args, **kwargs)
            finally:
                self._defer_calculate_hook = False
                self._is_calculation_triggered_save = False

            # Register that IN_PROGRESS has been written (on_commit for
            # nested atomics, or immediately for autocommit).
            self._register_in_progress_state_persistence(self)

            # Phase 2: Run the actual calculation outside LexModel.save's
            # atomic block.  SUCCESS / ERROR will be persisted by
            # execute_calculation_sync in their own transactions/savepoints.
            try:
                self.calculate_hook()
            except Exception:
                # calculate_hook sets _pending_terminal_audit on failure.
                # In the original (non-deferred) flow, LexModel.save's except
                # block calls _finalize_pending_terminal_audit.  Since Phase 2
                # runs outside LexModel.save, we must finalize here.
                self._finalize_pending_terminal_audit()
                raise
            return result
        else:
            result = super().save(*args, **kwargs)
            self._register_in_progress_state_persistence(self)
            return result

    @classmethod
    def _terminal_state_identity(cls, obj):
        pk = getattr(obj, "pk", None)
        if pk is not None:
            return obj.__class__, pk
        return id(obj)

    @classmethod
    def _mark_terminal_state_persisted(cls, obj):
        if obj is None:
            return

        setattr(
            obj,
            cls._TERMINAL_STATE_PERSISTENCE_ATTR,
            getattr(obj, "is_calculated", None),
        )

    @classmethod
    def _apply_in_progress_state_persistence(cls, obj, state):
        if obj is None:
            return

        if state == cls.IN_PROGRESS:
            setattr(obj, cls._IN_PROGRESS_STATE_PERSISTENCE_ATTR, True)
            if hasattr(obj, cls._PENDING_IN_PROGRESS_HISTORY_ATTR):
                delattr(obj, cls._PENDING_IN_PROGRESS_HISTORY_ATTR)
            return

        if hasattr(obj, cls._IN_PROGRESS_STATE_PERSISTENCE_ATTR):
            delattr(obj, cls._IN_PROGRESS_STATE_PERSISTENCE_ATTR)

    @classmethod
    def _register_in_progress_state_persistence(cls, obj):
        if obj is None:
            return

        state = getattr(obj, "is_calculated", None)
        if transaction.get_connection().in_atomic_block:
            transaction.on_commit(
                lambda: cls._apply_in_progress_state_persistence(obj, state)
            )
            return

        cls._apply_in_progress_state_persistence(obj, state)

    @classmethod
    def _has_persisted_in_progress_state(cls, obj):
        return bool(getattr(obj, cls._IN_PROGRESS_STATE_PERSISTENCE_ATTR, False))

    @classmethod
    def _queue_missing_in_progress_history(cls, obj):
        if obj is None or cls._has_persisted_in_progress_state(obj):
            if obj is not None and hasattr(obj, cls._PENDING_IN_PROGRESS_HISTORY_ATTR):
                delattr(obj, cls._PENDING_IN_PROGRESS_HISTORY_ATTR)
            return

        setattr(
            obj,
            cls._PENDING_IN_PROGRESS_HISTORY_ATTR,
            {
                "snapshot": obj._capture_snapshot(),
                "history_date": getattr(obj, "_history_date", timezone.now()),
                "history_user": getattr(obj, "_history_user", None),
                "history_change_reason": getattr(obj, "_history_change_reason", ""),
            },
        )

    @classmethod
    def _restore_missing_in_progress_history(cls, obj):
        pending_history = getattr(obj, cls._PENDING_IN_PROGRESS_HISTORY_ATTR, None)
        if (
            obj is None
            or not isinstance(pending_history, dict)
            or cls._has_persisted_in_progress_state(obj)
        ):
            return False

        current_snapshot = obj._capture_snapshot()
        had_history_date = hasattr(obj, "_history_date")
        previous_history_date = getattr(obj, "_history_date", None)
        had_history_user = hasattr(obj, "_history_user")
        previous_history_user = getattr(obj, "_history_user", None)
        had_history_change_reason = hasattr(obj, "_history_change_reason")
        previous_history_change_reason = getattr(obj, "_history_change_reason", None)

        try:
            obj._restore_from_snapshot(pending_history.get("snapshot", {}))
            obj.is_calculated = cls.IN_PROGRESS
            obj._history_date = pending_history.get("history_date", timezone.now())
            obj._history_user = pending_history.get("history_user")
            obj._history_change_reason = pending_history.get("history_change_reason", "")
            obj.save(skip_hooks=True)
            return True
        finally:
            # Clean up the pending attr so it cannot be applied a second time
            # (e.g. if persist_error_state is called twice for the same obj).
            if hasattr(obj, cls._PENDING_IN_PROGRESS_HISTORY_ATTR):
                delattr(obj, cls._PENDING_IN_PROGRESS_HISTORY_ATTR)

            obj._restore_from_snapshot(current_snapshot)

            if had_history_date:
                obj._history_date = previous_history_date
            elif hasattr(obj, "_history_date"):
                delattr(obj, "_history_date")

            if had_history_user:
                obj._history_user = previous_history_user
            elif hasattr(obj, "_history_user"):
                delattr(obj, "_history_user")

            if had_history_change_reason:
                obj._history_change_reason = previous_history_change_reason
            elif hasattr(obj, "_history_change_reason"):
                delattr(obj, "_history_change_reason")

    @classmethod
    def _register_terminal_state_persistence(cls, obj):
        if obj is None:
            return

        if transaction.get_connection().in_atomic_block:
            transaction.on_commit(lambda: cls._mark_terminal_state_persisted(obj))
            return

        cls._mark_terminal_state_persisted(obj)

    @classmethod
    def _clear_terminal_state_persistence(cls, obj):
        if obj is not None and hasattr(obj, cls._TERMINAL_STATE_PERSISTENCE_ATTR):
            delattr(obj, cls._TERMINAL_STATE_PERSISTENCE_ATTR)

    @classmethod
    def _has_persisted_terminal_state(cls, obj, state=None):
        persisted_state = getattr(obj, cls._TERMINAL_STATE_PERSISTENCE_ATTR, None)
        if state is None:
            return persisted_state is not None
        return persisted_state == state

    @classmethod
    def persist_status_fields_with_history(
        cls,
        model_instance,
        update_values,
        *,
        history_change_reason=None,
        resync_missing=True,
        require_in_progress=False,
    ):
        """
        Persist calculation status fields through ``save()`` so history is kept.

        Celery callbacks receive model instances serialized at task-dispatch time.
        Those objects may be stale, so this method reloads and locks the current
        database row, applies only callback-managed fields, and saves that fresh
        instance. This preserves the stale-snapshot protection of queryset
        ``update()`` while still emitting the post-save signals used by
        django-simple-history and bitemporal meta-history.
        """
        if model_instance is None or getattr(model_instance, "pk", None) is None:
            return False

        model_class = model_instance.__class__
        update_values = dict(update_values or {})
        if not update_values:
            return False

        def load_locked_instance():
            queryset = model_class._default_manager.select_for_update().filter(
                pk=model_instance.pk
            )
            if require_in_progress:
                queryset = queryset.filter(is_calculated=cls.IN_PROGRESS)
            return queryset.first()

        with transaction.atomic():
            fresh_instance = load_locked_instance()

            if (
                fresh_instance is None
                and resync_missing
                and hasattr(model_class, "history")
            ):
                try:
                    from lex.process_admin.utils.bitemporal_sync import (
                        BitemporalSynchronizer,
                    )

                    BitemporalSynchronizer.sync_record_for_model(
                        model_class,
                        model_instance.pk,
                    )
                    fresh_instance = load_locked_instance()
                except Exception as sync_error:
                    logger.warning(
                        "Failed to resync main-table row before persisting "
                        "calculation status for %s(%s): %s",
                        model_class.__name__,
                        model_instance.pk,
                        sync_error,
                        exc_info=True,
                    )

            if fresh_instance is None:
                return False

            for field_name, value in update_values.items():
                setattr(fresh_instance, field_name, value)

            if history_change_reason:
                fresh_instance._history_change_reason = str(
                    history_change_reason
                )[:100]

            fresh_instance.save(
                skip_hooks=True,
                update_fields=list(update_values.keys()),
            )

            for field_name in update_values:
                setattr(model_instance, field_name, getattr(fresh_instance, field_name))

        status = update_values.get("is_calculated")
        if status in {
            cls.SUCCESS,
            cls.ERROR,
            cls.ABORTED,
            cls.CANCELLED,
        }:
            cls._register_terminal_state_persistence(model_instance)

        return True

    def _shown_in_progress(self) -> bool:
        """Whether the database shows a run of this record as going, asked now."""
        return type(self)._base_manager.filter(pk=self.pk, is_calculated=self.IN_PROGRESS).exists()

    @classmethod
    def newer_run_goes(cls, instance, calculation_id) -> bool:
        """Whether ``instance`` was started again after the run ``calculation_id``: what that run still has to say is no
        longer about the record. Told by the audit trail, where each start opens an entry; ``False`` where it has none."""
        from django.contrib.contenttypes.models import ContentType

        from lex.audit_logging.models.AuditLog import AuditLog

        if not calculation_id or not isinstance(getattr(instance, "pk", None), int):    # the trail knows no other key
            return False
        own = AuditLog.objects.filter(calculation_id=calculation_id).order_by("-pk").values_list("pk", flat=True).first()   # a client may use an id again
        if own is None:
            return False
        return AuditLog.objects.filter(
            content_type=ContentType.objects.get_for_model(type(instance)), object_id=instance.pk, pk__gt=own,
            action="update", status_records__status="pending").exclude(calculation_id=calculation_id).exists()

    def _end_run_on_worker(self, state, reason, run) -> bool:
        """Store how a run on a Celery worker ended without success, where the worker has not. Returns whether the
        record is still about this run, so that the end is worth telling.

        This copy of the record is as old as the start of the run. Saving it would put back what the
        run, or somebody else, has stored since. So nothing is written when an end is stored already, by
        the worker or by Stop, or when the record was started again. Else the worker died, or was never
        reached: only the state and the reason are written, to the row as it is now.
        """
        values = {"is_calculated": state}
        for name in ("error_message", "calculation_error_message"):     # as CallbackTask chooses it
            if hasattr(self, name):
                values[name] = reason
                break
        rows = type(self)._default_manager.filter(pk=self.pk)
        ends = (self.SUCCESS, self.ERROR, self.CANCELLED, self.ABORTED)
        if self.newer_run_goes(self, run):
            return False
        with transaction.atomic():
            # Asked in the statement that writes: Celery hands over the result before the worker's
            # callback has stored the end.
            if rows.exclude(is_calculated__in=ends).update(is_calculated=state) or not rows.exists():
                self.persist_status_fields_with_history(self, values)     # once more, for its history
                return True
        row = rows.first()
        if row is None:
            return True
        for name in values:
            setattr(self, name, getattr(row, name))
        self._register_terminal_state_persistence(self)
        return True

    @staticmethod
    def persist_error_state(calc_objs):
        persisted_objects = []
        seen_objects = set()

        for obj in CalculationModelException._ensure_list(calc_objs):
            if obj is None:
                continue

            object_identity = CalculationModel._terminal_state_identity(obj)
            if object_identity in seen_objects:
                continue
            seen_objects.add(object_identity)

            if CalculationModel._has_persisted_terminal_state(
                obj,
                CalculationModel.ERROR,
            ):
                persisted_objects.append(obj)
                continue

            try:
                CalculationModel._restore_missing_in_progress_history(obj)
                obj.is_calculated = CalculationModel.ERROR
                obj.save(skip_hooks=True)
                CalculationModel._register_terminal_state_persistence(obj)
                persisted_objects.append(obj)
            except Exception:
                logger.error(
                    f"Failed to persist calculation ERROR state for {obj}",
                    exc_info=True,
                )

        return persisted_objects

    # ------------------------------------------------------------------
    # Public cancellation API (Celery-only design)
    # ------------------------------------------------------------------

    @classmethod
    def cancel(cls, instance, *, recursive: bool = True, reason: str = "") -> dict:
        """Request cancellation of an in-progress calculation.

        Public surface for the abort/cancel button. Per the framework's
        Celery-only cancel design:

        * If the calculation was dispatched to a Celery worker we have
          a ``task_id`` in :class:`ActiveCalculationStateStore` — we
          ``app.control.revoke(task_id, terminate=True, signal="SIGTERM")``
          and immediately persist ``CANCELLED``. The worker's
          :class:`CallbackTask.on_failure` maps the resulting
          ``TaskRevokedError`` / ``SoftTimeLimitExceeded`` /
          ``WorkerLostError`` onto ``CANCELLED`` rather than ``ERROR``.
        * If no ``task_id`` is registered (sync-dispatched calc, or
          Celery never reached) we return ``cancellable=False`` —
          synchronous calculations cannot be killed in this design;
          the API layer surfaces this as HTTP 409.
        * When ``recursive=True`` (the default), every active descendant
          that shares the cancelled record's ``calculation_id`` is
          revoked the same way. This matches the user expectation that
          "abort" stops the whole running tree, not just the entry
          point the button was attached to.

        Returns a small report dict the REST endpoint serialises back
        to the caller::

            {
                "cancelled": <bool>,            # primary target outcome
                "cancellable": <bool>,          # had task_id?
                "status": "CANCELLED" | "...",    # persisted is_calculated
                "revoked_tasks": [<task_id>, ...],
                "descendants_cancelled": <int>,
            }
        """
        from lex.core.signals.ActiveCalculationStateStore import (
            ActiveCalculationStateStore,
        )
        from lex.core.signals.CalculationSignals import update_calculation_status

        if instance is None or getattr(instance, "pk", None) is None:
            return {
                "cancelled": False,
                "cancellable": False,
                "status": getattr(instance, "is_calculated", None),
                "revoked_tasks": [],
                "descendants_cancelled": 0,
            }

        # Only meaningful while running. Idempotent on terminal states.
        current_status = getattr(instance, "is_calculated", None)
        if current_status != cls.IN_PROGRESS:
            return {
                "cancelled": False,
                "cancellable": False,
                "status": current_status,
                "revoked_tasks": [],
                "descendants_cancelled": 0,
                "reason": "not_in_progress",
            }

        record_id = f"{instance._meta.model_name}_{instance.pk}"
        entry = ActiveCalculationStateStore.get_entry(record_id)
        task_id = entry.get("task_id") or None
        calculation_id = entry.get("calculation_id") or None

        # Collect every descendant first so we revoke and persist them
        # in the same pass — children dispatched from inside a parent
        # share the parent's calculation_id.
        descendants = []
        if recursive and calculation_id:
            descendants = [
                d
                for d in ActiveCalculationStateStore.find_descendants(calculation_id)
                if d.get("record_id") != record_id
            ]

        # Cluster-wide discovery: child task_ids registered by *other*
        # worker pods are invisible to this process's in-memory store.
        # Pull them from the Redis cancel index so cancel() can revoke
        # the whole tree, and set the cooperative marker so a late-booting
        # pod self-aborts. Best-effort; empty/no-op without Redis.
        from lex.core.cancellation import cluster_cancel_index

        cluster_tree = {}
        if recursive and calculation_id:
            cluster_tree = cluster_cancel_index.get_tree(calculation_id)
            cluster_cancel_index.mark_cancelled(calculation_id)

        if not task_id and not descendants and not cluster_tree:
            return {
                "cancelled": False,
                "cancellable": False,
                "status": current_status,
                "revoked_tasks": [],
                "descendants_cancelled": 0,
                "reason": "sync_calculation_not_cancellable",
            }

        revoked = []
        revoke_reason = reason or "Calculation cancelled by user"

        # Issue the revokes BEFORE flipping DB state. If revoke raises,
        # we surface the error rather than leaving the DB in a state
        # that says "CANCELLED" while a worker is still computing.
        if task_id:
            cls._revoke_celery_task(task_id)
            revoked.append(task_id)

        descendants_cancelled = 0
        for desc in descendants:
            desc_task = desc.get("task_id") or None
            if desc_task:
                try:
                    cls._revoke_celery_task(desc_task)
                    revoked.append(desc_task)
                except Exception:  # pragma: no cover — best-effort
                    logger.warning(
                        "Failed to revoke descendant task %s during cancel of %s",
                        desc_task,
                        record_id,
                        exc_info=True,
                    )
            # Persist CANCELLED on the descendant row too — the worker
            # callback will also do this, but doing it here guarantees
            # the UI sees the new state immediately even if the worker
            # is wedged.
            cls._persist_cancelled_by_entry(desc, revoke_reason)
            descendants_cancelled += 1

        # Revoke any cluster-discovered task not already handled above
        # (children that ran on other pods). The worker's on_failure maps
        # the resulting Terminated/TaskRevokedError to CANCELLED and the
        # merged self-termination work makes the now-idle pod exit.
        already_revoked = set(revoked)
        for cluster_record_id, cluster_task in cluster_tree.items():
            if not cluster_task or cluster_task in already_revoked:
                continue
            if cluster_record_id == record_id:
                continue
            try:
                cls._revoke_celery_task(cluster_task)
                revoked.append(cluster_task)
                already_revoked.add(cluster_task)
            except Exception:  # pragma: no cover — best-effort
                logger.warning(
                    "Failed to revoke cluster-discovered task %s during cancel of %s",
                    cluster_task,
                    record_id,
                    exc_info=True,
                )

        # Persist CANCELLED on the primary target.
        cls._persist_cancelled(instance, revoke_reason)
        try:
            update_calculation_status(instance)
        except Exception:  # pragma: no cover
            logger.warning(
                "Failed to broadcast CANCELLED status for %s", record_id, exc_info=True
            )

        return {
            "cancelled": True,
            "cancellable": True,
            "status": cls.CANCELLED,
            "revoked_tasks": revoked,
            "descendants_cancelled": descendants_cancelled,
        }

    # ------------------------------------------------------------------
    # Operator visibility & stuck-calculation recovery
    # ------------------------------------------------------------------

    @classmethod
    def list_in_progress(cls) -> list:
        """Return a structured report of every active calculation.

        Public surface for the operator dashboard / CLI / REST endpoint.
        Each item exposes only the fields a human or external tool needs;
        internal bookkeeping (the monotonic clock reading, the raw entry
        shape) stays hidden.

        The returned list is sorted oldest-first — that is the order an
        operator wants when triaging a backlog.

        Each item::

            {
                "record_id":      str,        # "<model_name>_<pk>"
                "record":         str,        # human-readable __str__
                "model_label":    str,        # "<app_label>.<model_name>"
                "calculation_id": str,        # "" if none
                "task_id":        str | None, # None for sync / unknown
                "started_at":     str,        # UTC ISO-8601
                "age_seconds":    float,
                "cancellable":    bool,       # True iff a Celery task_id is known
            }
        """
        from lex.core.signals.ActiveCalculationStateStore import (
            ActiveCalculationStateStore,
        )

        return [
            cls._public_entry(entry)
            for entry in ActiveCalculationStateStore.list_active()
        ]

    @classmethod
    def find_stuck(cls, older_than_seconds: float) -> list:
        """Return active calculations older than ``older_than_seconds``.

        Same shape as :meth:`list_in_progress`. ``older_than_seconds``
        must be ``>= 0``; negative values raise ``ValueError`` (delegated
        to the underlying store, which has the same contract).

        Threshold semantics are inclusive: passing ``0`` returns every
        active calculation; ``300`` returns calculations that have been
        running at least five minutes.
        """
        from lex.core.signals.ActiveCalculationStateStore import (
            ActiveCalculationStateStore,
        )

        return [
            cls._public_entry(entry)
            for entry in ActiveCalculationStateStore.list_active(
                older_than_seconds=older_than_seconds,
            )
        ]

    @classmethod
    def cancel_stuck(
        cls,
        older_than_seconds: float,
        *,
        reason: str = "Calculation exceeded stuck-calculation threshold",
    ) -> dict:
        """Cancel every calculation older than ``older_than_seconds``.

        Reuses the per-record :meth:`cancel` machinery (Celery revoke +
        ``CANCELLED`` persistence + audit) for each candidate, so the
        terminal state, audit row, and websocket broadcast are identical
        to a single user-initiated cancel — operators do not need a
        parallel code path that has to be kept in sync.

        Calculations dispatched synchronously (no ``task_id``) cannot be
        revoked in this design (mirroring :meth:`cancel`); they are
        reported back as ``skipped`` rather than cancelled, so the caller
        can decide what to do (e.g. surface them to a human, restart the
        worker process).

        Returns::

            {
                "threshold_seconds":     float,
                "candidates":            int,    # how many were stuck
                "cancelled":             int,    # successfully cancelled
                "skipped_not_cancellable": int,  # sync calcs / no task_id
                "errors":                int,    # exceptions during cancel
                "results": [
                    {"record_id": str, "outcome": "cancelled" | "skipped" | "error",
                     "status": str, "detail": str | None},
                    ...
                ],
            }

        ``recursive=True`` is implied by reusing :meth:`cancel`: any
        descendant sharing the parent's ``calculation_id`` is revoked
        with the parent. Each parent therefore appears only once in
        ``results``; descendants do not get a second top-level row.
        """
        from django.apps import apps

        stuck = cls.find_stuck(older_than_seconds)
        results = []
        cancelled = 0
        skipped = 0
        errors = 0

        # Cancelling a parent revokes its descendants too (the recursive
        # walk in cancel()). Skip any record_id we have already collapsed
        # under a parent's calculation_id so we do not call cancel() twice
        # on the same row in the same sweep.
        already_handled: set = set()

        for entry in stuck:
            record_id = entry["record_id"]
            if record_id in already_handled:
                continue

            instance = cls._resolve_instance_for_entry(entry, apps)
            if instance is None:
                results.append(
                    {
                        "record_id": record_id,
                        "outcome": "error",
                        "status": None,
                        "detail": "could_not_resolve_instance",
                    }
                )
                errors += 1
                already_handled.add(record_id)
                continue

            try:
                report = cls.cancel(instance, recursive=True, reason=reason)
            except Exception as exc:  # pragma: no cover — defensive
                logger.exception(
                    "cancel_stuck: cancel() raised for %s", record_id
                )
                results.append(
                    {
                        "record_id": record_id,
                        "outcome": "error",
                        "status": getattr(instance, "is_calculated", None),
                        "detail": str(exc),
                    }
                )
                errors += 1
                already_handled.add(record_id)
                continue

            outcome = "cancelled" if report.get("cancelled") else "skipped"
            if outcome == "cancelled":
                cancelled += 1
            else:
                skipped += 1

            results.append(
                {
                    "record_id": record_id,
                    "outcome": outcome,
                    "status": report.get("status"),
                    "detail": report.get("reason"),
                }
            )

            already_handled.add(record_id)
            # Mark every descendant the cancel walk just collapsed so we
            # don't try to cancel them as standalone targets in this sweep.
            calc_id = entry.get("calculation_id") or ""
            if calc_id:
                for other in stuck:
                    if other.get("calculation_id") == calc_id:
                        already_handled.add(other["record_id"])

        return {
            "threshold_seconds": float(older_than_seconds),
            "candidates": len(stuck),
            "cancelled": cancelled,
            "skipped_not_cancellable": skipped,
            "errors": errors,
            "results": results,
        }

    @staticmethod
    def _public_entry(entry: dict) -> dict:
        """Project a raw store entry into the public report shape."""
        task_id = entry.get("task_id") or None
        return {
            "record_id": entry.get("record_id", ""),
            "record": entry.get("record", entry.get("record_id", "")),
            "model_label": entry.get("model_label", ""),
            "calculation_id": entry.get("calculation_id", ""),
            "task_id": task_id,
            "started_at": entry.get("started_at_iso", ""),
            "age_seconds": float(entry.get("age_seconds", 0.0)),
            "cancellable": bool(task_id),
        }

    @classmethod
    def _resolve_instance_for_entry(cls, entry: dict, apps) -> "Optional[CalculationModel]":
        """Resolve a store entry back to its model instance.

        Mirrors :meth:`_persist_cancelled_by_entry`'s lookup but returns
        the live row instead of writing to it, so :meth:`cancel_stuck`
        can dispatch to the existing :meth:`cancel` machinery.
        """
        model_label = entry.get("model_label") or ""
        record_pk = entry.get("record_pk") or ""
        if not model_label or "." not in model_label or not record_pk:
            return None
        app_label, model_name = model_label.split(".", 1)
        try:
            model_class = apps.get_model(app_label, model_name)
        except Exception:
            return None
        try:
            return model_class._default_manager.filter(pk=record_pk).first()
        except Exception:
            return None

    @staticmethod
    def _revoke_celery_task(task_id: str) -> None:
        """Revoke a Celery task by id with SIGTERM (instant kill)."""
        from celery import current_app

        current_app.control.revoke(task_id, terminate=True, signal="SIGTERM")

    @classmethod
    def _persist_cancelled(cls, instance, reason: str) -> None:
        """Flip ``is_calculated=CANCELLED`` and persist, mirroring ERROR path."""
        from lex.core.signals.ActiveCalculationStateStore import (
            ActiveCalculationStateStore,
        )

        try:
            instance.is_calculated = cls.CANCELLED
            if hasattr(instance, "calculation_error_message"):
                instance.calculation_error_message = reason
            elif hasattr(instance, "error_message"):
                instance.error_message = reason
            instance.save(skip_hooks=True)
            cls._register_terminal_state_persistence(instance)
        except Exception:
            logger.error(
                "Failed to persist CANCELLED state for %s", instance, exc_info=True
            )
        finally:
            try:
                record_id = f"{instance._meta.model_name}_{instance.pk}"
                ActiveCalculationStateStore.clear(record_id)
            except Exception:  # pragma: no cover
                pass

    @classmethod
    def _persist_cancelled_by_entry(cls, entry: dict, reason: str) -> None:
        """Resolve a state-store entry back to a row and persist CANCELLED."""
        from django.apps import apps
        from lex.core.signals.ActiveCalculationStateStore import (
            ActiveCalculationStateStore,
        )

        model_label = entry.get("model_label") or ""
        record_pk = entry.get("record_pk") or ""
        if not model_label or "." not in model_label or not record_pk:
            return
        app_label, model_name = model_label.split(".", 1)
        try:
            model_class = apps.get_model(app_label, model_name)
        except Exception:
            return
        try:
            row = model_class._default_manager.filter(pk=record_pk).first()
        except Exception:
            row = None
        if row is None:
            ActiveCalculationStateStore.clear(entry.get("record_id", ""))
            return
        cls._persist_cancelled(row, reason)

    @staticmethod
    def build_exception_chain(exception, current_obj=None):
        calc_obj, exception_details, stack_trace = find_exception_artifacts(exception)

        if current_obj is not None and (not calc_obj or calc_obj[-1] is not current_obj):
            calc_obj = calc_obj + [current_obj]

        return calc_obj, exception_details, stack_trace


    def update(self):
        """
        Placeholder for update logic. Subclasses should override this method
        if they provide 'update' functionality.
        """
        raise NotImplementedError(
            f"{self.__class__.__name__} must override the 'update' or 'calculate' method."
        )

    def calculate(self):
        """
        Placeholder for calculation logic. Subclasses should override this method
        if they provide 'calculate' functionality.
        """
        raise NotImplementedError(
            f"{self.__class__.__name__} must override the 'update' or 'calculate' method."
        )




    @hook(BEFORE_SAVE)
    def before_save(self):
        pass

        # Check if it's a new instance
        if self._state.adding:
            self.is_creation = True
        else:
            self.is_creation = False

    def lex_func(self):
        """
        Dynamically selects the overridden calculation method ('calculate' or 'update').

        A subclass may override ``calculate`` or ``update`` with a plain method
        **or** with a ``@lex_shared_task``-decorated method.  In the latter case
        the attribute on the instance is an ``EnhancedBoundTaskMethod`` proxy
        (from celery_tasks.py) which does **not** expose ``__func__``.

        Detection strategy:
        1. If the attribute has ``__func__``, compare it to the base-class
           implementation (the classic plain-method path).
        2. If ``__func__`` is missing, the attribute is a task proxy — which
           means the subclass *did* override the method with a Celery task.
        """
        calculate_attr = self.calculate
        update_attr = self.update

        # Check 'calculate' first
        func = getattr(calculate_attr, '__func__', None)
        if func is not None:
            # Plain method — check if it was overridden
            if func is not CalculationModel.calculate:
                return calculate_attr
        else:
            # No __func__ → task-wrapped descriptor → subclass overrode it
            return calculate_attr

        # Then check 'update'
        func = getattr(update_attr, '__func__', None)
        if func is not None:
            if func is not CalculationModel.update:
                return update_attr
        else:
            return update_attr

        # Fallback will raise NotImplementedError when called
        return self.calculate




    def should_use_celery(self) -> bool:
        """
        Determine if calculation should use Celery based on configuration and availability.

        The framework dispatches every root calculation to Celery whenever
        ``CELERY_ACTIVE=true`` and the broker is reachable, regardless of
        whether the user's ``calculate()`` / ``update()`` method is wrapped
        with ``@lex_shared_task``. Undecorated methods are dispatched
        through the generic ``calc_and_save`` task — see
        :meth:`dispatch_calculation_task`.

        Returns:
            bool: True if Celery should be used, False for synchronous execution
        """

        # Check if Celery is enabled in settings
        if not os.getenv("CELERY_ACTIVE", "").lower() == 'true':
            return False

        # Check if Celery is available by trying to import and test connection
        try:
            from celery import current_app
            # Test if we can access Celery (this will fail if broker is down)
            current_app.control.inspect()
            return True
        except Exception:
            # Celery not available, fall back to synchronous execution
            return False

    def dispatch_calculation_task(self):
        """
        Dispatch calculation to a Celery worker.

        If the user's calculate/update method is decorated with
        ``@lex_shared_task`` (i.e. ``lex_func()`` exposes ``.delay``) the
        task is dispatched directly. Otherwise the calculation is wrapped
        in the generic ``calc_and_save`` task, so any
        :class:`CalculationModel` can run on a worker without requiring
        the user to decorate their method.

        Returns:
            AsyncResult: Celery task result object
        """

        # Extract only the calculation_id from context to avoid pickling issues
        context = operation_context.get()
        request_obj = context['request_obj'] or {}
        request_obj_extracted = OperationContext.extract_info_request(request_obj)
        new_context = {**context, "request_obj": request_obj_extracted}

        # For backward compatibility
        func = self.lex_func()

        # Dispatch single model calculation to Celery with calculation_id.
        # Called from calculate_hook, the stack already has this model on top,
        # so either task files what the calculation logs under this model.
        from lex.audit_logging.utils.ModelContext import copy_for_dispatch
        model_context = copy_for_dispatch()

        if hasattr(func, 'delay'):
            # Method itself is a @lex_shared_task — dispatch it directly.
            task_result = func.delay(context=new_context, model_context=model_context)
        else:
            # Undecorated method — use the generic calc_and_save task,
            # which calls ``model.lex_func()()`` inside the worker. This
            # is the path that makes every calculation Celery-eligible
            # regardless of user decoration.
            from lex.lex_app.celery_tasks import calc_and_save
            task_result = calc_and_save.delay(
                [self],
                context=new_context,
                model_context=model_context,
            )

        # Record the celery task_id against this record so that a later
        # cancel request has a handle to revoke. The active-state store
        # is already the per-process registry tracking active calcs;
        # piggybacking on it avoids inventing a parallel cache and keeps
        # the parent->child relationship (shared calculation_id) trivially
        # queryable for the recursive-cancel walk in ``cancel()``.
        try:
            from lex.core.signals.ActiveCalculationStateStore import (
                ActiveCalculationStateStore,
            )

            record_id = f"{self._meta.model_name}_{self.pk}"
            ActiveCalculationStateStore.set_task_id(
                record_id, getattr(task_result, "id", None)
            )
        except Exception as store_error:  # pragma: no cover — defensive
            logger.warning(
                "Failed to register task_id for cancel support: %s",
                store_error,
                exc_info=True,
            )

        # Register with WaitForTasks context if one exists
        from lex.lex_app.celery_tasks import register_task_with_context
        return register_task_with_context(task_result)

    def _run_in_calculation_executor(self):
        """
        Synchronous-fallback dispatcher for ``execute_calculation_sync``.

        Historically this method submitted the calculation to a dedicated
        thread pool in order to free the ASGI single-thread executor.  That
        introduced two regressions that the Cluster-7 behavioural tests
        ([test-plan/test-clusters.md#7-calculation-state-machine](../../test_project/test-plan/test-clusters.md))
        immediately surfaced:

        1. **Cross-thread DB deadlock.**  ``LexModel.save()`` runs inside
           ``transaction.atomic()`` and holds row locks on the caller's
           connection.  The worker thread opens its **own** Django
           connection (connections are thread-local) and any write against
           the same row waits forever for the caller's lock — while the
           caller is blocked on ``future.result()``.  Parent → child
           hierarchies (test 7.5+) hang outright.
        2. **`operation_context` ContextVar isolation.**  ``copy_context()``
           gives the worker a *copy*; mutations made inside the worker
           (e.g. ``OperationContext.__enter__`` setting ``calculation_id``)
           **do not propagate back** to the caller.  The caller's
           except-branch cleanup then calls ``ContextResolver.resolve()``
           which raises ``Missing calculation_id in operation context``.

        Both problems disappear when the sync fallback runs inline on the
        caller's thread — which is also the only way to preserve the
        documented "synchronous" contract.

        The original goal of the thread pool — freeing the ASGI
        single-thread executor during heavy calculations — is **already
        achieved upstream** by ``One.update()``, which submits
        ``calculate_hook`` to ``_calculation_executor`` and returns HTTP
        202 immediately.  By the time ``calculate_hook`` reaches this
        fallback it is already off the ASGI thread, so a second hop is
        both unnecessary and harmful.

        ``_calculation_executor`` is still exported at module scope for
        ``One.py``'s fire-and-forget HTTP-202 path; only the nested
        re-submit was removed.
        """
        return self.execute_calculation_sync()

    def execute_calculation_sync(self):
        """
        Execute calculation synchronously in the current thread.
        """
        from lex.core.signals.CalculationSignals import update_calculation_status

        self._clear_terminal_state_persistence(self)
        func = self.lex_func()
        exception_details = None
        stack_trace = None
        try:
            if hasattr(self, "is_atomic") and not self.is_atomic:
                with calculation_execution_context():
                    func()
                self.is_calculated = self.SUCCESS
            else:
                with transaction.atomic():
                    with calculation_execution_context():
                        func()
                    self.is_calculated = self.SUCCESS

        except Exception as e:
            # Store error details
            fallback_stack_trace = traceback.format_exc()
            exception_details = resolve_exception_detail(e, fallback=str(e))
            stack_trace = resolve_exception_traceback(
                e,
                fallback=fallback_stack_trace,
            )
            error_details = f"{exception_details}\n\n{stack_trace}"
            # If the exception bubbling up is a cancellation signal
            # (cooperative CalculationCancelled, or a worker-side
            # Terminated/SoftTimeLimit/Revoked/WorkerLost propagated
            # synchronously into this thread), the terminal state must
            # be CANCELLED, not ERROR. ERROR would lie to the user — they
            # pressed cancel and the audit would say "the calc crashed".
            from lex.lex_app.celery_tasks import _is_cancellation_exception

            if _is_cancellation_exception(e):
                self.is_calculated = self.CANCELLED
            else:
                self.is_calculated = self.ERROR

            if hasattr(self, 'calculation_error_message'):
                self.calculation_error_message = error_details
            elif hasattr(self, 'error_message'):
                self.error_message = error_details

            raise
        finally:
            try:
                context = ContextResolver.resolve()

                # Only perform cleanup if this is the ROOT process
                # If we are a child process, we leave our logs in cache so the parent/frontend
                # can still access them until the entire operation completes.
                is_root = False
                if context.root_record and context.current_record:
                    if context.root_record == context.current_record:
                        is_root = True
                elif context.current_record and not context.parent_record:
                    # If no explicit root but also no parent, we are effectively root
                    is_root = True

                if is_root:
                    calc_id = context.calculation_id
                    # A run that did not succeed was rolled back with its log
                    # rows; the cache about to be purged still holds the log.
                    if self.is_calculated != self.SUCCESS:
                        from lex.audit_logging.models.CalculationLog import CalculationLog

                        CalculationLog.keep_rolled_back_log(calc_id, context.root_record, self)
                    # If we are root, we can clean up everything for this calculation ID
                    # or just our specific key. Cleaning everything ensures no orphaned child keys.
                    cleanup_result = CacheManager.cleanup_calculation(calculation_id=calc_id)

                    if cleanup_result.success:
                        logger.info(f"Root process cleanup successful for calculation {calc_id}")
                    else:
                        logger.warning(
                            f"Root process cleanup had errors for calculation {calc_id}: {cleanup_result.errors}")
                else:
                    logger.debug(f"Skipping cache cleanup for child process {context.current_record}")

            except Exception as cleanup_error:
                logger.error(f"Cache cleanup failed after calculation hook: {str(cleanup_error)}")

            try:
                self.save(skip_hooks=True)
                self._register_terminal_state_persistence(self)
                update_calculation_status(
                    self,
                    exception_details=exception_details,
                    stack_trace=stack_trace,
                )
            except Exception as status_update_error:
                logger.error(
                    "Failed to persist/notify terminal calculation state for %s: %s",
                    self,
                    status_update_error,
                    exc_info=True,
                )
            if self.is_calculated == self.SUCCESS:
                try:
                    from lex.audit_logging.utils.calculation_audit import (
                        ensure_terminal_calculation_audit,
                    )

                    ensure_terminal_calculation_audit(
                        self,
                        audit_status="success",
                        error_message=exception_details,
                        stack_trace=stack_trace,
                    )
                except Exception as audit_error:
                    logger.error(
                        "Failed to finalize terminal audit log for %s: %s",
                        self,
                        audit_error,
                        exc_info=True,
                    )
            elif self.is_calculated == self.CANCELLED:
                try:
                    from lex.audit_logging.utils.calculation_audit import (
                        ensure_terminal_calculation_audit,
                    )

                    ensure_terminal_calculation_audit(
                        self,
                        audit_status="cancelled",
                        error_message=exception_details or "Calculation cancelled by user",
                        stack_trace=stack_trace,
                    )
                except Exception as audit_error:
                    logger.error(
                        "Failed to finalize terminal audit log for %s: %s",
                        self,
                        audit_error,
                        exc_info=True,
                    )

    @hook(AFTER_UPDATE, condition=WhenFieldValueIs("is_calculated", IN_PROGRESS))
    @hook(AFTER_CREATE, condition=WhenFieldValueIs("is_calculated", IN_PROGRESS))
    def calculate_hook(self):
        """
        Enhanced calculation hook with Celery integration.

        Dispatches calculations to Celery workers when celery_active=True and Celery
        is available, otherwise falls back to synchronous execution. Proper status
        management ensures IN_PROGRESS -> SUCCESS/ERROR transitions.
        """
        # When CalculationModel.save() defers the hook, return immediately.
        # The save method will call calculate_hook() directly after the
        # IN_PROGRESS state is committed.
        if getattr(self, "_defer_calculate_hook", False):
            return

        from lex.core.signals.CalculationSignals import update_calculation_status
        from lex.core.signals.ActiveCalculationStateStore import ActiveCalculationStateStore
        from lex.lex_app.celery_tasks import TaskOutOfReach
        import logging
        logger = logging.getLogger(__name__)

        # Prevent recursive execution when internal save paths (e.g. FileField.save)
        # call self.save() while this hook is already processing the same instance.
        if getattr(self, "_calculation_hook_in_progress", False):
            logger.debug(f"Skipping re-entrant calculate_hook for {self}")
            return

        self._calculation_hook_in_progress = True
        self._clear_terminal_state_persistence(self)
        self._queue_missing_in_progress_history(self)
        task_dispatched = on_worker = False
        # The run puts this model on top of the model context stack, unless
        # its caller already did (see child_calculation_context). The frame is
        # opened before the run is either dispatched or run in this thread, and
        # closed in ``finally``, so it covers both routes:
        # - synchronously, the run itself and the terminal bookkeeping in
        #   execute_calculation_sync;
        # - on Celery, the dispatch: the task is shipped a copy of the stack
        #   with this model on top. A ``@lex_shared_task`` calculate() runs on
        #   that stack as it is, and the generic calc_and_save task finds the
        #   model already on top and does not push it again;
        # - on both, the failure handling in ``except``, which runs in this
        #   thread when the task failed.
        # The terminal bookkeeping and the failure handling decide from the
        # stack whether this run is the root. Without the frame, a
        # CalculationModel saved inside another calculation filed its lines
        # under the caller and, saved by the root, was taken for the root: it
        # purged the run's live log and kept that log as its own. The API's
        # background thread calls this hook inside its copy of the request
        # context, on a stack that already holds the record.
        own_frame = ExitStack()
        try:
            # ── Ensure this record is registered in the cache store ──
            # For child calculations (triggered from within a parent's
            # calculate()), the API-level early registration in One.py didn't
            # run.  Register here so the reconciliation snapshot includes
            # child records and page-refresh shows the correct spinner.
            #
            # IMPORTANT: Child calculations MUST use the parent's
            # calculation_id from operation_context to preserve the
            # parent→child hierarchy that the AuditLog/ContextResolver
            # system depends on.  We must NOT generate synthetic IDs.
            record_id = f"{self._meta.model_name}_{self.pk}"
            existing_calc_id = ActiveCalculationStateStore.get_calculation_id(record_id)

            if not existing_calc_id:
                from lex.api.utils import operation_context as _op_ctx
                try:
                    calc_id = _op_ctx.get().get("calculation_id") or ""
                except Exception:
                    calc_id = ""

                ActiveCalculationStateStore.mark_in_progress(
                    record_id=record_id,
                    calculation_id=calc_id,
                    record=str(self),
                    model_name=self._meta.object_name,
                    model_label=self._meta.label_lower,
                    record_pk=self.pk,
                )

            try:
                # Broadcast IN_PROGRESS so all WebSocket subscribers see
                # this calculation as active immediately.
                update_calculation_status(self)
            except Exception as status_error:
                logger.warning(
                    f"Failed to publish IN_PROGRESS status for {self}: {status_error}",
                    exc_info=True,
                )

            own_frame.enter_context(child_calculation_context(self))
            if self.should_use_celery():
                # Dispatch to Celery worker
                on_worker = True
                logger.info(f"Dispatching calculation for {self} to Celery worker")

                from lex.lex_app.celery_tasks import (
                    FireAndForget,
                    WaitForTasks,
                )

                has_explicit_async_context = (
                    FireAndForget.get_current_context() is not None
                    or WaitForTasks.get_current_context() is not None
                )

                # Always dispatch. If an explicit async context is active we
                # reuse it; otherwise we open our own WaitForTasks and block on
                # the child task. A nested calculation inside a worker therefore
                # dispatches (and blocks) by default rather than running inline,
                # so nested calcs parallelise across workers.
                #
                # Abort-safety (Report 1 — abort→resume): a dispatched nested
                # task creates a broker message that outlives an abort, and the
                # broker redelivers it after a restart. That is handled by the
                # cluster cancel index, NOT by running inline: cancel() persists
                # a Redis "cancelled" marker for the calculation_id
                # (mark_cancelled, survives restarts unlike the in-memory
                # revoke), and every dispatched task — calc_and_save and the
                # @lex_shared_task wrapper alike — checks that marker at task
                # start and self-aborts with CalculationCancelled, so a
                # redelivered child lands CANCELLED instead of silently
                # resuming.
                if has_explicit_async_context:
                    task_result = self.dispatch_calculation_task()
                    task_dispatched = True
                else:
                    with WaitForTasks():
                        task_result = self.dispatch_calculation_task()
                        task_dispatched = True
                    # The wait is over. The worker has said how the run ended in its own process, not in the list of
                    # this one, which would refuse the record's next start (run_goes). A run that the
                    # record still shows is remembered, so that Stop reaches it.
                    if not self._shown_in_progress():
                        ActiveCalculationStateStore.forget(record_id, existing_calc_id or calc_id)

                # Note: Status will be updated by CallbackTask.on_success/on_failure
                # Model remains in IN_PROGRESS state until task completes
                if task_dispatched:
                    logger.info(f"Calculation task {task_result.id} dispatched for {self}")

            else:
                # Execute synchronously as fallback
                logger.info(f"Executing calculation for {self} synchronously (Celery not available)")
                self._run_in_calculation_executor()

        except TaskOutOfReach:
            # Nobody here knows how the run ends, and its worker says so on the record. Until then it goes, and Stop
            # reaches it: nothing is written, and it stays remembered. Who waited for it gets the error.
            logger.warning("The run of %s goes on without being waited for", self, exc_info=True)
            raise
        except Exception as e:
            # Nested hook invocations may already normalize failures into
            # CalculationModelException. Re-raise as-is to avoid noisy
            # # re-wrapping and duplicated error handling.


            # Handle any errors in task dispatch or synchronous execution
            logger.error(f"Calculation failed for {self}: {e}", exc_info=True)
            # Cancellation must collapse onto CANCELLED rather than ERROR —
            # whether it surfaced from a Celery worker that was revoked
            # (TaskRevokedError / WorkerLostError / SoftTimeLimitExceeded /
            # Terminated) or from a cooperative in-process raise
            # (CalculationCancelled). Without this branch, the
            # except-block below would persist ERROR and overwrite the
            # CANCELLED state cancel() already wrote, leaving the audit row
            # in the wrong terminal state.
            from lex.lex_app.celery_tasks import _is_cancellation_exception

            is_cancellation = _is_cancellation_exception(e)
            status_was_error = self.is_calculated == self.ERROR
            status_was_cancelled = self.is_calculated == self.CANCELLED
            target_terminal_state = (
                self.CANCELLED if is_cancellation else self.ERROR
            )
            self.is_calculated = target_terminal_state

            # Store error message if the model has an error_message field
            stack_trace = traceback.format_exc()
            exception_details = resolve_exception_detail(e, fallback=str(e))
            # Clean up cache and save error state
            try:
                context = ContextResolver.resolve()

                # Only perform cleanup if this is the ROOT process
                is_root = False
                if context.root_record and context.current_record:
                    if context.root_record == context.current_record:
                        is_root = True
                elif context.current_record and not context.parent_record:
                    is_root = True

                if is_root:
                    calc_id = context.calculation_id
                    # Same as in execute_calculation_sync, for a failure that
                    # never reached its cleanup; a no-op once that kept the log.
                    from lex.audit_logging.models.CalculationLog import CalculationLog

                    CalculationLog.keep_rolled_back_log(calc_id, context.root_record, self)
                    # Clean up all keys associated with this calculation ID
                    cleanup_result = CacheManager.cleanup_calculation(calculation_id=calc_id)

                    if cleanup_result.success:
                        logger.info(f"Root process cleanup successful after calculation hook for calculation {calc_id}")
                    else:
                        logger.warning(f"Root process cleanup had errors after calculation hook for calculation {calc_id}: {cleanup_result.errors} ")
                else:
                    logger.debug(f"Skipping cache cleanup for child process {context.current_record}")

            except Exception as cleanup_error:
                logger.error(f"Cache cleanup failed after calculation hook: {str(cleanup_error)}")

            calc_obj, exception_chain, stack_trace_chain = self.build_exception_chain(
                e,
                current_obj=self,
            )
            full_exception_chain = exception_chain + [exception_details]
            full_stack_trace_chain = stack_trace_chain + [stack_trace]
            preferred_exception_detail = (
                select_preferred_exception_detail(full_exception_chain)
                or exception_details
            )
            preferred_stack_trace = (
                select_preferred_stack_trace(full_stack_trace_chain)
                or stack_trace
            )

            # Persist terminal state (ERROR or CANCELLED) and notify websocket
            # clients. Always save self even when execute_calculation_sync
            # already did — to cover cases where the failure originated in
            # calculate_hook itself (e.g. dispatch failure) or where the
            # parent's own calculate() raised directly.
            terminal_state_already_persisted = self._has_persisted_terminal_state(
                self,
                target_terminal_state,
            )
            try:
                still_ours = True
                if on_worker:
                    still_ours = self._end_run_on_worker(target_terminal_state, preferred_exception_detail, existing_calc_id or calc_id)
                elif not terminal_state_already_persisted:
                    self.save(skip_hooks=True)
                    self._register_terminal_state_persistence(self)
                if still_ours and not (status_was_error or status_was_cancelled):
                    update_calculation_status(
                        self,
                        exception_details=preferred_exception_detail,
                        stack_trace=preferred_stack_trace,
                    )
            except Exception as status_update_error:
                logger.error(
                    f"Failed to persist/notify {target_terminal_state} state for {self}: {status_update_error}",
                    exc_info=True,
                )
            self._pending_terminal_audit = {
                # Distinguish user-cancellation from a genuine crash in the
                # deferred audit row, mirroring the in-process branch above
                # and the worker-side ``CallbackTask._update_model_status``
                # mapping in ``lex_app.celery_tasks``.
                "audit_status": "cancelled" if is_cancellation else "failure",
                "error_message": preferred_exception_detail,
                "stack_trace": preferred_stack_trace,
            }
            calc_obj_to_persist = calc_obj[:-1] if calc_obj and calc_obj[-1] is self else calc_obj
            # On cancellation, descendants were already revoked + flipped to
            # CANCELLED by ``cancel()``'s recursive walk; we must not now
            # persist ERROR on top of them via the generic error path.
            if not is_cancellation:
                self.persist_error_state(calc_obj_to_persist)
            raise CalculationModelException(
                calc_obj=calc_obj,
                exception_details=full_exception_chain,
                stack_trace=full_stack_trace_chain,
            ) from e
        finally:
            # Ensure the guard does not leak across future independent saves.
            if hasattr(self, "_calculation_hook_in_progress"):
                delattr(self, "_calculation_hook_in_progress")
            own_frame.close()
