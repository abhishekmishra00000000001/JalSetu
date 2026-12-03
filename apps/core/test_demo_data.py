"""Acceptance checks for the Phase 1 synthetic demo dataset."""
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from apps.audit.models import PumpLog
from apps.core.models import CropSeason, District, Pump, Scheme
from apps.data_ingest.models import WeatherDaily
from apps.scheduler.services import calculate_daily_demand


class DemoDataCommandTests(TestCase):
    """Ensure seeded demo records are repeatable and include planted cases."""

    end_date = date(2026, 10, 15)

    def seed(self):
        call_command(
            "seed_demo_data",
            end_date=self.end_date,
            stdout=StringIO(),
        )

    def test_creates_repeatable_dataset_with_planted_cases(self):
        self.seed()

        demo_districts = District.objects.filter(code__startswith="DEMO-")
        demo_schemes = Scheme.objects.filter(name__startswith="Demo ")
        self.assertEqual(demo_districts.count(), 3)
        self.assertEqual(demo_schemes.count(), 9)
        self.assertEqual(Pump.objects.filter(scheme__in=demo_schemes).count(), 17)
        self.assertEqual(WeatherDaily.objects.filter(scheme__in=demo_schemes).count(), 810)

        overpump_scheme = demo_schemes.get(name="Demo Mukhiguda Overpumping")
        crop_season = CropSeason.objects.get(scheme=overpump_scheme)
        weather = WeatherDaily.objects.get(scheme=overpump_scheme, date=self.end_date)
        demand = calculate_daily_demand(crop_season, weather)
        pumped = sum(
            (
                log.run_hours * log.pump.rated_discharge_m3h
                for log in PumpLog.objects.filter(
                    pump__scheme=overpump_scheme,
                    date=self.end_date,
                ).select_related("pump")
            ),
        )
        self.assertGreater(pumped, demand.gross_volume_m3 * Decimal("1.5"))

        deficit_scheme = demo_schemes.get(name="Demo Attabira Deficit")
        deficit_pumped = sum(
            (
                log.run_hours * log.pump.rated_discharge_m3h
                for log in PumpLog.objects.filter(
                    pump__scheme=deficit_scheme,
                    date=self.end_date,
                ).select_related("pump")
            ),
        )
        deficit_demand = calculate_daily_demand(
            CropSeason.objects.get(scheme=deficit_scheme),
            WeatherDaily.objects.get(scheme=deficit_scheme, date=self.end_date),
        )
        self.assertLess(
            deficit_pumped,
            deficit_demand.gross_volume_m3 * Decimal("0.25"),
        )

        anomaly_scheme = demo_schemes.get(name="Demo Surada Energy Anomaly")
        anomalous_log = PumpLog.objects.get(
            pump__scheme=anomaly_scheme,
            date=self.end_date,
        )
        self.assertGreater(
            anomalous_log.energy_kwh / anomalous_log.run_hours,
            anomalous_log.pump.rated_power_kw * Decimal("1.3"),
        )

        missing_scheme = demo_schemes.get(name="Demo Chhatrapur Missing Logs")
        missing_start = self.end_date - timedelta(days=2)
        self.assertFalse(
            PumpLog.objects.filter(
                pump__scheme=missing_scheme,
                date__range=(missing_start, self.end_date),
            ).exists()
        )

        log_count = PumpLog.objects.count()
        weather_count = WeatherDaily.objects.count()
        self.seed()
        self.assertEqual(PumpLog.objects.count(), log_count)
        self.assertEqual(WeatherDaily.objects.count(), weather_count)
