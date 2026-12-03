"""JSON representations for the JalSetu API."""
from decimal import Decimal

from rest_framework import serializers

from apps.audit.models import Alert, PumpLog, WaterBalance
from apps.core.models import District, Scheme
from apps.scheduler.models import Schedule


class DistrictSerializer(serializers.ModelSerializer):
    """Expose districts with their scheme count."""

    scheme_count = serializers.IntegerField(source="schemes.count", read_only=True)

    class Meta:
        model = District
        fields = ("id", "name", "code", "latitude", "longitude", "scheme_count")


class SchemeSerializer(serializers.ModelSerializer):
    """Expose scheme metadata and its related district name."""

    district_name = serializers.CharField(source="district.name", read_only=True)
    pump_count = serializers.SerializerMethodField()
    command_area_ha = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )

    class Meta:
        model = Scheme
        fields = (
            "id",
            "name",
            "district",
            "district_name",
            "latitude",
            "longitude",
            "command_area_ha",
            "source_type",
            "operator_name",
            "preferred_language",
            "pump_count",
        )

    def get_pump_count(self, instance):
        return instance.pumps.count()


class ScheduleSerializer(serializers.ModelSerializer):
    """Expose saved schedule rows with a readable pump name."""

    pump_name = serializers.CharField(source="pump.name", read_only=True)
    planned_volume_m3 = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0"),
    )
    planned_cost = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0"),
    )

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


class WaterBalanceSerializer(serializers.ModelSerializer):
    """Serialize an estimated water balance."""

    scheme_name = serializers.CharField(source="scheme.name", read_only=True)
    pumped_m3 = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0"))
    crop_need_m3 = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0"))
    effective_rain_m3 = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0"))
    delivered_est_m3 = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0"))
    efficiency_pct = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=Decimal("0"), max_value=Decimal("100"))
    deficit_m3 = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0"))

    class Meta:
        model = WaterBalance
        fields = (
            "id",
            "scheme",
            "scheme_name",
            "period_start",
            "period_end",
            "pumped_m3",
            "crop_need_m3",
            "effective_rain_m3",
            "delivered_est_m3",
            "efficiency_pct",
            "deficit_m3",
        )


class AlertSerializer(serializers.ModelSerializer):
    """Serialize audit alerts, including the suggested follow-up."""

    scheme_name = serializers.CharField(source="scheme.name", read_only=True, allow_null=True)
    pump_name = serializers.CharField(source="pump.name", read_only=True, allow_null=True)

    class Meta:
        model = Alert
        fields = (
            "id",
            "scheme",
            "scheme_name",
            "pump",
            "pump_name",
            "type",
            "severity",
            "message",
            "suggested_action",
            "created_at",
            "resolved",
        )

        read_only_fields = fields


class PumpLogSerializer(serializers.ModelSerializer):
    """Accept operator readings without allowing callers to change ownership."""

    scheme_id = serializers.IntegerField(source="pump.scheme_id", read_only=True)
    pump_name = serializers.CharField(source="pump.name", read_only=True)
    run_hours = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=Decimal("0"))
    energy_kwh = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0"))
    canal_level_m = serializers.DecimalField(
        max_digits=7,
        decimal_places=2,
        min_value=Decimal("0"),
        allow_null=True,
        required=False,
    )

    class Meta:
        model = PumpLog
        fields = (
            "id",
            "pump",
            "pump_name",
            "scheme_id",
            "date",
            "run_hours",
            "energy_kwh",
            "canal_level_m",
            "source",
            "submitted_at",
        )
        read_only_fields = ("id", "scheme_id", "pump_name", "submitted_at")
