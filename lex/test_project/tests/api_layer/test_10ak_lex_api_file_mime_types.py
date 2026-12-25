"""LexAPI outbound email attachment MIME resolution for filesystem paths (Python 3.13+).

Intent: ``LexAPI.build_attachments_from_paths`` turns local files into JSON
email attachments for ``/api/send_email/``. Python's URI-based
``mimetypes.guess_type`` treats ``#`` and ``?`` as URL fragments/queries,
misclassifying valid local filenames such as ``Q4#final.pdf`` or
``export?rev=2.csv`` as ``application/octet-stream`` (and soft-deprecating
filesystem paths in Python 3.13). Adopting Python 3.13's
``mimetypes.guess_file_type`` (with a suffix-preserving 3.12 fallback) keeps
attachment ``content_type`` accurate for any local path or ``PathLike``.

Cluster 10ak — scenarios 10.225–10.227. Type: U.
Covers: lex/api/views/lex_api/LexAPI.py.
Run: python -m lex pytest lex/test_project/tests/api_layer/test_10ak_lex_api_file_mime_types.py -v
"""

from __future__ import annotations

import base64
import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from django.test import SimpleTestCase

from lex.api.views.lex_api import LexAPI

pytestmark = pytest.mark.api_layer


class TestCluster10ak_LexAPIFileMimeTypes(SimpleTestCase):
    """Cluster 10ak: filesystem-safe MIME detection in LexAPI attachments."""

    def test_10_225_filenames_with_hash_or_question_mark_keep_real_mime_type(self) -> None:
        """
        Scenario 10.225: Local attachment filenames containing '#' or '?' retain their MIME types.
        Given: local files named ``Q4#final.pdf`` and ``report?rev=2.csv`` on disk.
        When:  LexAPI.build_attachments_from_paths([pdf_path, csv_path]) is called.
        Then:  ``Q4#final.pdf`` resolves to ``application/pdf`` and ``report?rev=2.csv`` resolves
               to a CSV MIME type (never stripped into ``application/octet-stream``).
        """
        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = os.path.join(tmp, "Q4#final.pdf")
            csv_path = os.path.join(tmp, "report?rev=2.csv")
            with open(pdf_path, "wb") as fh:
                fh.write(b"%PDF-1.7\n")
            with open(csv_path, "wb") as fh:
                fh.write(b"col1,col2\n1,2\n")

            attachments = LexAPI.build_attachments_from_paths([pdf_path, csv_path])

        self.assertEqual(attachments[0]["name"], "Q4#final.pdf")
        self.assertEqual(
            attachments[0]["content_type"],
            "application/pdf",
            msg="A '#' in a local PDF filename must not truncate the '.pdf' extension during MIME lookup.",
        )
        self.assertEqual(base64.b64decode(attachments[0]["content_base64"]), b"%PDF-1.7\n")

        self.assertEqual(attachments[1]["name"], "report?rev=2.csv")
        self.assertIn(
            attachments[1]["content_type"],
            {"text/csv", "application/vnd.ms-excel"},
            msg="A '?' in a local CSV filename must not strip '.csv' during MIME lookup.",
        )
        self.assertEqual(base64.b64decode(attachments[1]["content_base64"]), b"col1,col2\n1,2\n")

    def test_10_226_pathlike_inputs_deliver_cleanly_through_send_email(self) -> None:
        """
        Scenario 10.226: build_attachments_from_paths accepts pathlib.Path objects and posts via send_email.
        Given: a ``pathlib.Path`` pointing to a local ``summary.json`` file.
        When:  build_attachments_from_paths([Path(...)]) is passed into LexAPI.send_email(...).
        Then:  the outbound POST JSON carries basename ``summary.json``, ``application/json``,
               and exact base64 content.
        """
        with tempfile.TemporaryDirectory() as tmp:
            json_path = Path(tmp) / "summary.json"
            json_path.write_bytes(b'{"ok": true}')

            attachments = LexAPI.build_attachments_from_paths([json_path])

        self.assertEqual(len(attachments), 1)
        self.assertEqual(attachments[0]["name"], "summary.json")
        self.assertEqual(attachments[0]["content_type"], "application/json")

        fake_resp = MagicMock(status_code=200)
        fake_resp.json.return_value = {"status": "sent"}
        env = {
            "DEPLOYMENT_ENVIRONMENT": "production",
            "DOMAIN_BASE": "lex.example.com",
            "LEX_API_KEY": "secret-key",
        }
        with patch.dict(os.environ, env, clear=False), patch(
            "lex.api.views.lex_api.LexAPI.requests.post", return_value=fake_resp
        ) as mock_post:
            res = LexAPI.send_email("Quarterly report", ["u@example.com"], "Attached", attachments=attachments)

        self.assertEqual(res, {"status": "sent"})
        sent_json = mock_post.call_args.kwargs["json"]
        self.assertEqual(sent_json["attachments"], attachments)

    def test_10_227_extensionless_special_filenames_fall_back_to_octet_stream(self) -> None:
        """
        Scenario 10.227: Extensionless filenames with '#' or '?' fall back to application/octet-stream.
        Given: extensionless files ``raw#dump`` and ``payload?bin`` on disk.
        When:  LexAPI.build_attachments_from_paths processes them.
        Then:  both fall back to ``application/octet-stream`` with exact basenames and bytes preserved.
        """
        with tempfile.TemporaryDirectory() as tmp:
            first = Path(tmp) / "raw#dump"
            second = Path(tmp) / "payload?bin"
            first.write_bytes(b"\x00\x01\x02")
            second.write_bytes(b"\x03\x04\x05")

            attachments = LexAPI.build_attachments_from_paths([first, second])

        self.assertEqual(attachments[0]["name"], "raw#dump")
        self.assertEqual(attachments[0]["content_type"], "application/octet-stream")
        self.assertEqual(base64.b64decode(attachments[0]["content_base64"]), b"\x00\x01\x02")

        self.assertEqual(attachments[1]["name"], "payload?bin")
        self.assertEqual(attachments[1]["content_type"], "application/octet-stream")
        self.assertEqual(base64.b64decode(attachments[1]["content_base64"]), b"\x03\x04\x05")
