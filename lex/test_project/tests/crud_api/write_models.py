"""A related record for the write tests, and a model decorator that opens every permission."""

from __future__ import annotations

from django.db import models

from lex.core.models.LexModel import LexModel, PermissionResult


def _open(cls):
    """Everybody may do everything, except where the model says otherwise itself."""
    allow = PermissionResult.allow_all("write tests")
    for name, rule in {
        "permission_read": lambda self, uc: allow,
        "permission_edit": lambda self, uc: allow,
        "permission_create": lambda self, uc: True,
        "permission_delete": lambda self, uc: True,
        "permission_list": lambda self, uc: True,
    }.items():
        if name not in cls.__dict__:
            setattr(cls, name, rule)
    return cls


@_open
class WriteTag(LexModel):
    label = models.CharField(max_length=50)

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:
        return self.label
