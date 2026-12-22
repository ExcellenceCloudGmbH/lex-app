"""Models for the rules of a write that need more than one record: relations, single fields, inheritance."""

from __future__ import annotations

from django.db import models

from lex.core.models.LexModel import LexModel, PermissionResult

from .write_models import WriteTag, _open


@_open
class RuleDesk(LexModel):
    """``limit`` may be neither read nor changed, ``tags`` be read only. ``hidden...`` is read by superusers only."""

    name = models.CharField(max_length=50)
    limit = models.IntegerField(default=0)
    team = models.CharField(max_length=20, blank=True, default="")
    tags = models.ManyToManyField(WriteTag, blank=True, related_name="+")

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:
        return f"{self.name}, limit {self.limit}"

    def permission_read(self, uc):
        if self.name.startswith("hidden") and not uc.is_superuser:
            return PermissionResult.deny("hidden")
        return PermissionResult.allow_all_except({"limit"}, "rule tests")

    def permission_edit(self, uc):
        return PermissionResult.allow_all_except({"limit", "tags"}, "rule tests")

    def pre_validation(self) -> None:
        if self.team == "explodes":
            raise ValueError(f"{self} is over the top")


@_open
class RuleLink(LexModel):
    """Points at desks, by foreign key and by a many-to-many field."""

    desk = models.ForeignKey(RuleDesk, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    desks = models.ManyToManyField(RuleDesk, blank=True, related_name="+")

    class Meta:
        app_label = "lex_app"


@_open
class RuleAsset(LexModel):
    title = models.CharField(max_length=50)

    class Meta:
        app_label = "lex_app"


@_open
class RuleHouse(RuleAsset):
    """An asset whose title is not to be changed, and which is not to be deleted."""

    rooms = models.IntegerField(default=0)

    class Meta:
        app_label = "lex_app"

    def permission_edit(self, uc):
        return PermissionResult.allow_fields({"rooms"}, "rule tests")

    def permission_delete(self, uc):
        return False


@_open
class RuleNote(LexModel):
    """``can_read`` shows nothing of a ``hidden...`` note, and no ``limit`` of any other; ``permission_read`` allows both."""

    name = models.CharField(max_length=50)
    limit = models.IntegerField(default=0)
    next = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="+")

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:
        return f"Note<{self.name}>"

    def can_read(self, request):
        if self.name == "hidden, raises":
            raise ValueError("no answer")
        return set() if self.name.startswith("hidden") else super().can_read(request) - {"limit"}

    def permission_edit(self, uc):
        return PermissionResult.allow_all_except({"limit"}, "rule tests")


@_open
class RuleVan(RuleAsset):
    """An asset that only superusers read when its title begins with ``hidden``."""

    plate = models.CharField(max_length=20, blank=True, default="")

    class Meta:
        app_label = "lex_app"

    def permission_read(self, uc):
        if self.title.startswith("hidden") and not uc.is_superuser:
            return PermissionResult.deny("hidden")
        return PermissionResult.allow_all("rule tests")


class RulePlace(LexModel):
    """Every decision is left to the grants."""

    name = models.CharField(max_length=50)
    code = models.CharField(max_length=10, unique=True, null=True, blank=True)

    class Meta:
        app_label = "lex_app"

    def __str__(self) -> str:
        return f"Place<{self.name}>"


@_open
class RuleVisit(LexModel):
    note = models.CharField(max_length=50, blank=True, default="")
    place = models.ForeignKey(RulePlace, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    coded = models.ForeignKey(
        RulePlace, to_field="code", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    places = models.ManyToManyField(RulePlace, blank=True, related_name="+")
    asset = models.ForeignKey(RuleAsset, null=True, blank=True, on_delete=models.CASCADE, related_name="+")

    class Meta:
        app_label = "lex_app"


@_open
class RuleShop(RulePlace):
    """A place with a rule of its own: a closed shop is not read."""

    closed = models.BooleanField(default=False)

    class Meta:
        app_label = "lex_app"

    def permission_read(self, uc):
        return PermissionResult.deny("closed") if self.closed else PermissionResult.allow_all("rule tests")


RULE_MODELS = [
    WriteTag, RuleDesk, RuleLink, RuleAsset, RuleHouse, RuleNote, RuleVan, RulePlace, RuleVisit, RuleShop]
