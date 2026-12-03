"""Admin configuration for proposed pump schedules."""
from django.contrib import admin

from .models import Schedule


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
