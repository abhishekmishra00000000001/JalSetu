"""Pump schedule models."""
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models


class Schedule(models.Model):
    """A proposed or completed irrigation run for a pump."""

    class Status(models.TextChoices):
        PROPOSED = "proposed", "Proposed"
        SENT = "sent", "Sent"
        ACKNOWLEDGED = "acknowledged", "Acknowledged"
        DONE = "done", "Done"

    scheme = models.ForeignKey(
        "core.Scheme",
        on_delete=models.CASCADE,
        related_name="schedules",
    )
    pump = models.ForeignKey(
        "core.Pump",
        on_delete=models.CASCADE,
        related_name="schedules",
    )
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    planned_volume_m3 = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    planned_cost = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PROPOSED,
    )
    reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["date", "start_time", "pump__name"]
        indexes = [
            models.Index(
                fields=["scheme", "date"],
                name="sched_scheme_date_idx",
            ),
            models.Index(
                fields=["pump", "date"],
                name="sched_pump_date_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_time__gt=models.F("start_time")),
                name="sched_end_after_start",
            ),
        ]

    def clean(self):
        """Ensure schedule time and pump ownership are consistent."""
        super().clean()
        errors = {}
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            errors["end_time"] = "End time must be after start time."
        if self.scheme_id and self.pump_id and self.pump.scheme_id != self.scheme_id:
            errors["pump"] = "Pump must belong to the selected scheme."
        if errors:
            raise ValidationError(errors)

    def __str__(self) -> str:
        return f"{self.pump.name} — {self.date} {self.start_time:%H:%M}-{self.end_time:%H:%M}"


class ScheduleRun(models.Model):
    """Saved optimizer summary for one scheme and schedule horizon."""

    scheme = models.ForeignKey(
        "core.Scheme",
        on_delete=models.CASCADE,
        related_name="schedule_runs",
    )
    period_start = models.DateField()
    period_end = models.DateField()
    optimized_cost = models.DecimalField(max_digits=14, decimal_places=2)
    baseline_cost = models.DecimalField(max_digits=14, decimal_places=2)
    savings_pct = models.DecimalField(max_digits=7, decimal_places=2)
    unmet_volume_m3 = models.DecimalField(max_digits=14, decimal_places=2)
    created_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["scheme", "period_start", "period_end"],
                name="sched_run_scheme_period_uniq",
            ),
            models.CheckConstraint(
                condition=models.Q(period_end__gte=models.F("period_start")),
                name="sched_run_period_order",
            ),
        ]
        indexes = [
            models.Index(fields=["scheme", "period_start"], name="sched_run_scheme_start_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.scheme.name} optimizer run ({self.period_start} to {self.period_end})"
