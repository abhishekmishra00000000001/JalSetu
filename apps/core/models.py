"""Core irrigation scheme models."""
from django.conf import settings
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

class CropSeason(models.Model):
    """A crop grown in a scheme during an irrigation season."""

    class Season(models.TextChoices):
        KHARIF = "kharif", "Kharif"
        RABI = "rabi", "Rabi"
        SUMMER = "summer", "Summer"

    scheme = models.ForeignKey(
        Scheme,
        on_delete=models.CASCADE,
        related_name="crop_seasons",
    )
    crop = models.CharField(max_length=80)
    area_ha = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    sowing_date = models.DateField()
    season = models.CharField(max_length=8, choices=Season.choices)

    class Meta:
        ordering = ["scheme__name", "sowing_date"]
        indexes = [
            models.Index(
                fields=["scheme", "sowing_date"],
                name="core_crop_season_sowing_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.crop} ({self.get_season_display()}) — {self.scheme.name}"


class CropCoefficient(models.Model):
    """FAO-56 crop coefficient for a crop growth stage."""

    class Stage(models.TextChoices):
        INITIAL = "initial", "Initial"
        DEVELOPMENT = "development", "Development"
        MID_SEASON = "mid_season", "Mid-season"
        LATE_SEASON = "late_season", "Late-season"

    crop = models.CharField(max_length=80)
    stage = models.CharField(max_length=16, choices=Stage.choices)
    kc = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        validators=[MinValueValidator(0.01), MaxValueValidator(5)],
    )
    stage_days = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1)],
    )

    class Meta:
        ordering = ["crop", "stage"]
        constraints = [
            models.UniqueConstraint(
                fields=["crop", "stage"],
                name="core_cropcoef_crop_stage_uniq",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.crop} — {self.get_stage_display()} (Kc {self.kc})"


class Tariff(models.Model):
    """Electricity tariff with peak and off-peak rates."""

    name = models.CharField(max_length=120)
    valid_from = models.DateField()
    valid_to = models.DateField()
    peak_start = models.TimeField()
    peak_end = models.TimeField()
    peak_rate = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    offpeak_rate = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )

    class Meta:
        ordering = ["-valid_from", "name"]
        indexes = [
            models.Index(
                fields=["valid_from", "valid_to"],
                name="core_tariff_validity_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(valid_to__gte=models.F("valid_from")),
                name="core_tariff_validity_order",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.valid_from} to {self.valid_to})"


class OperatorAssignment(models.Model):
    """Grant an operator access to submit readings for one scheme."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="irrigation_assignments",
    )
    scheme = models.ForeignKey(
        Scheme,
        on_delete=models.CASCADE,
        related_name="operator_assignments",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["scheme__name", "user__username"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "scheme"],
                name="core_operator_scheme_uniq",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user} — {self.scheme.name}"
