"""Audit input models for irrigation operations."""
from django.core.validators import MinValueValidator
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
