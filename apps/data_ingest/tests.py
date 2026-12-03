from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import Mock
from unittest.mock import patch
from urllib.error import URLError

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from django.test import TestCase
from django.utils import timezone

from apps.core.models import District, Scheme

from .models import WeatherDaily
from .ndvi import SentinelNDVIStub
from .services import (
    WeatherDataError,
    _request_json,
    fetch_nasa_power_daily,
    fetch_open_meteo_daily,
    fetch_weather_for_scheme,
)


class WeatherDailyTests(TestCase):
    def test_daily_weather_is_linked_to_scheme(self):
        district = District.objects.create(
            name="Kalahandi", code="KLH", latitude=19.9, longitude=83.2,
        )
        scheme = Scheme.objects.create(
            name="Demo Scheme",
            district=district,
            latitude=19.9,
            longitude=83.2,
            command_area_ha=25,
        )
        weather = WeatherDaily.objects.create(
            scheme=scheme,
            date=date(2026, 7, 15),
            rainfall_mm=12,
            min_temperature_c=23,
            max_temperature_c=31,
            solar_radiation_mj_m2=18,
            wind_speed_m_s=2,
            relative_humidity_pct=75,
            et0_mm=4,
        )

        self.assertEqual(weather.scheme, scheme)
        self.assertEqual(scheme.daily_weather.get(), weather)


class WeatherProviderTests(TestCase):
    def setUp(self):
        district = District.objects.create(
            name="Test District", code="TST", latitude=19.9, longitude=83.2,
        )
        self.scheme = Scheme.objects.create(
            name="Test Scheme",
            district=district,
            latitude=19.9,
            longitude=83.2,
            command_area_ha=25,
        )

    def open_meteo_payload(self, day):
        return {
            "daily": {
                "time": [day.isoformat()],
                "rain_sum": ["2.5"],
                "temperature_2m_min": ["22"],
                "temperature_2m_max": ["32"],
                "shortwave_radiation_sum": ["18.4"],
                "et0_fao_evapotranspiration": ["4.8"],
            },
            "hourly": {
                "time": [f"{day.isoformat()}T12:00", f"{day.isoformat()}T13:00"],
                "wind_speed_10m": ["7.2", "10.8"],
                "relative_humidity_2m": ["60", "70"],
            },
        }

    def test_open_meteo_normalizes_daily_units(self):
        day = timezone.localdate() + timedelta(days=1)
        with patch("apps.data_ingest.services._request_json", return_value=self.open_meteo_payload(day)):
            rows = fetch_open_meteo_daily(self.scheme, day, day)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["rainfall_mm"], Decimal("2.5"))
        self.assertEqual(rows[0]["wind_speed_m_s"], Decimal("2.5"))
        self.assertEqual(rows[0]["et0_mm"], Decimal("4.8"))
        self.assertTrue(rows[0]["is_forecast"])

    def test_nasa_power_history_uses_open_meteo_et0(self):
        day = timezone.localdate() - timedelta(days=1)
        key = day.strftime("%Y%m%d")
        nasa_payload = {
            "properties": {
                "parameter": {
                    "PRECTOTCORR": {key: "3.0"},
                    "T2M_MIN": {key: "21.0"},
                    "T2M_MAX": {key: "31.0"},
                    "ALLSKY_SFC_SW_DWN": {key: "5.0"},
                    "WS2M": {key: "2.4"},
                    "RH2M": {key: "70"},
                }
            }
        }
        with patch(
            "apps.data_ingest.services._request_json",
            side_effect=[nasa_payload, self.open_meteo_payload(day)],
        ):
            rows = fetch_nasa_power_daily(self.scheme, day, day)

        self.assertEqual(rows[0]["solar_radiation_mj_m2"], Decimal("18.0"))
        self.assertEqual(rows[0]["et0_mm"], Decimal("4.8"))
        self.assertFalse(rows[0]["is_forecast"])

    def test_offline_fallback_upserts_weather_records(self):
        day = timezone.localdate() - timedelta(days=1)
        with patch(
            "apps.data_ingest.services.fetch_open_meteo_daily",
            side_effect=OSError("offline"),
        ):
            count, used_fallback = fetch_weather_for_scheme(
                self.scheme, day, day, provider="open-meteo", fallback=True,
            )

        self.assertEqual(count, 1)
        self.assertTrue(used_fallback)
        weather = WeatherDaily.objects.get(scheme=self.scheme, date=day)
        self.assertEqual(weather.et0_mm, Decimal("4.6"))

    def test_auto_uses_open_meteo_archive_when_power_has_a_gap(self):
        day = timezone.localdate() - timedelta(days=1)
        with (
            patch(
                "apps.data_ingest.services.fetch_nasa_power_daily",
                side_effect=WeatherDataError("POWER value not published yet"),
            ),
            patch(
                "apps.data_ingest.services.fetch_open_meteo_daily",
                return_value=[
                    {
                        "date": day,
                        "rainfall_mm": Decimal("1"),
                        "min_temperature_c": Decimal("21"),
                        "max_temperature_c": Decimal("30"),
                        "solar_radiation_mj_m2": Decimal("18"),
                        "wind_speed_m_s": Decimal("2"),
                        "relative_humidity_pct": Decimal("65"),
                        "et0_mm": Decimal("4"),
                        "is_forecast": False,
                    }
                ],
            ),
        ):
            count, used_fallback = fetch_weather_for_scheme(
                self.scheme, day, day, provider="auto", fallback=False,
            )

        self.assertEqual(count, 1)
        self.assertFalse(used_fallback)
        self.assertEqual(
            WeatherDaily.objects.get(scheme=self.scheme, date=day).et0_mm,
            Decimal("4"),
        )

    def test_fetch_command_requires_a_matching_scheme(self):
        with self.assertRaises(CommandError):
            call_command("fetch_weather", scheme_id=99999, stdout=None)

    def test_ndvi_stub_returns_no_remote_records(self):
        result = SentinelNDVIStub().fetch(
            self.scheme,
            timezone.localdate() - timedelta(days=7),
            timezone.localdate(),
        )
        self.assertEqual(result, [])

    @override_settings(WEATHER_API_MAX_RETRIES=1)
    def test_provider_request_retries_transient_failure(self):
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = b'{"ok": true}'
        with (
            patch("apps.data_ingest.services.cache.get", return_value=None),
            patch("apps.data_ingest.services.cache.set"),
            patch(
                "apps.data_ingest.services.urlopen",
                side_effect=[URLError("temporary"), response],
            ) as urlopen,
            patch("apps.data_ingest.services.time.sleep"),
        ):
            payload = _request_json("https://weather.example/test", {"x": "1"})

        self.assertEqual(payload, {"ok": True})
        self.assertEqual(urlopen.call_count, 2)

    def test_provider_request_uses_cached_response(self):
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = b'{"fresh": true}'
        with (
            patch("apps.data_ingest.services.cache.get", side_effect=[None, {"cached": True}]),
            patch("apps.data_ingest.services.cache.set"),
            patch("apps.data_ingest.services.urlopen", return_value=response) as urlopen,
        ):
            first = _request_json("https://weather.example/test", {"x": "1"})
            second = _request_json("https://weather.example/test", {"x": "1"})

        self.assertEqual(first, {"fresh": True})
        self.assertEqual(second, {"cached": True})
        urlopen.assert_called_once()
