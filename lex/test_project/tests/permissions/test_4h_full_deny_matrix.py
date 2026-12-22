"""
Cluster 4h: Full deny matrix — explicit ``permission_export`` deny
at the API endpoint.

Closes the last reachable gap in the Cluster-4 deny matrix. The
existing coverage already pins:

* read deny — 4.8 (Keycloak no-scope unit), 4.13 (per-row filter
  backend), 4.16 (pk_only respects denies), 4.18 (deny-all profile).
* edit deny — 4.4 (PATCH-restricted-field, BUG-010), 4.8b (Keycloak
  no-scope unit), 4.8c (edit scope ≠ read scope), 4.24 (mixin
  ``run_validation`` raises ``PermissionDenied``).
* create deny — 4.6 (non-admin POST 403, BUG-008), 4.26 (mixin
  ``permission_create`` raises ``PermissionDenied``).
* delete deny — 4.5 (non-admin DELETE 401/403).
* export deny (per-field) — 13.4 (uniform mask), 13.12 (per-row
  heterogeneous mask).
* export deny (Keycloak no-scope, unit) — 4.8b.
* unauthenticated export — 13.11.
* list deny (navigation pruning) — 10.14.

This file pins what the **export endpoint** does when a model
returns :meth:`PermissionResult.deny` from ``permission_export``
for the calling user. An export contains the records and fields the
user may both read and export (docs/access-and-dashboards/permissions.md,
"What an Export Contains"), so there is nothing to export: 404, and no
value in the answer. Until BUG-062 the sheet carried the rows with
``{id, created_by, edited_by}`` and the other cells blank;
``LEX_SEC_READ_SURFACES=false`` keeps that.

Scenario numbering: 4.40.
"""

from __future__ import annotations

import os
import unittest
from io import BytesIO
from unittest.mock import patch

import pandas as pd
from lex.test_project.tests._e2e_test_case import E2ETestCase

from .models import ALL_MODELS, EXPORT_DENIED, ExportDeniedItem

import pytest

pytestmark = pytest.mark.permissions


def _read_xlsx_response(resp) -> pd.DataFrame:
    """Collect a ``FileResponse`` into a DataFrame.

    Mirrors the reader in cluster 13's tests — ``ModelExportView.post``
    writes ``index=True`` so column 0 is the numeric index.
    """
    buf = BytesIO(b"".join(resp.streaming_content))
    buf.seek(0)
    return pd.read_excel(buf, index_col=0)


class TestCluster04h_ExportFullDeny(E2ETestCase):
    """``permission_export`` returns full deny: no record of the model may leave in an export."""

    e2e_models = ALL_MODELS

    # -- 4.40 ----------------------------------------------------------
    def test_4_40_export_full_deny_exports_nothing(self) -> None:
        """
        Scenario 4.40: ``permission_export`` denies every record.
        Given: two records the user may read but not export
        When: the table is exported, and once more with LEX_SEC_READ_SURFACES off
        Then: there is nothing to export; with the switch off the rows come with no value of theirs
        """
        ExportDeniedItem.objects.create(name="row-a", payload="secret-a")
        ExportDeniedItem.objects.create(name="row-b", payload="secret-b")

        resp = self.client.post(self.url_export(EXPORT_DENIED), data={}, format="json")
        self.assertEqual(resp.status_code, 404)
        self.assertNotIn(b"secret", resp.content)

        with patch.dict(os.environ, {"LEX_SEC_READ_SURFACES": "false"}):
            resp = self.client.post(self.url_export(EXPORT_DENIED), data={}, format="json")
        self.assertEqual(resp.status_code, 200)
        df = _read_xlsx_response(resp)
        self.assertEqual(len(df), 2)
        self.assertTrue(df[["name", "payload"]].isna().all().all())


if __name__ == "__main__":  # pragma: no cover
    unittest.main()

