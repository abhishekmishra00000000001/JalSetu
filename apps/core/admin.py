"""Admin configuration for core irrigation models."""
from django.contrib import admin

from .models import (
    CropCoefficient,
    CropSeason,
    District,
    OperatorAssignment,
    Pump,
    Scheme,
    Tariff,
)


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


@admin.register(CropSeason)
class CropSeasonAdmin(admin.ModelAdmin):
    """Admin options for seasonal crops."""

    list_display = ("crop", "scheme", "season", "area_ha", "sowing_date")
    list_filter = ("season", "scheme__district")
    search_fields = ("crop", "scheme__name", "scheme__district__name")
    list_select_related = ("scheme", "scheme__district")
    ordering = ("scheme__name", "sowing_date")


@admin.register(CropCoefficient)
class CropCoefficientAdmin(admin.ModelAdmin):
    """Admin options for FAO-56 crop coefficients."""

    list_display = ("crop", "stage", "kc", "stage_days")
    list_filter = ("stage",)
    search_fields = ("crop",)
    ordering = ("crop", "stage")


@admin.register(Tariff)
class TariffAdmin(admin.ModelAdmin):
    """Admin options for electricity tariffs."""

    list_display = (
        "name",
        "valid_from",
        "valid_to",
        "peak_start",
        "peak_end",
        "peak_rate",
        "offpeak_rate",
    )
    search_fields = ("name",)
    ordering = ("-valid_from", "name")


@admin.register(OperatorAssignment)
class OperatorAssignmentAdmin(admin.ModelAdmin):
    list_display = ("user", "scheme", "is_active")
    list_filter = ("is_active", "scheme__district")
    search_fields = ("user__username", "scheme__name", "scheme__district__name")
    list_select_related = ("user", "scheme", "scheme__district")
