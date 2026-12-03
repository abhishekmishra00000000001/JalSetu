"""Daily weather records for irrigation schemes."""
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class WeatherDaily(models.Model):
    """Observed or forecast weather for one scheme and date."""

    scheme = models.ForeignKey(
        "core.Scheme",
        on_delete=models.CASCADE,
        related_name="daily_weather",
    )
    date = models.DateField()
    rainfall_mm = models.DecimalField(
        max_digits=7, decimal_places=2, validators=[MinValueValidator(0)],
    )
    min_temperature_c = models.DecimalField(max_digits=5, decimal_places=2)
    max_temperature_c = models.DecimalField(max_digits=5, decimal_places=2)
    solar_radiation_mj_m2 = models.DecimalField(
        max_digits=6, decimal_places=2, validators=[MinValueValidator(0)],
    )
    wind_speed_m_s = models.DecimalField(
        max_digits=6, decimal_places=2, validators=[MinValueValidator(0)],
    )
    relative_humidity_pct = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    et0_mm = models.DecimalField(
        max_digits=6, decimal_places=2, validators=[MinValueValidator(0)],
    )
    is_forecast = models.BooleanField(default=False)

    class Meta:
        indexes = [
            models.Index(fields=["scheme", "date"], name="weather_scheme_date_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["scheme", "date", "is_forecast"],
                name="weather_scheme_date_kind_uniq",
            ),
        ]

    def __str__(self) -> str:
        kind = "forecast" if self.is_forecast else "observed"
        return f"{self.scheme.name} on {self.date} ({kind})"
