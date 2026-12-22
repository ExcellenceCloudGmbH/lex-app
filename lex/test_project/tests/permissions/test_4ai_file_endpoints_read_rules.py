"""Every endpoint that hands out a file asks whether the caller may read it.

Intent: "file download applies read permission" (docs/reference/Environment
Variables.md, READ_SURFACES). Four endpoints give a file away: the download, and
for SharePoint a download, a share link and a preview link. Each answers "not
found" for a record the caller may not read, a field the record hides, a field
that is no file and a record that doesn't exist, before SharePoint is asked.
Cluster 4ai — scenarios 4.280–4.282. Type: E.
Covers: lex/api/views/file_operations/FileDownload.py, and in lex/api/views/sharepoint/
SharePointFileDownload.py, SharePointShareLink.py and SharePointPreview.py.
Run: python -m lex pytest lex/test_project/tests/permissions/test_4ai_file_endpoints_read_rules.py -v
"""

from __future__ import annotations

import os
from unittest import mock

import pytest
from django.core.files.base import ContentFile
from django.urls import reverse

from lex.test_project.tests._e2e_test_case import E2ETestCase, _MockContainer

from .models import PARTLY_SECRET_DOCUMENT, SECRET_DOCUMENT, PartlySecretDocument, SecretDocument

pytestmark = pytest.mark.permissions

ENDPOINTS = ("file-download", "sharepoint-file-download", "sharepoint-file-share-link", "sharepoint-file-preview-link")


class TestCluster04ai_FileEndpointsReadRules(E2ETestCase):
    """Cluster 4ai: the same rule on the four endpoints that give a file away."""

    e2e_models = [SecretDocument, PartlySecretDocument]

    def setUp(self):
        super().setUp()
        self._env()
        self.sharepoint = mock.MagicMock()
        answer = self.sharepoint.return_value.ctx.web.get_file_by_server_relative_path.return_value
        answer.get.return_value.execute_query.return_value.unique_id = "unique"
        for view in ("SharePointShareLink", "SharePointPreview"):
            module = f"lex.api.views.sharepoint.{view}"
            for name, new in (("SharePointContext", self.sharepoint), ("get_server_relative_path", mock.MagicMock())):
                patcher = mock.patch(f"{module}.{name}", new)
                patcher.start()
                self.addCleanup(patcher.stop)

    def _env(self, **extra):
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("LEX_SEC_", "LEX_LEGACY_SECURITY"))}
        patcher = mock.patch.dict(os.environ, {**clean, **extra}, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _document(self, model, **values):
        document = model.objects.create(name="document", **values)
        document.attachment.save("document.txt", ContentFile(b"bytes"))
        self.addCleanup(document.attachment.delete, save=False)
        return document

    def _get(self, endpoint, model_name, **params):
        url = reverse(f"process_admin_rest_api:{endpoint}", kwargs={"model_container": _MockContainer(model_name)})
        return self.client.get(url, params).status_code

    # -- 4.280 ---------------------------------------------------------
    def test_4_280_a_file_the_caller_may_not_read(self):
        """
        Scenario 4.280: hidden records and a hidden file field
        Given: a record that may not be read, one that hides its file, and one that can_read hides
        When: each endpoint is asked for the file
        Then: all answer 404, and SharePoint is never asked
        """
        documents = (
            (SECRET_DOCUMENT, self._document(SecretDocument, is_secret=True)),
            (PARTLY_SECRET_DOCUMENT, self._document(PartlySecretDocument, state="sealed")),
            (PARTLY_SECRET_DOCUMENT, self._document(PartlySecretDocument, state="gone")),
        )
        for endpoint in ENDPOINTS:
            for name, document in documents:
                with self.subTest(endpoint=endpoint, model=name, state=getattr(document, "state", "secret")):
                    self.assertEqual(self._get(endpoint, name, pk=document.pk, field="attachment"), 404)
        self.sharepoint.assert_not_called()

    # -- 4.281 ---------------------------------------------------------
    def test_4_281_what_is_no_file(self):
        """
        Scenario 4.281: a request that names no file
        Given: a readable record
        When: each endpoint is asked without parameters, for a field that is no file, and for a missing record
        Then: they answer 400, 404 and 404
        """
        document = self._document(PartlySecretDocument)
        for endpoint in ENDPOINTS:
            with self.subTest(endpoint=endpoint):
                self.assertEqual(self._get(endpoint, PARTLY_SECRET_DOCUMENT), 400)
                self.assertEqual(self._get(endpoint, PARTLY_SECRET_DOCUMENT, pk=document.pk, field="name"), 404)
                self.assertEqual(self._get(endpoint, PARTLY_SECRET_DOCUMENT, pk=10**6, field="attachment"), 404)

    # -- 4.282 ---------------------------------------------------------
    def test_4_282_a_readable_file(self):
        """
        Scenario 4.282: a file the caller may read, and the switch
        Given: a readable record, and one that may not be read
        When: each endpoint is asked for the first, and with LEX_SEC_READ_SURFACES off for the second
        Then: all answer 200
        """
        shown = self._document(PartlySecretDocument)
        hidden = self._document(SecretDocument, is_secret=True)
        for endpoint in ENDPOINTS:
            with self.subTest(endpoint=endpoint):
                self.assertEqual(self._get(endpoint, PARTLY_SECRET_DOCUMENT, pk=shown.pk, field="attachment"), 200)
        self._env(LEX_SEC_READ_SURFACES="false")
        for endpoint in ENDPOINTS:
            with self.subTest(endpoint=endpoint, switch="off"):
                self.assertEqual(self._get(endpoint, SECRET_DOCUMENT, pk=hidden.pk, field="attachment"), 200)
