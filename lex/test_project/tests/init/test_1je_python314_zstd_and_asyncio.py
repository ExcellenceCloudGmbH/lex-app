"""Python 3.14 support — stdlib compression.zstd token cookies, policy-free asyncio guard, and PEP 649 config/workflow/proxy introspection.

Intent: Adopt Python 3.14's built-in standard-library and language capabilities
while keeping Python 3.12 and 3.13 identical:
  1. Large Keycloak OIDC access tokens whose ``zlib`` cookies still exceed the
     4096-byte browser ceiling automatically escalate to Python 3.14's built-in
     ``compression.zstd`` (PEP 784, ``lexz1.zjwt.`` / ``lexz1.zraw.``) so
     enterprise multi-client sessions fit in cookies without external packages,
     while tokens that already fit under ``zlib`` stay ``lexz1.jwt.``.
  2. Forged, truncated, trailing-byte, and decompression-bomb ``zjwt`` / ``zraw``
     cookies fail closed (`None`) within ``_INFLATED_TOKEN_LIMIT``.
  3. ``lex streamlit`` installs a native stdlib event loop on Python 3.14+
     without triggering ``DeprecationWarning`` from ``DefaultEventLoopPolicy`` or
     ``set_event_loop_policy`` (slated for removal in Python 3.16).
  4. Reflex proxy repair, ``full_migration_workflow``, and ``lex.proxy`` inspect
     callable parameters via ``safe_signature`` without raising ``NameError`` on
     PEP 649 deferred forward annotations.
  5. Packaging metadata and CI workflows declare and test Python 3.12–3.14.

Cluster 1je — scenarios 1.2186–1.2190. Type: U.
Covers: lex/lex_app/reflex/auth.py, lex/lex_app/reflex/config.py,
lex/lex_app/management/commands/full_migration_workflow.py, lex/bin/lex.py,
lex/proxy.py, lex/utilities/utils/signature_utils.py, pyproject.toml,
.github/workflows/scripts_tests.yml, .github/workflows/wheel_migrations.yml.
Run: python -m lex pytest lex/test_project/tests/init/test_1je_python314_zstd_and_asyncio.py -v
"""

from __future__ import annotations

import asyncio
import sys
import tempfile
import tomllib
import unittest
import warnings
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.parse import parse_qsl, quote, urlencode

import pytest
import yaml
from asgiref.sync import async_to_sync
from django.test import SimpleTestCase
from reflex_enterprise.auth import OIDCAuthState
from reflex_enterprise.auth.oidc.state import AccessTokenMetadata

import lex.lex_app.reflex.auth as auth
from lex import proxy as lex_proxy
from lex.bin import lex as lex_cli
from lex.lex_app.management.commands import full_migration_workflow as fmw_cmd
from lex.lex_app.reflex import config as reflex_config
from lex.test_project.tests.init.test_1as_reflex_token_cookie_compression import (
    ACCESS_COOKIE,
    LIMIT,
    _access_token,
    _b64url,
    _cookie_value,
    _keycloak_access_token,
    _provider,
    _stored_by,
)

pytestmark = pytest.mark.init

REPO_ROOT = Path(__file__).resolve().parents[4]


def _make_pep649_callable(fn_src: str, fn_name: str):
    """Compile a function carrying unresolved annotations under PEP 649 (3.14+) or future annotations (<3.14)."""
    ns: dict[str, object] = {}
    prefix = "" if sys.version_info >= (3, 14) else "from __future__ import annotations\n"
    code_obj = compile(prefix + fn_src, "<pep649_1je>", "exec", dont_inherit=True)
    exec(code_obj, ns)
    return ns[fn_name]


class TestCluster1je_Python314ZstdAndAsyncio(SimpleTestCase):
    """Cluster 1je: Python 3.14 zstd cookie compression, asyncio guard, and PEP 649 startup helpers."""

    def test_1_2186_enterprise_token_overflowing_zlib_fits_cookie_via_stdlib_zstd(self) -> None:
        """
        Scenario 1.2186: Oversized Keycloak token that overflows 4096B under zlib fits via stdlib zstd on 3.14+.
        Given: a 62-client Keycloak JWT whose zlib cookie (~4254B) exceeds the 4096B browser cap,
               and a 30-client JWT whose zlib cookie (~2725B) already fits.
        When:  both tokens are stored through LexKeycloakAuthState._set_tokens.
        Then:  the 30-client token stays ``lexz1.jwt.`` on every Python version; on Python 3.14+
               the 62-client token upgrades to ``lexz1.zjwt.``, fits <= 4096B, and restores
               byte-for-byte via AccessTokenMetadata.from_cookie_value and new-tab cookies.
        """
        provider = _provider()
        small_token = _keycloak_access_token(30)
        medium_token = _keycloak_access_token(62)

        zlib_only_value = urlencode(
            {**dict(parse_qsl(_cookie_value(medium_token))), "access_token": auth._compress_token(medium_token)}
        )
        self.assertGreater(
            auth._cookie_size(ACCESS_COOKIE, zlib_only_value),
            LIMIT,
            msg="Precondition: 62-client token compressed with zlib must exceed the 4096-byte cookie limit.",
        )

        with mock.patch.object(OIDCAuthState, "_set_tokens", mock.AsyncMock()) as set_tokens, \
                mock.patch.object(auth, "_COMPRESSION_REPORTED", set()), \
                mock.patch.object(auth, "_OVERSIZED_REPORTED", set()):
            async_to_sync(provider._set_tokens)(_cookie_value(small_token))
            stored_small = _stored_by(set_tokens)
            self.assertTrue(
                dict(parse_qsl(stored_small))["access_token"].startswith(f"{auth._COMPRESSED_TOKEN_MARK}jwt."),
                msg="Tokens that already fit under zlib must keep lexz1.jwt. for cross-replica compatibility.",
            )

            async_to_sync(provider._set_tokens)(_cookie_value(medium_token))
            stored_medium = _stored_by(set_tokens)

        restored_meta = AccessTokenMetadata.from_cookie_value(stored_medium)
        self.assertIsNotNone(restored_meta)
        self.assertEqual(restored_meta.access_token, medium_token)

        if auth._zstd is not None:
            self.assertTrue(
                dict(parse_qsl(stored_medium))["access_token"].startswith(f"{auth._COMPRESSED_TOKEN_MARK}zjwt."),
                msg="On Python 3.14+, stdlib compression.zstd must take over when zlib exceeds 4096 bytes.",
            )
            self.assertLessEqual(
                auth._cookie_size(ACCESS_COOKIE, stored_medium),
                LIMIT,
                msg="62-client enterprise token compressed with zstd must fit within the 4096-byte browser cap.",
            )
            new_tab = _provider(f'{ACCESS_COOKIE}="{stored_medium}"')
            self.assertEqual(_access_token(new_tab), medium_token)
        else:
            self.assertIsNone(auth._compress_token_zstd(medium_token))

    def test_1_2187_zstd_token_cookies_roundtrip_opaque_and_reject_forged_or_bomb_streams(self) -> None:
        """
        Scenario 1.2187: zstd cookie decompression restores opaque tokens and rejects forged/bomb frames.
        Given: valid ``zraw`` opaque payloads alongside corrupt, truncated, trailing-garbage, non-UTF8,
               and >256 KiB decompression-bomb ``zjwt`` / ``zraw`` cookies.
        When:  AccessTokenMetadata.from_cookie_value parses each cookie.
        Then:  valid ``zraw`` restores exact text on 3.14+ (None when zstd absent), and every forged
               or oversized stream returns None without raising or unbounded allocation.
        """
        mark = auth._COMPRESSED_TOKEN_MARK
        if auth._zstd is None:
            self.assertIsNone(
                AccessTokenMetadata.from_cookie_value(f"access_token={mark}zraw.AAAA&expires_at=1790000300.5")
            )
            return

        opaque = "opaque-session:" + ("role=portfolio-controller;" * 180)
        zraw_stored = auth._compress_token_zstd(opaque)
        self.assertIsNotNone(zraw_stored)
        self.assertTrue(zraw_stored.startswith(f"{mark}zraw."))
        opaque_cookie = f"access_token={quote(zraw_stored)}&expires_at=1790000300.5"
        self.assertEqual(AccessTokenMetadata.from_cookie_value(opaque_cookie).access_token, opaque)

        valid_frame = auth._zstd.compress(b'{"sub":"u1"}', level=3)
        bomb_frame = auth._zstd.compress(b"A" * (auth._INFLATED_TOKEN_LIMIT + 64), level=3)
        forged_cases = {
            "corrupt zstd": f"{mark}zraw.{_b64url(b'not-a-zstd-frame')}",
            "truncated zstd": f"{mark}zraw.{_b64url(valid_frame[:-4])}",
            "trailing garbage": f"{mark}zraw.{_b64url(valid_frame + b'EXTRA')}",
            "bomb over cap": f"{mark}zraw.{_b64url(bomb_frame)}",
            "invalid utf8": f"{mark}zraw.{_b64url(auth._zstd.compress(bytes([0xff, 0xfe, 0x00])))}",
            "malformed zjwt parts": f"{mark}zjwt.onlytwo",
        }
        for label, bad_token in forged_cases.items():
            with self.subTest(label=label):
                cookie = f"access_token={quote(bad_token)}&expires_at=1790000300.5"
                self.assertIsNone(
                    AccessTokenMetadata.from_cookie_value(cookie),
                    msg=f"Forged zstd cookie ({label}) must fail closed as None.",
                )

    def test_1_2188_streamlit_cli_uvloop_guard_emits_zero_asyncio_deprecation_warnings(self) -> None:
        """
        Scenario 1.2188: ``lex streamlit`` event-loop setup emits no Python 3.14+ asyncio DeprecationWarnings.
        Given: DeprecationWarning promoted to errors, a stubbed streamlit CLI main and uvicorn.Server.
        When:  ``lex streamlit`` runs through Click's CliRunner.
        Then:  it completes cleanly with zero DeprecationWarnings on Python 3.12–3.15+.
        """
        from click.testing import CliRunner

        fake_server = mock.MagicMock()
        async def _noop_serve():
            return None
        fake_server.serve.side_effect = _noop_serve

        fake_st_cli = SimpleNamespace(main=lambda *_a, **_kw: None)
        runner = CliRunner()
        with warnings.catch_warnings():
            warnings.simplefilter("error", DeprecationWarning)
            with mock.patch.dict(sys.modules, {"streamlit.web.cli": fake_st_cli}), \
                    mock.patch.object(lex_cli.uvicorn, "Config", return_value=mock.MagicMock()), \
                    mock.patch.object(lex_cli.uvicorn, "Server", return_value=fake_server):
                result = runner.invoke(lex_cli.lex, ["streamlit", "run", "app.py"])

        self.assertEqual(
            result.exit_code,
            0,
            msg=f"lex streamlit failed or raised DeprecationWarning: {result.output!r} / {result.exception!r}",
        )

    def test_1_2189_reflex_config_migration_command_and_proxy_handle_pep649_forward_annotations(self) -> None:
        """
        Scenario 1.2189: Reflex proxy repair, full_migration_workflow, and proxy WS checks survive PEP 649 forward refs.
        Given: callables whose annotations reference unimported symbols (deferred via PEP 649 on 3.14+).
        When:  reflex_config._repair_single_port_proxy(), full_migration_workflow.Command.handle(),
               and lex_proxy._ws_header_kwarg() inspect those callables.
        Then:  none raises NameError and each detects the expected parameter names accurately.
        """
        from reflex_enterprise import proxy as rxe_proxy

        upstream_proxy = _make_pep649_callable(
            "def proxy_middleware(app: UnimportedReflexApp, extra: MissingCfg = None) -> MissingCtx:\n"
            "    return app\n",
            "proxy_middleware",
        )
        with mock.patch.object(rxe_proxy, "proxy_middleware", upstream_proxy):
            reflex_config._repair_single_port_proxy()
            repaired_proxy = rxe_proxy.proxy_middleware
        self.assertTrue(getattr(repaired_proxy, "lex_mounts_on_backend", False))

        recorded_opts: list[object] = []
        wf_cls = _make_pep649_callable(
            "class WorkflowOptions:\n"
            "    def __init__(self, *, database_deployment_target: MissingTarget | None = None, **kw: MissingKw):\n"
            "        self.database_deployment_target = database_deployment_target\n"
            "        self.kw = kw\n",
            "WorkflowOptions",
        )
        with tempfile.TemporaryDirectory() as tmp:
            cmd = fmw_cmd.Command()
            with mock.patch.object(fmw_cmd, "WorkflowOptions", wf_cls), \
                    mock.patch.object(fmw_cmd, "run_full_migration_workflow", side_effect=recorded_opts.append):
                cmd.handle(
                    project_root=tmp,
                    db_name="db_lex_test",
                    v1_source=None,
                    migration_timestamp="20261225",
                    chunk_size=100,
                    dry_run_backfill=True,
                    enable_sanitization=False,
                    backfill_only=False,
                    pre_clean_jsons=False,
                    rollback_on_failure=False,
                    rollback_only=False,
                    rollback_state_file=None,
                    skip_auditlog_backfill=False,
                    database_deployment_target="local",
                )
        self.assertEqual(len(recorded_opts), 1)
        self.assertEqual(recorded_opts[0].database_deployment_target, "local")

        ws_fn = _make_pep649_callable(
            "def ws_connect(uri: MissingURI, *, additional_headers: MissingHeaders = None) -> MissingConn:\n"
            "    return None\n",
            "ws_connect",
        )
        with mock.patch.object(lex_proxy, "ws_connect", ws_fn):
            self.assertEqual(lex_proxy._ws_header_kwarg(), "additional_headers")

    def test_1_2190_packaging_and_ci_workflows_declare_python_314(self) -> None:
        """
        Scenario 1.2190: Packaging metadata and CI workflows include Python 3.12, 3.13, and 3.14.
        Given: pyproject.toml, .github/workflows/scripts_tests.yml, and .github/workflows/wheel_migrations.yml.
        When:  their metadata and job matrices are parsed.
        Then:  Python 3.12, 3.13, and 3.14 are all present in requires-python, classifiers, and CI matrices.
        """
        from packaging.specifiers import SpecifierSet

        pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        project = pyproject["project"]
        spec = SpecifierSet(project["requires-python"])
        for ver in ("3.12.0", "3.13.0", "3.14.0"):
            self.assertIn(ver, spec, msg=f"Python {ver} must satisfy requires-python.")

        classifiers = set(project.get("classifiers", []))
        for ver in ("3.12", "3.13", "3.14"):
            self.assertIn(f"Programming Language :: Python :: {ver}", classifiers)

        for wf_name, job_name in (
            ("scripts_tests.yml", "pytest"),
            ("wheel_migrations.yml", "wheel-migrations"),
        ):
            wf = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / wf_name).read_text(encoding="utf-8"))
            versions = [str(v) for v in wf["jobs"][job_name]["strategy"]["matrix"]["python-version"]]
            for ver in ("3.12", "3.13", "3.14"):
                self.assertIn(ver, versions, msg=f"{wf_name} must test Python {ver}.")
