"""Admin configuration for core irrigation models."""
from django.contrib import admin

from .models import District, Scheme


@admin.register(District)
class DistrictAdmin(admin.ModelAdmin):
    """Admin options for districts."""

    list_display = ("name", "code", "latitude", "longitude")
    search_fields = ("name", "code")
    ordering = ("name",)


@admin.register(Scheme)
class SchemeAdmin(admin.ModelAdmin):
    """Admin options for irrigation schemes."""

    list_display = (
        "name",
        "district",
        "source_type",
        "command_area_ha",
        "preferred_language",
    )
    list_filter = ("district", "source_type", "preferred_language")
    search_fields = ("name", "district__name", "operator_name")
    list_select_related = ("district",)
    ordering = ("name",)
