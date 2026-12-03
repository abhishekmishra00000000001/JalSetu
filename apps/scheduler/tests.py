"""Tests for schedule models."""
from datetime import date, time
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.core.models import CropCoefficient, CropSeason, District, Pump, Scheme

from apps.data_ingest.models import WeatherDaily

from .models import Schedule
from .services import CropDemandError, calculate_daily_demand


class ScheduleModelTests(TestCase):
    """Tests for schedule relationships and validation."""

    def setUp(self):
        district = District.objects.create(
            name="Bargarh",
            code="BAR",
            latitude=21.3,
            longitude=83.6,
        )
        self.scheme = Scheme.objects.create(
            name="Attabira Lift",
            district=district,
            latitude=21.34,
            longitude=83.61,
            command_area_ha=220,
        )
        self.pump = Pump.objects.create(
            scheme=self.scheme,
            name="Pump 1",
            rated_power_kw=75,
            rated_discharge_m3h=180,
            rated_head_m=24,
            install_year=2018,
        )

    def make_schedule(self, **overrides):
        values = {
            "scheme": self.scheme,
            "pump": self.pump,
            "date": date(2026, 12, 4),
            "start_time": time(10, 0),
            "end_time": time(12, 0),
            "planned_volume_m3": Decimal("360.00"),
            "planned_cost": Decimal("540.00"),
        }
        values.update(overrides)
        return Schedule(**values)

    def test_schedule_defaults_to_proposed_and_links_to_pump(self):
        schedule = self.make_schedule()
        schedule.save()

        self.assertEqual(schedule.status, Schedule.Status.PROPOSED)
        self.assertEqual(self.pump.schedules.get(pk=schedule.pk), schedule)
        self.assertIn("10:00-12:00", str(schedule))

    def test_schedule_rejects_pump_from_another_scheme(self):
        other_scheme = Scheme.objects.create(
            name="Padampur Main",
            district=self.scheme.district,
            latitude=20.99,
            longitude=83.06,
            command_area_ha=85,
        )

        with self.assertRaises(ValidationError):
            self.make_schedule(scheme=other_scheme).full_clean()

    def test_schedule_rejects_end_time_before_start_time(self):
        with self.assertRaises(ValidationError):
            self.make_schedule(end_time=time(9, 0)).full_clean()

class CropDemandServiceTests(TestCase):
    """Tests for FAO-56 daily crop demand calculations."""

    def setUp(self):
        district = District.objects.create(
            name="Kalahandi",
            code="KAL",
            latitude=19.9,
            longitude=83.1,
        )
        self.scheme = Scheme.objects.create(
            name="Mukhiguda Lift",
            district=district,
            latitude=19.7,
            longitude=83.2,
            command_area_ha=125.5,
        )
        self.crop_season = CropSeason.objects.create(
            scheme=self.scheme,
            crop="paddy",
            area_ha=Decimal("2.5"),
            sowing_date=date(2026, 6, 1),
            season=CropSeason.Season.KHARIF,
        )
        for stage, kc, days in (
            (CropCoefficient.Stage.INITIAL, "1.10", 20),
            (CropCoefficient.Stage.DEVELOPMENT, "1.20", 30),
            (CropCoefficient.Stage.MID_SEASON, "1.15", 40),
            (CropCoefficient.Stage.LATE_SEASON, "0.80", 30),
        ):
            CropCoefficient.objects.create(
                crop="paddy",
                stage=stage,
                kc=Decimal(kc),
                stage_days=days,
            )

    def make_weather(self, **overrides):
        values = {
            "scheme": self.scheme,
            "date": date(2026, 6, 5),
            "rainfall_mm": Decimal("0"),
            "min_temperature_c": Decimal("22"),
            "max_temperature_c": Decimal("31"),
            "solar_radiation_mj_m2": Decimal("18"),
            "wind_speed_m_s": Decimal("1.5"),
            "relative_humidity_pct": Decimal("70"),
            "et0_mm": Decimal("5"),
        }
        values.update(overrides)
        return WeatherDaily.objects.create(**values)

    def test_calculates_crop_demand_and_gross_volume(self):
        weather = self.make_weather()

        result = calculate_daily_demand(self.crop_season, weather)

        self.assertEqual(result.growth_stage, CropCoefficient.Stage.INITIAL)
        self.assertEqual(result.etc_mm, Decimal("5.50"))
        self.assertEqual(result.net_irrigation_mm, Decimal("5.50"))
        self.assertEqual(result.net_volume_m3, Decimal("137.500"))
        self.assertAlmostEqual(float(result.gross_volume_m3), 229.1667, places=3)

    def test_selects_growth_stage_by_days_since_sowing(self):
        weather = self.make_weather(date=date(2026, 6, 26), et0_mm=Decimal("4"))

        result = calculate_daily_demand(self.crop_season, weather)

        self.assertEqual(result.growth_stage, CropCoefficient.Stage.DEVELOPMENT)
        self.assertEqual(result.kc, Decimal("1.20"))

    def test_effective_rainfall_is_capped_at_crop_need(self):
        weather = self.make_weather(
            rainfall_mm=Decimal("50"),
            et0_mm=Decimal("2"),
        )

        result = calculate_daily_demand(self.crop_season, weather)

        self.assertEqual(result.effective_rain_mm, result.etc_mm)
        self.assertEqual(result.net_irrigation_mm, Decimal("0"))
        self.assertEqual(result.gross_volume_m3, Decimal("0"))

    def test_rejects_weather_for_another_scheme(self):
        other_district = District.objects.create(
            name="Bargarh",
            code="BAR",
            latitude=21.3,
            longitude=83.6,
        )
        other_scheme = Scheme.objects.create(
            name="Attabira Lift",
            district=other_district,
            latitude=21.34,
            longitude=83.61,
            command_area_ha=220,
        )
        weather = self.make_weather(scheme=other_scheme)

        with self.assertRaises(CropDemandError):
            calculate_daily_demand(self.crop_season, weather)

    def test_rejects_efficiency_outside_zero_to_one(self):
        weather = self.make_weather()

        with self.assertRaises(CropDemandError):
            calculate_daily_demand(self.crop_season, weather, efficiency=Decimal("0"))

    def test_effective_rainfall_uses_eighty_percent_above_five_mm(self):
        weather = self.make_weather(rainfall_mm=Decimal("6"))

        result = calculate_daily_demand(self.crop_season, weather)

        self.assertEqual(result.effective_rain_mm, Decimal("0.80"))
        self.assertEqual(result.net_irrigation_mm, Decimal("4.70"))
