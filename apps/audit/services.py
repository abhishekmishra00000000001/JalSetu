"""Water-balance calculations and deterministic audit alert rules."""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction

from apps.core.models import CropSeason, Scheme
from apps.data_ingest.models import WeatherDaily
from apps.scheduler.config import DEFAULT_CONVEYANCE_EFFICIENCY
from apps.scheduler.services import CropDemandError, calculate_daily_demand

from .config import (
    LEAKAGE_PUMPED_TO_NEED_RATIO,
    MISSING_LOG_CONSECUTIVE_DAYS,
    OVERDRAW_PUMPED_TO_NEED_RATIO,
    PUMP_POWER_HIGH_RATIO,
    PUMP_POWER_LOW_RATIO,
    TAIL_DEFICIT_CONSECUTIVE_DAYS,
    TAIL_DEFICIT_RATIO,
)
from .models import Alert, PumpLog, WaterBalance

ZERO = Decimal("0")
CENT = Decimal("0.01")


class AuditError(ValueError):
    """Raised when the requested audit period cannot be calculated."""


@dataclass(frozen=True)
class SchemeAuditResult:
    """Water balance and open alerts for one scheme and period."""

    balance: WaterBalance
    alerts: tuple[Alert, ...]


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def calculate_water_balance(
    scheme: Scheme,
    *,
    period_start: date,
    period_end: date,
    efficiency: Decimal = DEFAULT_CONVEYANCE_EFFICIENCY,
) -> WaterBalance:
    """Estimate pumped volume, crop need, effective rain, and period deficit."""
    if period_end < period_start:
        raise AuditError("period_end must be on or after period_start")
    efficiency = Decimal(str(efficiency))
    if efficiency <= ZERO or efficiency > 1:
        raise AuditError("efficiency must be greater than 0 and at most 1")

    weather_rows = list(
        WeatherDaily.objects.filter(
            scheme=scheme,
            date__range=(period_start, period_end),
            is_forecast=False,
        ).order_by("date")
    )
    if not weather_rows:
        raise AuditError(f"No observed weather exists for {scheme.name} in this period.")
    crop_seasons = list(CropSeason.objects.filter(scheme=scheme).order_by("id"))
    if not crop_seasons:
        raise AuditError(f"No crop seasons are configured for {scheme.name}.")

    net_need = ZERO
    gross_need = ZERO
    effective_rain_volume = ZERO
    try:
        for weather in weather_rows:
            for crop_season in crop_seasons:
                if crop_season.sowing_date > weather.date:
                    continue
                demand = calculate_daily_demand(crop_season, weather)
                net_need += demand.net_volume_m3
                gross_need += demand.gross_volume_m3
                effective_rain_volume += (
                    demand.effective_rain_mm
                    * Decimal(str(crop_season.area_ha))
                    * Decimal("10")
                )
    except CropDemandError as exc:
        raise AuditError(str(exc)) from exc

    logs = list(
        PumpLog.objects.filter(
            pump__scheme=scheme,
            date__range=(period_start, period_end),
        ).select_related("pump")
    )
    pumped = sum(
        (
            Decimal(str(log.run_hours))
            * Decimal(str(log.pump.rated_discharge_m3h))
            for log in logs
        ),
        ZERO,
    )
    estimated_delivery = min(pumped * efficiency, net_need)
    efficiency_pct = (
        ZERO
        if pumped <= ZERO
        else min(estimated_delivery / pumped * 100, Decimal("100"))
    )
    deficit = max(gross_need - pumped, ZERO)

    balance, _ = WaterBalance.objects.update_or_create(
        scheme=scheme,
        period_start=period_start,
        period_end=period_end,
        defaults={
            "pumped_m3": _money(pumped),
            "crop_need_m3": _money(gross_need),
            "effective_rain_m3": _money(effective_rain_volume),
            "delivered_est_m3": _money(estimated_delivery),
            "efficiency_pct": _money(efficiency_pct),
            "deficit_m3": _money(deficit),
        },
    )
    return balance


def _upsert_alert(*, scheme, pump, alert_type, severity, message, action) -> Alert:
    alert = Alert.objects.filter(
        scheme=scheme,
        pump=pump,
        type=alert_type,
        resolved=False,
    ).order_by("-created_at").first()
    if alert is None:
        return Alert.objects.create(
            scheme=scheme,
            pump=pump,
            type=alert_type,
            severity=severity,
            message=message,
            suggested_action=action,
        )
    alert.severity = severity
    alert.message = message
    alert.suggested_action = action
    alert.save(update_fields=("severity", "message", "suggested_action"))
    return alert


def _consecutive_runs(logged_days: set[date], period_start: date, period_end: date):
    """Yield contiguous missing-day spans between the requested period dates."""
    run_start = None
    run_length = 0
    day = period_start
    while day <= period_end:
        if day not in logged_days:
            if run_start is None:
                run_start = day
            run_length += 1
        else:
            if run_start is not None:
                yield run_start, day - timedelta(days=1), run_length
            run_start = None
            run_length = 0
        day += timedelta(days=1)
    if run_start is not None:
        yield run_start, period_end, run_length


def _daily_deficit_alert(scheme, period_start, period_end, weather_rows, logs):
    crop_seasons = list(CropSeason.objects.filter(scheme=scheme))
    pumped_by_day = {}
    for log in logs:
        pumped_by_day[log.date] = pumped_by_day.get(log.date, ZERO) + (
            Decimal(str(log.run_hours))
            * Decimal(str(log.pump.rated_discharge_m3h))
        )
    weather_by_day = {row.date: row for row in weather_rows}
    deficient_dates = []
    for day in (period_start + timedelta(days=n) for n in range((period_end - period_start).days + 1)):
        weather = weather_by_day.get(day)
        if weather is None:
            continue
        need = ZERO
        try:
            for crop_season in crop_seasons:
                if crop_season.sowing_date <= day:
                    need += calculate_daily_demand(crop_season, weather).gross_volume_m3
        except CropDemandError:
            continue
        if need > ZERO and (need - pumped_by_day.get(day, ZERO)) / need >= TAIL_DEFICIT_RATIO:
            deficient_dates.append(day)

    longest = []
    current = []
    for day in deficient_dates:
        if current and day != current[-1] + timedelta(days=1):
            if len(current) > len(longest):
                longest = current
            current = []
        current.append(day)
    if len(current) > len(longest):
        longest = current
    if len(longest) < TAIL_DEFICIT_CONSECUTIVE_DAYS:
        return None
    day_list = ", ".join(item.isoformat() for item in longest)
    return _upsert_alert(
        scheme=scheme,
        pump=None,
        alert_type=Alert.AlertType.TAIL_END_DEFICIT,
        severity=Alert.Severity.CRITICAL,
        message=f"Estimated pumping was at least {TAIL_DEFICIT_RATIO * 100}% below crop need for {len(longest)} consecutive days ({day_list}).",
        action="Review pump run logs and inspect delivery at the tail end of the command area.",
    )


@transaction.atomic
def audit_scheme(
    scheme: Scheme,
    *,
    period_start: date,
    period_end: date,
) -> SchemeAuditResult:
    """Calculate a period water balance and create/update matching rule alerts."""
    balance = calculate_water_balance(
        scheme,
        period_start=period_start,
        period_end=period_end,
    )
    weather_rows = list(
        WeatherDaily.objects.filter(
            scheme=scheme,
            date__range=(period_start, period_end),
            is_forecast=False,
        ).order_by("date")
    )
    logs = list(
        PumpLog.objects.filter(
            pump__scheme=scheme,
            date__range=(period_start, period_end),
        ).select_related("pump")
    )
    alerts = []
    need = Decimal(str(balance.crop_need_m3))
    pumped = Decimal(str(balance.pumped_m3))
    if need > ZERO and pumped > need * LEAKAGE_PUMPED_TO_NEED_RATIO:
        alerts.append(_upsert_alert(
            scheme=scheme,
            pump=None,
            alert_type=Alert.AlertType.LEAKAGE,
            severity=Alert.Severity.CRITICAL,
            message=f"Estimated pumped volume was {pumped} m3 against gross crop need of {need} m3.",
            action="Inspect the scheme delivery network and verify pump run-hour entries for possible leakage or over-pumping.",
        ))
    elif need > ZERO and pumped > need * OVERDRAW_PUMPED_TO_NEED_RATIO:
        alerts.append(_upsert_alert(
            scheme=scheme,
            pump=None,
            alert_type=Alert.AlertType.OVERDRAW,
            severity=Alert.Severity.WARNING,
            message=f"Estimated pumped volume ({pumped} m3) exceeded gross crop need ({need} m3).",
            action="Review the pumping plan and confirm that water was distributed across the command area.",
        ))

    deficit_alert = _daily_deficit_alert(
        scheme, period_start, period_end, weather_rows, logs,
    )
    if deficit_alert:
        alerts.append(deficit_alert)

    logged_by_pump = {}
    for log in logs:
        logged_by_pump.setdefault(log.pump_id, set()).add(log.date)
    for pump in scheme.pumps.filter(status="active"):
        for run_start, run_end, run_length in _consecutive_runs(
            logged_by_pump.get(pump.pk, set()), period_start, period_end,
        ):
            if run_length < MISSING_LOG_CONSECUTIVE_DAYS:
                continue
            alerts.append(_upsert_alert(
                scheme=scheme,
                pump=pump,
                alert_type=Alert.AlertType.MISSING_LOG,
                severity=Alert.Severity.WARNING,
                message=f"No operator log was received for {pump.name} for {run_length} consecutive days ({run_start} to {run_end}).",
                action="Contact the operator, confirm pump status, and collect the missing daily run-hour and energy readings.",
            ))
            break

    logs_by_pump = {}
    for log in logs:
        logs_by_pump.setdefault(log.pump_id, []).append(log)
    for pump in scheme.pumps.filter(status="active"):
        anomalies = []
        for log in logs_by_pump.get(pump.pk, []):
            run_hours = Decimal(str(log.run_hours))
            if run_hours <= ZERO:
                continue
            observed_kw = Decimal(str(log.energy_kwh)) / run_hours
            rated_kw = Decimal(str(pump.rated_power_kw))
            if observed_kw > rated_kw * PUMP_POWER_HIGH_RATIO:
                anomalies.append((log, observed_kw, "above"))
            elif observed_kw < rated_kw * PUMP_POWER_LOW_RATIO:
                anomalies.append((log, observed_kw, "below"))
        if anomalies:
            log, observed_kw, direction = anomalies[-1]
            alerts.append(_upsert_alert(
                scheme=scheme,
                pump=pump,
                alert_type=Alert.AlertType.PUMP_ANOMALY,
                severity=Alert.Severity.WARNING,
                message=f"{log.date}: energy use per run-hour ({observed_kw:.2f} kW) is {direction} the rated power of {pump.rated_power_kw} kW.",
                action=f"Inspect {pump.name} and verify its energy meter and run-hour entry.",
            ))

    return SchemeAuditResult(balance=balance, alerts=tuple(alerts))


def run_audit(*, period_start: date, period_end: date, scheme_id: int | None = None):
    """Run water balance and alert rules across all schemes or one scheme."""
    if period_end < period_start:
        raise AuditError("period_end must be on or after period_start")
    schemes = Scheme.objects.order_by("id")
    if scheme_id is not None:
        schemes = schemes.filter(pk=scheme_id)
    if not schemes.exists():
        raise AuditError("No matching schemes were found.")
    return [
        audit_scheme(scheme, period_start=period_start, period_end=period_end)
        for scheme in schemes
    ]
