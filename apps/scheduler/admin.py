"""Admin configuration for proposed pump schedules."""
from django.contrib import admin

from .models import Schedule, ScheduleRun


@admin.register(Schedule)
class ScheduleAdmin(admin.ModelAdmin):
    """Admin options for pump schedules."""

    list_display = (
        "date",
        "start_time",
        "end_time",
        "scheme",
        "pump",
        "planned_volume_m3",
        "planned_cost",
        "status",
    )
    list_filter = ("status", "scheme__district", "date")
    search_fields = ("scheme__name", "scheme__district__name", "pump__name")
    list_select_related = ("scheme", "pump", "scheme__district")
    date_hierarchy = "date"
    ordering = ("date", "start_time", "pump__name")


@admin.register(ScheduleRun)
class ScheduleRunAdmin(admin.ModelAdmin):
    list_display = (
        "scheme",
        "period_start",
        "period_end",
        "optimized_cost",
        "baseline_cost",
        "savings_pct",
        "unmet_volume_m3",
    )
    list_filter = ("scheme__district", "period_start")
    search_fields = ("scheme__name", "scheme__district__name")
    list_select_related = ("scheme", "scheme__district")
