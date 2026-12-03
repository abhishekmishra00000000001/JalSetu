"""Audit input models for irrigation operations."""
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class PumpLog(models.Model):
    """An operator-submitted estimate of a pump's daily operation."""

    class Source(models.TextChoices):
        MANUAL = "manual", "Manual"
        SMS = "sms", "SMS"
        WHATSAPP = "whatsapp", "WhatsApp"

    pump = models.ForeignKey(
        "core.Pump",
        on_delete=models.CASCADE,
        related_name="logs",
    )
    date = models.DateField()
    run_hours = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    energy_kwh = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    canal_level_m = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    source = models.CharField(
        max_length=12,
        choices=Source.choices,
        default=Source.MANUAL,
    )
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "pump__name"]
        indexes = [
            models.Index(
                fields=["pump", "date"],
                name="audit_pumplog_pump_date_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.pump.name} log — {self.date}"


class WaterBalance(models.Model):
    """Estimated water volumes and delivery efficiency for a scheme period."""

    scheme = models.ForeignKey(
        "core.Scheme",
        on_delete=models.CASCADE,
        related_name="water_balances",
    )
    period_start = models.DateField()
    period_end = models.DateField()
    pumped_m3 = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    crop_need_m3 = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    effective_rain_m3 = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    delivered_est_m3 = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    efficiency_pct = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    deficit_m3 = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )

    class Meta:
        indexes = [
            models.Index(
                fields=["scheme", "period_start"],
                name="audit_wb_scheme_start_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(period_end__gte=models.F("period_start")),
                name="audit_wb_period_order",
            ),
            models.UniqueConstraint(
                fields=["scheme", "period_start", "period_end"],
                name="audit_wb_scheme_period_uniq",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.scheme.name} water balance ({self.period_start} to {self.period_end})"

class Alert(models.Model):
    """An unresolved or resolved audit finding for a scheme or pump."""

    class AlertType(models.TextChoices):
        LEAKAGE = "leakage", "Possible leakage"
        OVERDRAW = "overdraw", "Overdraw"
        TAIL_END_DEFICIT = "tail_end_deficit", "Tail-end deficit"
        PUMP_ANOMALY = "pump_anomaly", "Pump anomaly"
        MISSING_LOG = "missing_log", "Missing log"

    class Severity(models.TextChoices):
        INFO = "info", "Info"
        WARNING = "warning", "Warning"
        CRITICAL = "critical", "Critical"

    scheme = models.ForeignKey(
        "core.Scheme",
        on_delete=models.CASCADE,
        related_name="alerts",
        null=True,
        blank=True,
    )
    pump = models.ForeignKey(
        "core.Pump",
        on_delete=models.CASCADE,
        related_name="alerts",
        null=True,
        blank=True,
    )
    type = models.CharField(max_length=20, choices=AlertType.choices)
    severity = models.CharField(max_length=10, choices=Severity.choices)
    message = models.TextField()
    suggested_action = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["resolved", "severity", "created_at"],
                name="audit_alert_open_idx",
            ),
            models.Index(
                fields=["scheme", "created_at"],
                name="audit_alert_scheme_time_idx",
            ),
            models.Index(
                fields=["pump", "created_at"],
                name="audit_alert_pump_time_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(scheme__isnull=False) | models.Q(pump__isnull=False),
                name="audit_alert_has_target",
            ),
        ]

    def clean(self):
        """Require an alert target and keep pump and scheme consistent."""
        super().clean()
        errors = {}
        if not self.scheme_id and not self.pump_id:
            errors["scheme"] = "An alert must reference a scheme or a pump."
        if self.scheme_id and self.pump_id and self.pump.scheme_id != self.scheme_id:
            errors["pump"] = "Pump must belong to the selected scheme."
        if errors:
            raise ValidationError(errors)

    def __str__(self) -> str:
        target = self.pump.name if self.pump_id else self.scheme.name
        return f"{self.get_type_display()} — {target}"
