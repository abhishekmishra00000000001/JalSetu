"""Admin configuration for core irrigation models."""
from django.contrib import admin

from .models import District, Pump, Scheme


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


@admin.register(Pump)
class PumpAdmin(admin.ModelAdmin):
    """Admin options for pumps."""

    list_display = (
        "name",
        "scheme",
        "rated_power_kw",
        "rated_discharge_m3h",
        "rated_head_m",
        "install_year",
        "status",
    )
    list_filter = ("status", "scheme__district")
    search_fields = ("name", "scheme__name", "scheme__district__name")
    list_select_related = ("scheme", "scheme__district")
    ordering = ("scheme__name", "name")
