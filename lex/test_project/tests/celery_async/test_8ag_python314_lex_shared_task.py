"""Python 3.14+ @lex_shared_task Celery header and PEP 649 compatibility.

Intent: ``@lex_shared_task`` wraps calculation methods so workers receive
``context`` and ``model_context`` keyword arguments injected by
``CalculationModel.dispatch_calculation_task``, pop them to establish logging
and execution contexts, and invoke the user's method with its real arguments.
On Python 3.14+, Celery 5.6's ``_getfullargspec`` switched from
``inspect.getfullargspec`` to ``inspect.signature`` (which follows
``__wrapped__``), causing Celery's ``check_arguments`` (`__header__`) to reject
``context`` and ``model_context`` with ``TypeError`` before the wrapper ran.

Cluster 8ag — scenarios 8.209–8.211. Type: U.
Covers: lex/lex_app/celery_tasks.py (lex_shared_task).
Run: python -m lex pytest lex/test_project/tests/celery_async/test_8ag_python314_lex_shared_task.py -v
"""

from __future__ import annotations

import sys
from unittest import mock

import pytest
from django.test import SimpleTestCase

from lex.core.models.CalculationModel import CalculationCancelled
from lex.lex_app.celery_tasks import lex_shared_task
from lex.test_project.tests.celery_async.test_8h_eager_end_to_end import _celery_eager

pytestmark = pytest.mark.celery_async


class _SampleWorkerTarget:
    def __init__(self, factor: int) -> None:
        self.factor = factor

    @lex_shared_task(name="lex.test_8ag.compute_factor")
    def compute(self, base: int) -> int:
        return self.factor * base


def _build_pep649_decorated_class():
    ns = {"lex_shared_task": lex_shared_task, "__name__": __name__}
    prefix = "" if sys.version_info >= (3, 14) else "from __future__ import annotations\n"
    code_obj = compile(
        prefix
        + "class _AnnotatedTarget:\n"
        + "    @lex_shared_task(name='lex.test_8ag.annotated_compute')\n"
        + "    def compute(self, amount: UnimportedDecimal) -> UnimportedOutcome:\n"
        + "        return amount + 10\n",
        "<pep649_8ag>",
        "exec",
        dont_inherit=True,
    )
    exec(code_obj, ns)
    cls = ns["_AnnotatedTarget"]
    cls.__module__ = __name__
    return cls


_AnnotatedTarget = _build_pep649_decorated_class()
_AnnotatedWorkerTarget = _AnnotatedTarget


class TestCluster08ag_Python314LexSharedTask(SimpleTestCase):
    """Cluster 8ag: @lex_shared_task Celery header compatibility and PEP 649 annotations."""

    def test_08_209_lex_shared_task_delay_accepts_and_strips_context_and_model_context(self) -> None:
        """
        Scenario 8.209: @lex_shared_task.delay accepts context and model_context kwargs on Python 3.14+, including across PromiseProxy finalization.
        Given: a class method decorated with @lex_shared_task (both on the active app and on an
               unfinalized Celery app where shared_task returns a PromiseProxy before finalize()).
        When:  target.compute.delay(7, context={...}, model_context=None) is dispatched.
        Then:  Celery's apply_async accepts the call after finalization, wrapper pops context and
               model_context (even when None), and the task returns (result, (target, 7)).
        """
        target = _SampleWorkerTarget(6)
        with _celery_eager(), mock.patch("lex.core.cancellation.cluster_cancel_index.is_cancelled", return_value=False):
            async_res = target.compute.delay(
                7,
                context={"calculation_id": "calc-8ag-209", "audit_id": None},
                model_context=None,
            )
            value, call_args = async_res.get()

        self.assertEqual(value, 42)
        self.assertEqual(call_args[1], 7)

        # Also pin decoration BEFORE Celery finalization (the PromiseProxy path when models import early),
        # isolated in a fresh subprocess so the runner's own lex_app Celery app stays untouched.
        import os
        import subprocess
        from pathlib import Path

        probe = (
            "import os, django\n"
            "os.environ['DJANGO_SETTINGS_MODULE'] = 'lex.lex_app.settings'\n"
            "django.setup()\n"
            "from celery import Celery\n"
            "from lex.lex_app.celery_tasks import lex_shared_task\n"
            "app = Celery('pre_finalize_probe')\n"
            "app.set_default()\n"
            "assert not app.finalized\n"
            "class Box:\n"
            "    @lex_shared_task(name='lex.test_8ag.pre_finalize')\n"
            "    def run_calc(self, n):\n"
            "        return n * 3\n"
            "app.conf.task_serializer = 'pickle'\n"
            "app.conf.accept_content = ['pickle', 'json']\n"
            "app.conf.result_serializer = 'pickle'\n"
            "app.conf.task_always_eager = True\n"
            "app.conf.task_eager_propagates = True\n"
            "app.finalize()\n"
            "val, _ = Box().run_calc.delay(9, context={}, model_context=None).get()\n"
            "assert val == 27, val\n"
        )
        env = dict(os.environ)
        repo_root = str(Path(__file__).resolve().parents[4])
        env["PYTHONPATH"] = repo_root + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
        subprocess.run([sys.executable, "-c", probe], env=env, check=True)

    def test_08_210_lex_shared_task_supports_pep649_forward_annotations_and_rejects_bad_user_kwargs(self) -> None:
        """
        Scenario 8.210: @lex_shared_task works with PEP 649 unimported annotations and rejects invalid user kwargs.
        Given: a @lex_shared_task method whose parameter/return annotations name unimported types.
        When:  invoked synchronously, via .delay(..., context=...), and with an unknown keyword argument.
        Then:  sync and Celery eager calls succeed without NameError, while an unknown user kwarg
               still raises TypeError from the underlying method.
        """
        target = _AnnotatedWorkerTarget()
        sync_val, _ = target.compute(15)
        self.assertEqual(sync_val, 25)

        with _celery_eager(), mock.patch("lex.core.cancellation.cluster_cancel_index.is_cancelled", return_value=False):
            eager_val, _ = target.compute.delay(
                30,
                context={"calculation_id": "calc-8ag-210"},
            ).get()
        self.assertEqual(eager_val, 40)

        with self.assertRaises(TypeError):
            target.compute(15, bogus_user_kwarg="nope")

    def test_08_211_lex_shared_task_cooperative_cancellation_aborts_before_body_runs(self) -> None:
        """
        Scenario 8.211: Dispatched @lex_shared_task honours cluster_cancel_index cooperative cancellation.
        Given: cluster_cancel_index.is_cancelled("calc-cancelled") returning True.
        When:  target.compute.delay(5, context={"calculation_id": "calc-cancelled"}) runs on a worker.
        Then:  CalculationCancelled is raised before the method body executes.
        """
        target = _SampleWorkerTarget(9)
        with _celery_eager(), mock.patch(
            "lex.core.cancellation.cluster_cancel_index.is_cancelled",
            return_value=True,
        ):
            with self.assertRaises(CalculationCancelled):
                target.compute.delay(5, context={"calculation_id": "calc-cancelled"})
