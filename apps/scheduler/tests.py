"""Tests for schedule models."""
from datetime import date, time, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.core.models import CropCoefficient, CropSeason, District, Pump, Scheme, Tariff

from apps.data_ingest.models import WeatherDaily

from .models import Schedule, ScheduleRun
from .optimizer import ScheduleGenerationError, generate_schedule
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


class SchedulerOptimizerTests(TestCase):
    """Tests for constrained optimization, rain handling, and persistence."""

    def setUp(self):
        self.start_date = date.today() + timedelta(days=3)
        district = District.objects.create(
            name="Test District", code="OPT", latitude=19.9, longitude=83.2,
        )
        self.scheme = Scheme.objects.create(
            name="Optimizer Scheme",
            district=district,
            latitude=19.9,
            longitude=83.2,
            command_area_ha=10,
        )
        self.pump = Pump.objects.create(
            scheme=self.scheme,
            name="Optimizer Pump",
            rated_power_kw=10,
            rated_discharge_m3h=20,
            rated_head_m=15,
            install_year=2020,
        )
        self.season = CropSeason.objects.create(
            scheme=self.scheme,
            crop="paddy",
            area_ha=1,
            sowing_date=self.start_date - timedelta(days=5),
            season=CropSeason.Season.KHARIF,
        )
        for stage, kc in (
            (CropCoefficient.Stage.INITIAL, "1.00"),
            (CropCoefficient.Stage.DEVELOPMENT, "1.10"),
            (CropCoefficient.Stage.MID_SEASON, "1.20"),
            (CropCoefficient.Stage.LATE_SEASON, "0.90"),
        ):
            CropCoefficient.objects.create(
                crop="paddy", stage=stage, kc=kc, stage_days=30,
            )
        Tariff.objects.create(
            name="Test tariff",
            valid_from=self.start_date - timedelta(days=1),
            valid_to=self.start_date + timedelta(days=14),
            peak_start=time(18, 0),
            peak_end=time(22, 0),
            peak_rate=10,
            offpeak_rate=2,
        )
        WeatherDaily.objects.create(
            scheme=self.scheme,
            date=self.start_date,
            rainfall_mm=0,
            min_temperature_c=22,
            max_temperature_c=31,
            solar_radiation_mj_m2=18,
            wind_speed_m_s=2,
            relative_humidity_pct=65,
            et0_mm=5,
            is_forecast=True,
        )

    def test_optimizer_beats_fixed_peak_baseline_and_saves_runs(self):
        result = generate_schedule(self.scheme, start_date=self.start_date, days=1)

        self.assertGreater(result.baseline_cost, result.optimized_cost)
        self.assertGreater(result.savings_pct, Decimal("0"))
        self.assertTrue(result.schedules)
        self.assertEqual(ScheduleRun.objects.filter(scheme=self.scheme).count(), 1)
        self.assertEqual(Schedule.objects.filter(scheme=self.scheme).count(), len(result.schedules))
        self.assertTrue(all(row.status == Schedule.Status.PROPOSED for row in result.schedules))
        self.assertTrue(all(row.start_time.hour < 18 for row in result.schedules))

    def test_heavy_rain_skips_optimizer_irrigation(self):
        WeatherDaily.objects.filter(scheme=self.scheme).update(rainfall_mm=25)

        result = generate_schedule(self.scheme, start_date=self.start_date, days=1)

        self.assertEqual(result.schedules, ())
        self.assertEqual(result.optimized_cost, Decimal("0.00"))
        self.assertGreater(result.baseline_cost, Decimal("0"))

    def test_repeated_generation_replaces_only_pending_schedule_rows(self):
        first = generate_schedule(self.scheme, start_date=self.start_date, days=1)
        second = generate_schedule(self.scheme, start_date=self.start_date, days=1)

        self.assertEqual(len(first.schedules), len(second.schedules))
        self.assertEqual(Schedule.objects.filter(scheme=self.scheme).count(), len(second.schedules))

    def test_missing_forecast_is_reported(self):
        with self.assertRaisesRegex(ScheduleGenerationError, "Missing forecast weather"):
            generate_schedule(self.scheme, start_date=self.start_date + timedelta(days=1), days=1)

    def test_limited_pump_capacity_is_reported_as_unmet_volume(self):
        self.season.area_ha = 1000
        self.season.save(update_fields=["area_ha"])

        result = generate_schedule(self.scheme, start_date=self.start_date, days=1)

        self.assertGreater(result.unmet_volume_m3, Decimal("0"))
        self.assertTrue(result.schedules)
        self.assertLessEqual(
            sum((row.end_time.hour - row.start_time.hour) for row in result.schedules),
            12,
        )
