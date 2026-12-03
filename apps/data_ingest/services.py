"""Weather provider clients and normalized persistence for scheme weather."""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import hashlib
import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from apps.data_ingest.models import WeatherDaily


OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
NASA_POWER_DAILY_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
OPEN_METEO_DAILY_FIELDS = (
    "rain_sum",
    "temperature_2m_min",
    "temperature_2m_max",
    "shortwave_radiation_sum",
    "et0_fao_evapotranspiration",
)
OPEN_METEO_HOURLY_FIELDS = ("wind_speed_10m", "relative_humidity_2m")
NASA_POWER_PARAMETERS = "PRECTOTCORR,T2M_MIN,T2M_MAX,ALLSKY_SFC_SW_DWN,WS2M,RH2M"


class WeatherDataError(RuntimeError):
    """Raised when a weather provider returns unusable data or is unavailable."""


def _request_json(url: str, params: dict, *, cache_seconds: int | None = None) -> dict:
    """GET and cache a JSON response, retrying transient transport/server errors."""
    query = urlencode(params)
    request_url = f"{url}?{query}"
    key = "weather-api:" + hashlib.sha256(request_url.encode("utf-8")).hexdigest()
    cached = cache.get(key)
    if cached is not None:
        return cached

    attempts = max(0, settings.WEATHER_API_MAX_RETRIES) + 1
    for attempt in range(attempts):
        try:
            request = Request(request_url, headers={"User-Agent": "JalSetu/1.0"})
            with urlopen(request, timeout=settings.WEATHER_API_TIMEOUT_SECONDS) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if payload.get("error"):
                raise WeatherDataError(payload.get("reason", "Weather provider error"))
            cache.set(
                key,
                payload,
                timeout=cache_seconds or settings.WEATHER_API_CACHE_SECONDS,
            )
            return payload
        except HTTPError as exc:
            if 400 <= exc.code < 500 and exc.code != 429:
                raise WeatherDataError(f"Weather provider rejected the request ({exc.code}).") from exc
            error = exc
        except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            error = exc
        if attempt + 1 < attempts:
            time.sleep(min(0.25 * (2**attempt), 2.0))
    raise WeatherDataError(f"Weather provider request failed: {error}") from error


def _decimal(value, field_name: str) -> Decimal:
    """Convert provider values to finite decimals and reject missing sentinels."""
    if value is None:
        raise WeatherDataError(f"Weather provider omitted {field_name}.")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise WeatherDataError(f"Weather provider returned invalid {field_name}.") from exc
    if not result.is_finite() or result < Decimal("-900"):
        raise WeatherDataError(f"Weather provider returned invalid {field_name}.")
    return result


def _open_meteo_params(scheme, start_date: date, end_date: date) -> dict:
    return {
        "latitude": str(scheme.latitude),
        "longitude": str(scheme.longitude),
        "daily": ",".join(OPEN_METEO_DAILY_FIELDS),
        "hourly": ",".join(OPEN_METEO_HOURLY_FIELDS),
        "timezone": "Asia/Kolkata",
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
    }


def fetch_open_meteo_daily(scheme, start_date: date, end_date: date) -> list[dict]:
    """Fetch and normalize historical or forecast daily weather from Open-Meteo."""
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")
    today = timezone.localdate()
    endpoint = OPEN_METEO_ARCHIVE_URL if end_date < today else OPEN_METEO_FORECAST_URL
    payload = _request_json(endpoint, _open_meteo_params(scheme, start_date, end_date))
    daily = payload.get("daily", {})
    dates = daily.get("time", [])
    if not dates:
        raise WeatherDataError("Open-Meteo returned no daily dates.")
    if any(len(daily.get(field, [])) != len(dates) for field in OPEN_METEO_DAILY_FIELDS):
        raise WeatherDataError("Open-Meteo returned incomplete daily weather arrays.")
    hourly = payload.get("hourly", {})
    hourly_times = hourly.get("time", [])
    if not hourly_times or any(
        len(hourly.get(field, [])) != len(hourly_times)
        for field in OPEN_METEO_HOURLY_FIELDS
    ):
        raise WeatherDataError("Open-Meteo returned incomplete hourly weather arrays.")
    hourly_means = {}
    for index, timestamp in enumerate(hourly_times):
        day = date.fromisoformat(timestamp[:10])
        current = hourly_means.setdefault(
            day, {field: [] for field in OPEN_METEO_HOURLY_FIELDS},
        )
        for field in OPEN_METEO_HOURLY_FIELDS:
            current[field].append(_decimal(hourly[field][index], field))

    records = []
    for index, value in enumerate(dates):
        record_date = date.fromisoformat(value)
        records.append({
            "date": record_date,
            "rainfall_mm": _decimal(daily["rain_sum"][index], "rainfall"),
            "min_temperature_c": _decimal(daily["temperature_2m_min"][index], "minimum temperature"),
            "max_temperature_c": _decimal(daily["temperature_2m_max"][index], "maximum temperature"),
            "solar_radiation_mj_m2": _decimal(daily["shortwave_radiation_sum"][index], "solar radiation"),
            "wind_speed_m_s": (
                sum(hourly_means[record_date]["wind_speed_10m"]) /
                Decimal(len(hourly_means[record_date]["wind_speed_10m"])) /
                Decimal("3.6")
            ),
            "relative_humidity_pct": (
                sum(hourly_means[record_date]["relative_humidity_2m"]) /
                Decimal(len(hourly_means[record_date]["relative_humidity_2m"]))
            ),
            "et0_mm": _decimal(daily["et0_fao_evapotranspiration"][index], "ET0"),
            "is_forecast": record_date >= today,
        })
    return records


def fetch_nasa_power_daily(scheme, start_date: date, end_date: date) -> list[dict]:
    """Fetch NASA POWER daily weather and Open-Meteo ET0 for historical dates."""
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")
    if end_date >= timezone.localdate():
        raise ValueError("NASA POWER daily requests are only used for past dates")
    params = {
        "parameters": NASA_POWER_PARAMETERS,
        "community": "AG",
        "longitude": str(scheme.longitude),
        "latitude": str(scheme.latitude),
        "start": start_date.strftime("%Y%m%d"),
        "end": end_date.strftime("%Y%m%d"),
        "format": "JSON",
        "time-standard": "UTC",
    }
    payload = _request_json(NASA_POWER_DAILY_URL, params)
    values = payload.get("properties", {}).get("parameter", {})
    required = NASA_POWER_PARAMETERS.split(",")
    if any(parameter not in values for parameter in required):
        raise WeatherDataError("NASA POWER returned incomplete daily weather data.")

    et0_records = {
        row["date"]: row
        for row in fetch_open_meteo_daily(scheme, start_date, end_date)
    }
    records = []
    for provider_date, rain in values["PRECTOTCORR"].items():
        record_date = date.fromisoformat(f"{provider_date[:4]}-{provider_date[4:6]}-{provider_date[6:8]}")
        et0 = et0_records.get(record_date)
        if et0 is None:
            raise WeatherDataError(f"Open-Meteo did not return ET0 for {record_date}.")
        records.append({
            "date": record_date,
            "rainfall_mm": _decimal(rain, "rainfall"),
            "min_temperature_c": _decimal(values["T2M_MIN"].get(provider_date), "minimum temperature"),
            "max_temperature_c": _decimal(values["T2M_MAX"].get(provider_date), "maximum temperature"),
            "solar_radiation_mj_m2": _decimal(values["ALLSKY_SFC_SW_DWN"].get(provider_date), "solar radiation") * Decimal("3.6"),
            "wind_speed_m_s": _decimal(values["WS2M"].get(provider_date), "wind speed"),
            "relative_humidity_pct": _decimal(values["RH2M"].get(provider_date), "relative humidity"),
            "et0_mm": et0["et0_mm"],
            "is_forecast": False,
        })
    return records


def sample_weather_records(start_date: date, end_date: date) -> list[dict]:
    """Return deterministic local sample weather for a requested date range."""
    fixture_path = settings.BASE_DIR / "apps" / "data_ingest" / "sample_weather.json"
    with fixture_path.open(encoding="utf-8") as fixture_file:
        sample = json.load(fixture_file)
    days = sample["days"]
    rows = []
    day = start_date
    while day <= end_date:
        values = days[(day - start_date).days % len(days)]
        rows.append({
            "date": day,
            "rainfall_mm": _decimal(values["rainfall_mm"], "sample rainfall"),
            "min_temperature_c": _decimal(values["min_temperature_c"], "sample minimum temperature"),
            "max_temperature_c": _decimal(values["max_temperature_c"], "sample maximum temperature"),
            "solar_radiation_mj_m2": _decimal(values["solar_radiation_mj_m2"], "sample solar radiation"),
            "wind_speed_m_s": _decimal(values["wind_speed_m_s"], "sample wind speed"),
            "relative_humidity_pct": _decimal(values["relative_humidity_pct"], "sample relative humidity"),
            "et0_mm": _decimal(values["et0_mm"], "sample ET0"),
            "is_forecast": day >= timezone.localdate(),
        })
        day += timedelta(days=1)
    return rows


def fetch_weather_for_scheme(
    scheme,
    start_date: date,
    end_date: date,
    *,
    provider: str = "auto",
    fallback: bool | None = None,
) -> tuple[int, bool]:
    """Fetch, upsert, and optionally fall back for one scheme's date range."""
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")
    if provider not in {"auto", "open-meteo", "nasa-power"}:
        raise ValueError("provider must be auto, open-meteo, or nasa-power")

    today = timezone.localdate()
    try:
        if provider == "nasa-power":
            records = fetch_nasa_power_daily(scheme, start_date, end_date)
        elif provider == "open-meteo":
            historical = []
            if start_date < today:
                historical = fetch_open_meteo_daily(scheme, start_date, min(end_date, today - timedelta(days=1)))
            forecast = []
            if end_date >= today:
                forecast = fetch_open_meteo_daily(scheme, max(start_date, today), end_date)
            records = historical + forecast
        else:
            historical = []
            if start_date < today:
                historical_end = min(end_date, today - timedelta(days=1))
                try:
                    historical = fetch_nasa_power_daily(
                        scheme, start_date, historical_end,
                    )
                except WeatherDataError:
                    # POWER daily values can lag near-real-time; archive weather
                    # provides a live historical source when POWER has gaps.
                    historical = fetch_open_meteo_daily(
                        scheme, start_date, historical_end,
                    )
            forecast = []
            if end_date >= today:
                forecast = fetch_open_meteo_daily(scheme, max(start_date, today), end_date)
            records = historical + forecast
        used_fallback = False
    except (WeatherDataError, OSError, ValueError):
        enabled = settings.USE_CACHED_WEATHER_FALLBACK if fallback is None else fallback
        if not enabled:
            raise
        records = sample_weather_records(start_date, end_date)
        used_fallback = True

    for row in records:
        record_date = row["date"]
        defaults = {key: value for key, value in row.items() if key not in {"date", "is_forecast"}}
        WeatherDaily.objects.update_or_create(
            scheme=scheme,
            date=record_date,
            is_forecast=row["is_forecast"],
            defaults=defaults,
        )
    return len(records), used_fallback
