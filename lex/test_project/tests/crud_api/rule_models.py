"""Models for the rules of a write that need more than one record: relations, single fields, inheritance."""

from __future__ import annotations

import uuid

from django.db import models
from rest_framework import serializers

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

    @property
    def label(self):
        return f"up to {self.limit}"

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


class RulePaySerializer(serializers.ModelSerializer):
    """Gives most fields another name, and values of the desk beside them."""

    title = serializers.CharField(source="name", required=False)
    wage = serializers.IntegerField(source="salary", required=False)
    band = serializers.CharField(source="get_grade_display", read_only=True)
    desk_key = serializers.PrimaryKeyRelatedField(
        source="desk", queryset=RuleDesk.objects.all(), required=False, allow_null=True)
    desk_number = serializers.IntegerField(source="desk_id", required=False, allow_null=True)
    desk_name = serializers.CharField(source="desk.name", required=False)
    desk_limit = serializers.IntegerField(source="desk.limit", read_only=True)
    desk_label = serializers.CharField(source="desk.label", read_only=True)
    labels = serializers.PrimaryKeyRelatedField(source="tags", many=True, queryset=WriteTag.objects.all(), required=False)
    doubled = serializers.ReadOnlyField(source="double")
    length = serializers.SerializerMethodField()

    class Meta:
        fields = ["id", "title", "wage", "band", "desk_key", "desk_number", "desk_name", "desk_limit", "desk_label",
                  "labels", "doubled", "length"]

    def get_length(self, obj):
        return len(obj.name)


@_open
class RulePay(LexModel):
    """``salary`` and ``grade`` may be neither read nor changed, ``tags`` be read only."""

    name = models.CharField(max_length=50)
    salary = models.IntegerField(default=0)
    grade = models.CharField(max_length=5, default="a", choices=[("a", "Grade one"), ("b", "Grade two")])
    desk = models.ForeignKey(RuleDesk, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    tags = models.ManyToManyField(WriteTag, blank=True, related_name="+")

    api_serializers = {"default": RulePaySerializer}

    class Meta:
        app_label = "lex_app"

    @property
    def double(self):
        return f"{self.name} {self.name}"

    @property
    def band(self):
        return self.get_grade_display()

    def permission_read(self, uc):
        return PermissionResult.allow_all_except(set() if uc.is_superuser else {"salary", "grade"}, "rule tests")

    def permission_edit(self, uc):
        return PermissionResult.allow_all_except({"salary", "grade", "tags"}, "rule tests")


@_open
class RuleCode(LexModel):
    """Its key is a number that people give; only ``text`` may be changed, and nobody may add one."""

    code = models.IntegerField(primary_key=True)
    text = models.CharField(max_length=20, blank=True, default="")

    class Meta:
        app_label = "lex_app"

    def permission_create(self, uc):
        return False

    def permission_edit(self, uc):
        return PermissionResult.allow_fields({"text"}, "rule tests")


@_open
class RuleSubCode(RuleCode):
    size = models.IntegerField(default=0)

    class Meta:
        app_label = "lex_app"

    def permission_edit(self, uc):
        return PermissionResult.allow_all("rule tests")


@_open
class RuleTicket(LexModel):
    """A uuid for a key, and everything may be changed."""

    number = models.UUIDField(primary_key=True, default=uuid.uuid4)
    text = models.CharField(max_length=20, blank=True, default="")

    class Meta:
        app_label = "lex_app"


@_open
class RuleNumbered(LexModel):
    """Its key is called ``id``, and people give it."""

    id = models.IntegerField(primary_key=True)
    text = models.CharField(max_length=20, blank=True, default="")

    class Meta:
        app_label = "lex_app"


RULE_MODELS = [
    WriteTag, RuleDesk, RuleLink, RuleAsset, RuleHouse, RuleNote, RuleVan, RulePlace, RuleVisit, RuleShop,
    RulePay, RuleCode, RuleSubCode, RuleTicket,
    RuleNumbered]
