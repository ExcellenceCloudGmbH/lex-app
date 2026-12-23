"""What the write tests of cluster 2o share."""

from __future__ import annotations

import os
from unittest import mock

from lex.audit_logging.models.AuditLog import AuditLog
from lex.audit_logging.models.AuditLogStatus import AuditLogStatus
from lex.test_project.tests._e2e_test_case import E2ETestCase


class WriteCase(E2ETestCase):
    """Secure defaults and an empty audit trail."""

    e2e_framework_models = [AuditLog, AuditLogStatus]

    def setUp(self):
        super().setUp()
        clean = {k: v for k, v in os.environ.items()
                 if not k.startswith(("LEX_SEC_", "LEX_LEGACY_SECURITY", "LEX_API_TRACEBACKS"))}
        env = mock.patch.dict(os.environ, clean, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.start_over()

    def start_over(self):
        """Forget what the test's own preparation left behind."""
        AuditLogStatus.objects.all().delete()
        AuditLog.objects.all().delete()

    def post(self, model, run="run-1", **values):
        return self.client.post(self.url_create(model, run), values, format="json")

    def patch(self, record, run="run-1", **values):
        return self.client.patch(self.url_detail(record._meta.model_name, record.pk, run), values, format="json")

    def remove(self, record, run="run-1"):
        return self.client.delete(self.url_detail(record._meta.model_name, record.pk, run))
