"""PEP 649 deferred-annotation safety in HTMLReport rendering (Python 3.14+).

Intent: ``GET /api/htmlreport/<name>`` calls ``render_html_report``, which
inspects ``report.get_html``'s parameter count so legacy ``get_html(self, user)``
subclasses receive one argument while request-aware ``get_html(self, user, request)``
subclasses receive two. On Python 3.14+, PEP 649 defers unimported annotations
(`HttpRequest`, `AbstractBaseUser`) at class creation without ``__future__``
imports, so bare ``inspect.signature`` raised ``NameError`` and crashed the
report endpoint with HTTP 500. Using ``safe_signature`` keeps both arities
working while letting genuine ``TypeError``s inside ``get_html`` surface.

Cluster 10al — scenarios 10.228–10.230. Type: E (10.230 U).
Covers: lex/process_admin/views/model_relation_views.py (render_html_report, Overview),
lex/utilities/utils/signature_utils.py.
Run: python -m lex pytest lex/test_project/tests/api_layer/test_10al_pep649_html_report_signature.py -v
"""

from __future__ import annotations

import sys
from django.test import SimpleTestCase
from django.urls import reverse
import pytest

from lex.core.models.HTMLReport import HTMLReport
from lex.process_admin.views.model_relation_views import render_html_report
from lex.test_project.tests._e2e_test_case import E2ETestCase

pytestmark = pytest.mark.api_layer


def _make_pep649_report(cls_src: str, cls_name: str):
    ns: dict[str, object] = {"HTMLReport": HTMLReport}
    prefix = "" if sys.version_info >= (3, 14) else "from __future__ import annotations\n"
    code_obj = compile(prefix + cls_src, "<pep649_10al>", "exec", dont_inherit=True)
    exec(code_obj, ns)
    return ns[cls_name]


_TwoArgAnnotatedReport = _make_pep649_report(
    "class _TwoArgAnnotatedReport(HTMLReport):\n"
    "    seen = []\n"
    "    def get_html(self, user: UnimportedUser, request: UnimportedHttpRequest = None) -> UnimportedHtml:\n"
    "        type(self).seen.append((user, request))\n"
    "        return '<p>two-arg-ok</p>'\n",
    "_TwoArgAnnotatedReport",
)

_OneArgAnnotatedReport = _make_pep649_report(
    "class _OneArgAnnotatedReport(HTMLReport):\n"
    "    seen = []\n"
    "    def get_html(self, user: UnimportedUser) -> UnimportedHtml:\n"
    "        type(self).seen.append((user,))\n"
    "        return '<p>one-arg-ok</p>'\n",
    "_OneArgAnnotatedReport",
)

_InternalTypeErrorReport = _make_pep649_report(
    "class _InternalTypeErrorReport(HTMLReport):\n"
    "    def get_html(self, user: UnimportedUser) -> UnimportedHtml:\n"
    "        raise TypeError('bug inside report body')\n",
    "_InternalTypeErrorReport",
)


class TestCluster10al_PEP649HtmlReportEndpoint(E2ETestCase):
    """Cluster 10al: /api/htmlreport/<name> with PEP 649 forward-annotated HTMLReport classes."""

    e2e_models: list = []

    def setUp(self) -> None:
        super().setUp()
        _TwoArgAnnotatedReport.seen.clear()
        _OneArgAnnotatedReport.seen.clear()

    def _register(self, name: str, report_cls) -> str:
        from lex.process_admin.settings import processAdminSite

        processAdminSite.html_reports[name] = report_cls
        self.addCleanup(processAdminSite.html_reports.pop, name, None)
        return reverse("process_admin_rest_api:htmlreports", kwargs={"report_name": name})

    def test_10_228_two_arg_pep649_report_receives_user_and_request_via_endpoint(self) -> None:
        """
        Scenario 10.228: HTMLReport declaring (self, user, request) with PEP 649 forward refs receives request.
        Given: a registered HTMLReport whose get_html annotates user/request/return with unimported types.
        When:  an authenticated caller GETs /api/htmlreport/pep649_two_arg.
        Then:  the endpoint answers 200 (never 500 NameError) and passes both user and request.
        """
        url = self._register("pep649_two_arg", _TwoArgAnnotatedReport)
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), "<p>two-arg-ok</p>")
        self.assertEqual(len(_TwoArgAnnotatedReport.seen), 1)
        seen_user, seen_request = _TwoArgAnnotatedReport.seen[0]
        self.assertEqual(seen_user, self.user)
        self.assertIsNotNone(seen_request)

    def test_10_229_one_arg_pep649_report_receives_only_user_via_endpoint(self) -> None:
        """
        Scenario 10.229: HTMLReport declaring (self, user) with PEP 649 forward refs receives only user.
        Given: a registered HTMLReport whose single-arg get_html carries unimported annotations.
        When:  an authenticated caller GETs /api/htmlreport/pep649_one_arg.
        Then:  the endpoint answers 200 and calls get_html(user) without passing request.
        """
        url = self._register("pep649_one_arg", _OneArgAnnotatedReport)
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), "<p>one-arg-ok</p>")
        self.assertEqual(_OneArgAnnotatedReport.seen, [(self.user,)])


class TestCluster10al_InternalReportTypeError(SimpleTestCase):
    """Cluster 10al: genuine TypeErrors inside get_html are never swallowed."""

    def test_10_230_type_error_raised_inside_pep649_report_propagates(self) -> None:
        """
        Scenario 10.230: A TypeError raised inside get_html propagates out of render_html_report.
        Given: an HTMLReport with PEP 649 forward annotations whose body raises TypeError.
        When:  render_html_report invokes it.
        Then:  the internal TypeError propagates intact rather than being mistaken for an arity error.
        """
        with self.assertRaisesMessage(TypeError, "bug inside report body"):
            render_html_report(_InternalTypeErrorReport(), "u1", "req1")
