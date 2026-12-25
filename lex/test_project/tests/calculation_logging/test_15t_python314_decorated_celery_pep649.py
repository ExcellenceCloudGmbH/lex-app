"""Python 3.14+ CalculationLog hierarchy and terminal audit on @lex_shared_task routes.

Intent: When a ``CalculationModel``'s ``calculate()`` is decorated with
``@lex_shared_task`` (including with PEP 649 deferred forward-reference
annotations on Python 3.14+), ``CalculationModel.dispatch_calculation_task``
injects ``context`` and ``model_context`` kwargs so the worker files
``LexLogger`` lines under the model's own ``CalculationLog`` node and closes
the ``AuditLog`` entry cleanly. On Python 3.14+, Celery's ``_getfullargspec``
followed ``__wrapped__`` and rejected ``context`` / ``model_context`` in
``check_arguments`` (breaking 15.72–15.74 and 15.77); ``lex_shared_task`` now
preserves the variadic task header so root, nested, and PEP 649-annotated
decorated runs produce the exact documented log tree across Python 3.12–3.15+.

Cluster 15t — scenarios 15.102–15.104. Type: I.
Covers: lex/lex_app/celery_tasks.py (lex_shared_task),
lex/core/models/CalculationModel.py (dispatch_calculation_task).
Run: python -m lex pytest lex/test_project/tests/calculation_logging/test_15t_python314_decorated_celery_pep649.py -v
"""

from __future__ import annotations

import sys

import pytest

from lex.audit_logging.models.AuditLog import AuditLog
from lex.audit_logging.models.AuditLogStatus import AuditLogStatus
from lex.lex_app.celery_tasks import lex_shared_task
from lex.test_project.tests.celery_async.test_8h_eager_end_to_end import _celery_eager

from . import _CalcLogTestCase
from .models import (
    ALL_MODELS,
    DECORATED_RUN_MODELS,
    NESTED_RUN_MODELS,
    LogCeleryInnerSavedCalc,
    LogCeleryMiddleSavedCalc,
    LogCeleryRootCalc,
    LogInnerSavedCalc,
)

pytestmark = pytest.mark.calculation_logging


class TestCluster15t_Python314DecoratedCeleryCalcLog(_CalcLogTestCase):
    """Cluster 15t: @lex_shared_task CalculationLog hierarchy and PEP 649 annotations on Python 3.14+."""

    e2e_models = ALL_MODELS + NESTED_RUN_MODELS + DECORATED_RUN_MODELS
    e2e_unpatch = {"ensure_terminal_calculation_audit", "store_message", "build_cache_key"}

    def test_15_102_decorated_root_dispatched_on_celery_records_log_node_and_success_audit(self) -> None:
        """
        Scenario 15.102: A @lex_shared_task root CalculationModel dispatched via Celery writes its CalculationLog and closes AuditLog as success.
        Given: CELERY_ACTIVE with eager worker execution and an unframed LogCeleryRootCalc save.
        When:  LogCeleryRootCalc(is_calculated=IN_PROGRESS).save() dispatches calculate() with context and model_context.
        Then:  CalculationLog has one root node keyed to the record containing its logged line, and
               its AuditLog entry records terminal status ``success``.
        """
        with _celery_eager():
            root = LogCeleryRootCalc(
                name="py314-root",
                is_calculated=LogCeleryRootCalc.IN_PROGRESS,
            )
            root.save()

        root.refresh_from_db()
        self.assertEqual(root.is_calculated, LogCeleryRootCalc.SUCCESS)
        self.assert_log_row(root, parent=None, contains="celery root py314-root")
        self.assert_total_rows(1)

        audit_log = AuditLog.objects.get(calculation_id=self.calc_id)
        self.assertEqual(
            list(AuditLogStatus.objects.filter(audit_log=audit_log).values_list("status", flat=True)),
            ["success"],
        )

    def test_15_103_nested_decorated_middle_and_inner_calculations_preserve_three_level_tree(self) -> None:
        """
        Scenario 15.103: Nested @lex_shared_task middle calculation preserves root -> middle -> inner CalculationLog parent links.
        Given: a root calculation whose calculate() saves LogCeleryMiddleSavedCalc (which in turn saves LogInnerSavedCalc).
        When:  the root runs under eager Celery dispatch.
        Then:  CalculationLog records three nodes linked root -> middle -> inner under one calculationId.
        """
        with _celery_eager():
            root = self._save_root(child_mode="celery_calcmodel_chain_3", units_csv="mid314")

        root_row = self.assert_log_row(root, parent=None, contains="root root-celery_calcmodel_chain_3")
        middle = LogCeleryMiddleSavedCalc.objects.get(name="mid314")
        mid_row = self.assert_log_row(middle, parent=root_row, contains="celery middle mid314")
        inner = LogInnerSavedCalc.objects.get(name="inner-from-mid314")
        self.assert_log_row(inner, parent=mid_row, contains="inner inner-from-mid314")
        self.assert_total_rows(3)

    def test_15_104_pep649_forward_annotated_decorated_calculate_logs_under_its_record(self) -> None:
        """
        Scenario 15.104: A @lex_shared_task calculate() carrying PEP 649 forward-reference annotations dispatches and logs cleanly.
        Given: a CalculationModel calculate() method annotated with an unimported return type and
               wrapped in @lex_shared_task.
        When:  the model is saved with is_calculated=IN_PROGRESS under eager Celery.
        Then:  no NameError or Celery TypeError occurs, and its CalculationLog line is stored on its node.
        """
        ns: dict[str, object] = {"lex_shared_task": lex_shared_task, "__name__": __name__}
        prefix = "" if sys.version_info >= (3, 14) else "from __future__ import annotations\n"
        code_obj = compile(
            prefix
            + "@lex_shared_task(name='test_15t.pep649_annotated_calc.calculate')\n"
            + "def _pep649_calc(self) -> UnimportedCalcOutcome:\n"
            + "    from lex.audit_logging.handlers.LexLogger import LexLogger\n"
            + "    LexLogger().add_text(f'pep649 calc {self.name}').log()\n",
            "<pep649_15t>",
            "exec",
            dont_inherit=True,
        )
        exec(code_obj, ns)

        with _celery_eager():
            with pytest.MonkeyPatch.context() as mp:
                mp.setattr(LogCeleryInnerSavedCalc, "calculate", ns["_pep649_calc"])
                rec = LogCeleryInnerSavedCalc(
                    name="annotated-row",
                    is_calculated=LogCeleryInnerSavedCalc.IN_PROGRESS,
                )
                rec.save()

        rec.refresh_from_db()
        self.assertEqual(rec.is_calculated, LogCeleryInnerSavedCalc.SUCCESS)
        self.assert_log_row(rec, parent=None, contains="pep649 calc annotated-row")
