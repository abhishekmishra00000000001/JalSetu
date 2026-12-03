"""Cost-aware daily pump scheduling with a fixed-time baseline."""
from copy import copy
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP

import pulp
from django.db import transaction

from apps.core.models import CropSeason, Pump, Tariff
from apps.data_ingest.models import WeatherDaily

from .config import (
    DEFAULT_CONVEYANCE_EFFICIENCY,
    SCHEDULER_HEAVY_RAIN_THRESHOLD_MM,
    SCHEDULER_MAX_HOURS_PER_PUMP_PER_DAY,
    SCHEDULER_OPERATING_END_HOUR,
    SCHEDULER_OPERATING_START_HOUR,
    SCHEDULER_UNMET_DEMAND_PENALTY,
)
from .models import Schedule, ScheduleRun
from .services import CropDemandError, calculate_daily_demand

ZERO = Decimal("0")
CENT = Decimal("0.01")


class ScheduleGenerationError(ValueError):
    """Raised when crop, weather, tariff, or pump inputs cannot form a plan."""


@dataclass(frozen=True)
class ScheduleGenerationResult:
    """Summary and saved rows for one generated schedule horizon."""

    scheme_id: int
    start_date: date
    end_date: date
    schedules: tuple[Schedule, ...]
    optimized_cost: Decimal
    baseline_cost: Decimal
    savings_pct: Decimal
    unmet_volume_m3: Decimal


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _is_peak(slot: time, tariff: Tariff) -> bool:
    if tariff.peak_start <= tariff.peak_end:
        return tariff.peak_start <= slot < tariff.peak_end
    return slot >= tariff.peak_start or slot < tariff.peak_end


def _rate_for_hour(tariff: Tariff, hour: int) -> Decimal:
    slot = time(hour=hour)
    rate = tariff.peak_rate if _is_peak(slot, tariff) else tariff.offpeak_rate
    return Decimal(str(rate))


def _tariff_for_day(day: date) -> Tariff:
    tariff = Tariff.objects.filter(
        valid_from__lte=day,
        valid_to__gte=day,
    ).order_by("-valid_from").first()
    if tariff is None:
        raise ScheduleGenerationError(f"No electricity tariff covers {day}.")
    return tariff


def _demand_for_day(scheme, day: date, weather: WeatherDaily, crop_seasons):
    """Return weather-adjusted demand and a no-rain baseline target."""
    if not crop_seasons:
        raise ScheduleGenerationError(f"No crop seasons are configured for {scheme.name}.")
    adjusted = ZERO
    baseline = ZERO
    dry_weather = copy(weather)
    dry_weather.rainfall_mm = ZERO
    try:
        for crop_season in crop_seasons:
            if crop_season.sowing_date > day:
                continue
            adjusted += calculate_daily_demand(crop_season, weather).gross_volume_m3
            baseline += calculate_daily_demand(crop_season, dry_weather).gross_volume_m3
    except CropDemandError as exc:
        raise ScheduleGenerationError(str(exc)) from exc
    if weather.rainfall_mm >= SCHEDULER_HEAVY_RAIN_THRESHOLD_MM:
        adjusted = ZERO
    return adjusted, baseline


def _baseline_cost(day: date, demand: Decimal, pumps, tariff: Tariff) -> Decimal:
    """Estimate a naive plan starting all pumps at the operating-window start."""
    if demand <= ZERO:
        return ZERO
    total_discharge = sum(
        (Decimal(str(pump.rated_discharge_m3h)) for pump in pumps), ZERO,
    )
    if total_discharge <= ZERO:
        raise ScheduleGenerationError("No active pump discharge capacity is available.")
    run_hours = demand / total_discharge
    max_hours = min(
        SCHEDULER_MAX_HOURS_PER_PUMP_PER_DAY,
        SCHEDULER_OPERATING_END_HOUR - SCHEDULER_OPERATING_START_HOUR,
    )
    run_hours = min(run_hours, Decimal(max_hours))

    cost = ZERO
    peak_hours = [
        hour
        for hour in range(SCHEDULER_OPERATING_START_HOUR, SCHEDULER_OPERATING_END_HOUR)
        if _is_peak(time(hour=hour), tariff)
    ]
    offpeak_hours = [
        hour
        for hour in range(SCHEDULER_OPERATING_START_HOUR, SCHEDULER_OPERATING_END_HOUR)
        if not _is_peak(time(hour=hour), tariff)
    ]
    hour_order = peak_hours + offpeak_hours
    remaining = run_hours
    for hour in hour_order:
        if remaining <= ZERO:
            break
        duration = min(Decimal("1"), remaining)
        cost += sum(
            (
                Decimal(str(pump.rated_power_kw))
                * duration
                * _rate_for_hour(tariff, hour)
                for pump in pumps
            ),
            ZERO,
        )
        remaining -= duration
    if remaining > ZERO:
        raise ScheduleGenerationError(f"Baseline run exceeds daily operating hours on {day}.")
    return cost


def generate_schedule(
    scheme,
    *,
    start_date: date,
    days: int = 7,
    efficiency: Decimal = DEFAULT_CONVEYANCE_EFFICIENCY,
) -> ScheduleGenerationResult:
    """Optimize daily pump runs, compare with baseline, and save proposed rows."""
    if days < 1 or days > 30:
        raise ScheduleGenerationError("days must be between 1 and 30.")
    if not 0 < Decimal(str(efficiency)) <= 1:
        raise ScheduleGenerationError("efficiency must be greater than 0 and at most 1.")
    if not 0 <= SCHEDULER_OPERATING_START_HOUR < SCHEDULER_OPERATING_END_HOUR <= 24:
        raise ScheduleGenerationError("Configured pump operating hours are invalid.")
    if SCHEDULER_MAX_HOURS_PER_PUMP_PER_DAY > (
        SCHEDULER_OPERATING_END_HOUR - SCHEDULER_OPERATING_START_HOUR
    ):
        raise ScheduleGenerationError("Maximum pump hours exceed the operating window.")

    end_date = start_date + timedelta(days=days - 1)
    day_list = [start_date + timedelta(days=index) for index in range(days)]
    pumps = list(
        Pump.objects.filter(scheme=scheme, status=Pump.Status.ACTIVE).order_by("id")
    )
    if not pumps:
        raise ScheduleGenerationError(f"No active pumps are configured for {scheme.name}.")

    weather_by_date = {
        row.date: row
        for row in WeatherDaily.objects.filter(
            scheme=scheme,
            date__range=(start_date, end_date),
            is_forecast=True,
        )
    }
    missing_dates = [day for day in day_list if day not in weather_by_date]
    if missing_dates:
        raise ScheduleGenerationError(
            "Missing forecast weather for: "
            + ", ".join(day.isoformat() for day in missing_dates)
        )
    crop_seasons = list(CropSeason.objects.filter(scheme=scheme).order_by("id"))

    daily_demands = {}
    baseline_demands = {}
    tariffs = {}
    for day in day_list:
        daily_demands[day], baseline_demands[day] = _demand_for_day(
            scheme, day, weather_by_date[day], crop_seasons,
        )
        tariffs[day] = _tariff_for_day(day)

    operating_hours = range(SCHEDULER_OPERATING_START_HOUR, SCHEDULER_OPERATING_END_HOUR)
    problem = pulp.LpProblem(f"schedule_{scheme.pk}_{start_date:%Y%m%d}", pulp.LpMinimize)
    variables = {
        (pump.pk, day, hour): pulp.LpVariable(
            f"run_p{pump.pk}_{day:%Y%m%d}_h{hour}",
            lowBound=0,
            upBound=1,
            cat=pulp.LpContinuous,
        )
        for pump in pumps
        for day in day_list
        for hour in operating_hours
    }
    shortfall = {
        day: pulp.LpVariable(f"unmet_{day:%Y%m%d}", lowBound=0, cat=pulp.LpContinuous)
        for day in day_list
    }
    for pump in pumps:
        for day in day_list:
            problem += pulp.lpSum(
                variables[(pump.pk, day, hour)] for hour in operating_hours
            ) <= SCHEDULER_MAX_HOURS_PER_PUMP_PER_DAY
    for day in day_list:
        problem += pulp.lpSum(
            variables[(pump.pk, day, hour)] * float(pump.rated_discharge_m3h)
            for pump in pumps
            for hour in operating_hours
        ) + shortfall[day] >= float(daily_demands[day])

    problem += pulp.lpSum(
        variables[(pump.pk, day, hour)]
        * float(pump.rated_power_kw)
        * float(_rate_for_hour(tariffs[day], hour))
        for pump in pumps
        for day in day_list
        for hour in operating_hours
    ) + pulp.lpSum(shortfall.values()) * float(SCHEDULER_UNMET_DEMAND_PENALTY)
    status = problem.solve(pulp.PULP_CBC_CMD(msg=False, timeLimit=15))
    if status != pulp.LpStatusOptimal:
        raise ScheduleGenerationError("The optimizer could not minimize schedule cost.")

    planned_rows = []
    optimized_cost = ZERO
    baseline_cost = ZERO
    unmet_volume = ZERO
    for day in day_list:
        baseline_cost += _baseline_cost(
            day, baseline_demands[day], pumps, tariffs[day],
        )
        unmet_today = Decimal(str(shortfall[day].value() or 0))
        unmet_volume += unmet_today
        for pump in pumps:
            for hour in operating_hours:
                run_hours = Decimal(str(variables[(pump.pk, day, hour)].value() or 0)).quantize(
                    Decimal("0.0001"), rounding=ROUND_HALF_UP,
                )
                if run_hours <= Decimal("0.0001"):
                    continue
                volume = run_hours * Decimal(str(pump.rated_discharge_m3h))
                cost = run_hours * Decimal(str(pump.rated_power_kw)) * _rate_for_hour(
                    tariffs[day], hour,
                )
                optimized_cost += cost
                start_dt = datetime.combine(day, time(hour=hour))
                end_dt = start_dt + timedelta(seconds=float(run_hours * Decimal("3600")))
                if end_dt.date() != day:
                    raise ScheduleGenerationError("Optimized run exceeds the daily operating window.")
                reason = (
                    f"Pump capacity leaves {unmet_today.quantize(CENT)} m3 unmet. "
                    if unmet_today > CENT
                    else
                    "Rain forecast meets irrigation demand; no pump run needed."
                    if weather_by_date[day].rainfall_mm >= SCHEDULER_HEAVY_RAIN_THRESHOLD_MM
                    else "Cost-optimized run scheduled in lower-cost available hours."
                )
                planned_rows.append(
                    Schedule(
                        scheme=scheme,
                        pump=pump,
                        date=day,
                        start_time=start_dt.time(),
                        end_time=end_dt.time(),
                        planned_volume_m3=_money(volume),
                        planned_cost=_money(cost),
                        status=Schedule.Status.PROPOSED,
                        reason=reason,
                    )
                )

    optimized_cost = _money(optimized_cost)
    baseline_cost = _money(baseline_cost)
    savings_pct = ZERO
    if baseline_cost > ZERO:
        savings_pct = ((baseline_cost - optimized_cost) / baseline_cost * 100).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP,
        )
    unmet_volume = _money(unmet_volume)

    with transaction.atomic():
        Schedule.objects.filter(
            scheme=scheme,
            date__range=(start_date, end_date),
            status=Schedule.Status.PROPOSED,
        ).delete()
        saved = Schedule.objects.bulk_create(planned_rows)
        ScheduleRun.objects.update_or_create(
            scheme=scheme,
            period_start=start_date,
            period_end=end_date,
            defaults={
                "optimized_cost": optimized_cost,
                "baseline_cost": baseline_cost,
                "savings_pct": savings_pct,
                "unmet_volume_m3": unmet_volume,
            },
        )
    return ScheduleGenerationResult(
        scheme_id=scheme.pk,
        start_date=start_date,
        end_date=end_date,
        schedules=tuple(saved),
        optimized_cost=optimized_cost,
        baseline_cost=baseline_cost,
        savings_pct=savings_pct,
        unmet_volume_m3=unmet_volume,
    )
