"""Crop water demand calculations."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from apps.core.models import CropCoefficient, CropSeason
from apps.data_ingest.models import WeatherDaily

from .config import (
    DEFAULT_CONVEYANCE_EFFICIENCY,
    EFFECTIVE_RAINFALL_FACTOR,
    EFFECTIVE_RAINFALL_THRESHOLD_MM,
)


class CropDemandError(ValueError):
    """Raised when the available crop or weather data is insufficient."""


@dataclass(frozen=True)
class DailyCropDemand:
    """Calculated crop demand for one crop season and weather date."""

    crop: str
    date: date
    growth_stage: str
    kc: Decimal
    etc_mm: Decimal
    effective_rain_mm: Decimal
    net_irrigation_mm: Decimal
    net_volume_m3: Decimal
    gross_volume_m3: Decimal


STAGE_ORDER = (
    CropCoefficient.Stage.INITIAL,
    CropCoefficient.Stage.DEVELOPMENT,
    CropCoefficient.Stage.MID_SEASON,
    CropCoefficient.Stage.LATE_SEASON,
)
ZERO = Decimal("0")


def _coefficient_for_day(crop_season: CropSeason, target_date: date) -> CropCoefficient:
    """Find the crop growth-stage coefficient for a date."""
    days_since_sowing = (target_date - crop_season.sowing_date).days
    if days_since_sowing < 0:
        raise CropDemandError("Weather date cannot be before the crop sowing date.")

    coefficients = {
        item.stage: item
        for item in CropCoefficient.objects.filter(
            crop__iexact=crop_season.crop.strip()
        )
    }
    missing_stages = [stage for stage in STAGE_ORDER if stage not in coefficients]
    if missing_stages:
        raise CropDemandError(
            f"Missing crop coefficients for {crop_season.crop}: "
            + ", ".join(missing_stages)
        )

    elapsed_days = 0
    for stage in STAGE_ORDER:
        coefficient = coefficients[stage]
        if coefficient.stage_days < 1:
            raise CropDemandError(f"Stage duration must be positive for {stage}.")
        elapsed_days += coefficient.stage_days
        if days_since_sowing < elapsed_days:
            return coefficient

    return coefficients[CropCoefficient.Stage.LATE_SEASON]


def calculate_daily_demand(
    crop_season: CropSeason,
    weather: WeatherDaily,
    *,
    efficiency: Decimal = DEFAULT_CONVEYANCE_EFFICIENCY,
) -> DailyCropDemand:
    """Calculate net and gross daily irrigation demand for one crop season."""
    efficiency = Decimal(str(efficiency))
    if efficiency <= ZERO or efficiency > Decimal("1"):
        raise CropDemandError("Conveyance efficiency must be greater than 0 and at most 1.")

    if crop_season.scheme_id != weather.scheme_id:
        raise CropDemandError("Crop season and weather must belong to the same scheme.")

    coefficient = _coefficient_for_day(crop_season, weather.date)
    kc = Decimal(str(coefficient.kc))
    et0_mm = Decimal(str(weather.et0_mm))
    rainfall_mm = Decimal(str(weather.rainfall_mm))
    area_ha = Decimal(str(crop_season.area_ha))
    etc_mm = kc * et0_mm

    rainfall_surplus = max(
        rainfall_mm - EFFECTIVE_RAINFALL_THRESHOLD_MM,
        ZERO,
    )
    effective_rain_mm = min(
        rainfall_surplus * EFFECTIVE_RAINFALL_FACTOR,
        etc_mm,
    )
    net_irrigation_mm = max(etc_mm - effective_rain_mm, ZERO)
    net_volume_m3 = net_irrigation_mm * area_ha * Decimal("10")
    gross_volume_m3 = net_volume_m3 / efficiency

    return DailyCropDemand(
        crop=crop_season.crop,
        date=weather.date,
        growth_stage=coefficient.stage,
        kc=kc,
        etc_mm=etc_mm,
        effective_rain_mm=effective_rain_mm,
        net_irrigation_mm=net_irrigation_mm,
        net_volume_m3=net_volume_m3,
        gross_volume_m3=gross_volume_m3,
    )
