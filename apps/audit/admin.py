"""Admin configuration for audit input records."""
from django.contrib import admin

from .models import PumpLog, WaterBalance


@admin.register(PumpLog)
class PumpLogAdmin(admin.ModelAdmin):
    """Admin options for pump operation logs."""

    list_display = (
        "pump",
        "date",
        "run_hours",
        "energy_kwh",
        "canal_level_m",
        "source",
        "submitted_at",
    )
    list_filter = ("source", "pump__scheme__district")
    search_fields = ("pump__name", "pump__scheme__name", "pump__scheme__district__name")
    list_select_related = ("pump", "pump__scheme", "pump__scheme__district")
    date_hierarchy = "date"
    ordering = ("-date", "pump__name")


@admin.register(WaterBalance)
class WaterBalanceAdmin(admin.ModelAdmin):
    """Admin options for scheme water balances."""

    list_display = (
        "scheme",
        "period_start",
        "period_end",
        "pumped_m3",
        "crop_need_m3",
        "efficiency_pct",
        "deficit_m3",
    )
    list_filter = ("scheme__district", "period_start")
    search_fields = ("scheme__name", "scheme__district__name")
    list_select_related = ("scheme", "scheme__district")
    date_hierarchy = "period_start"
    ordering = ("-period_start", "scheme__name")
