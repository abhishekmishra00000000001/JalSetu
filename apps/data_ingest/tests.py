from datetime import date

from django.test import TestCase

from apps.core.models import District, Scheme

from .models import WeatherDaily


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
