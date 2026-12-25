from __future__ import annotations

import builtins
import os
from dataclasses import dataclass
from typing import FrozenSet, Optional

from rest_framework_api_key.models import APIKey
from rest_framework_api_key.permissions import HasAPIKey as _HasAPIKey
from rest_framework_api_key.permissions import KeyParser

DEFAULT_API_KEY_SCOPES: FrozenSet[str] = frozenset(
    {"create", "read", "edit", "delete", "list", "export"}
)
API_KEY_QUERY_PARAM = "api_key"
_make_sentinel = getattr(builtins, "sentinel", None)
_UNSET = _make_sentinel("_UNSET") if _make_sentinel is not None else object()


class _EmptyGroups:
    def values_list(self, *args, **kwargs):
        return []


class TechnicalAPIKeyUser:
    def __init__(self, api_key_name: str):
        self.username = api_key_name
        self.email = ""
        self.first_name = ""
        self.last_name = ""
        self.is_authenticated = True
        self.is_superuser = False
        self.is_anonymous = False
        self.groups = _EmptyGroups()

    def __str__(self) -> str:
        return self.username


@dataclass(frozen=True)
class APIKeyRequestIdentity:
    api_key_name: str
    user: TechnicalAPIKeyUser
    email: str = ""
    scopes: FrozenSet[str] = DEFAULT_API_KEY_SCOPES


def _get_request_holder(request):
    return getattr(request, "_request", request)


def get_raw_api_key(request) -> Optional[str]:
    """Return the raw API key a request carries, or ``None``.

    Looked up in order: the ``Api-Key`` header (``API_KEY_CUSTOM_HEADER``),
    ``Authorization: Api-Key <key>``, then the ``api_key`` query parameter for
    callers that can only be configured with a URL. A header always wins.
    """
    holder = _get_request_holder(request)
    raw_key = KeyParser().get(holder)
    if raw_key:
        return raw_key

    auth_header = holder.META.get("HTTP_AUTHORIZATION", "")
    prefix = "Api-Key "
    if auth_header.startswith(prefix):
        candidate = auth_header[len(prefix) :].strip()
        return candidate or None

    query_key = (holder.GET.get(API_KEY_QUERY_PARAM) or "").strip()
    return query_key or None


class LexKeyParser(KeyParser):
    """``KeyParser`` that finds the key wherever :func:`get_raw_api_key` does."""

    def get(self, request) -> Optional[str]:
        return get_raw_api_key(request)


class HasAPIKey(_HasAPIKey):
    """``HasAPIKey`` that also accepts the key from ``Authorization`` or ``?api_key=``."""

    key_parser = LexKeyParser()


def get_api_key_request_identity(request) -> Optional[APIKeyRequestIdentity]:
    holder = _get_request_holder(request)
    cached_identity = getattr(holder, "_lex_api_key_identity", _UNSET)
    if cached_identity is not _UNSET:
        return cached_identity

    identity = None
    try:
        raw_key = get_raw_api_key(holder)
        if raw_key:
            api_key = APIKey.objects.get_from_key(raw_key)
            api_key_name = str(api_key).strip() or "Technical User"
            identity = APIKeyRequestIdentity(
                api_key_name=api_key_name,
                user=TechnicalAPIKeyUser(api_key_name),
            )
    except Exception:
        identity = None

    setattr(holder, "_lex_api_key_identity", identity)
    return identity


def is_api_key_request(request) -> bool:
    return get_api_key_request_identity(request) is not None


def is_instance_api_key_request(request) -> bool:
    raw_key = get_raw_api_key(request)
    expected_key = os.getenv("LEX_API_KEY")
    return bool(raw_key and expected_key and raw_key == expected_key)
