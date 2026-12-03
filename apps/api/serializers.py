"""JSON representations for API resources."""
from rest_framework import serializers

from apps.scheduler.models import Schedule


class ScheduleSerializer(serializers.ModelSerializer):
    """Expose saved schedule rows with a readable pump name."""

    pump_name = serializers.CharField(source="pump.name", read_only=True)

    class Meta:
        model = Schedule
        fields = (
            "id",
            "scheme",
            "pump",
            "pump_name",
            "date",
            "start_time",
            "end_time",
            "planned_volume_m3",
            "planned_cost",
            "status",
            "reason",
        )
