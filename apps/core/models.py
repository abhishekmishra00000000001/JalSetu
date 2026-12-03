"""Core irrigation scheme models."""
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


def coordinate_validators(minimum: int, maximum: int) -> list:
    """Return validators for a geographic coordinate."""
    return [MinValueValidator(minimum), MaxValueValidator(maximum)]


class District(models.Model):
    """An Odisha district containing lift irrigation schemes."""

    name = models.CharField(max_length=120)
    code = models.CharField(max_length=12, unique=True)
    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        validators=coordinate_validators(-90, 90),
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        validators=coordinate_validators(-180, 180),
    )

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"


class Scheme(models.Model):
    """A lift irrigation scheme managed within a district."""

    class SourceType(models.TextChoices):
        RIVER = "river", "River"
        CANAL = "canal", "Canal"
        RESERVOIR = "reservoir", "Reservoir"

    class Language(models.TextChoices):
        ENGLISH = "en", "English"
        ODIA = "or", "Odia"

    name = models.CharField(max_length=160)
    district = models.ForeignKey(
        District,
        on_delete=models.CASCADE,
        related_name="schemes",
    )
    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        validators=coordinate_validators(-90, 90),
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        validators=coordinate_validators(-180, 180),
    )
    command_area_ha = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    source_type = models.CharField(
        max_length=12,
        choices=SourceType.choices,
        default=SourceType.CANAL,
    )
    operator_name = models.CharField(max_length=120, blank=True)
    operator_phone = models.CharField(max_length=20, blank=True)
    preferred_language = models.CharField(
        max_length=2,
        choices=Language.choices,
        default=Language.ENGLISH,
    )

    class Meta:
        ordering = ["name"]
        indexes = [
            models.Index(
                fields=["district", "name"],
                name="core_scheme_district_name_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.district.name})"

class Pump(models.Model):
    """A pump installed within an irrigation scheme."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        MAINTENANCE = "maintenance", "Under maintenance"
        INACTIVE = "inactive", "Inactive"

    scheme = models.ForeignKey(
        Scheme,
        on_delete=models.CASCADE,
        related_name="pumps",
    )
    name = models.CharField(max_length=120)
    rated_power_kw = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    rated_discharge_m3h = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    rated_head_m = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    install_year = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1900)],
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.ACTIVE,
    )

    class Meta:
        ordering = ["name"]
        indexes = [
            models.Index(
                fields=["scheme", "name"],
                name="core_pump_scheme_name_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.scheme.name})"
