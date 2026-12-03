"""Acceptance tests for water balances and audit alert rules."""
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from apps.core.models import CropCoefficient, CropSeason, District, Pump, Scheme
from apps.data_ingest.models import WeatherDaily

from .models import Alert, PumpLog, WaterBalance
from .services import audit_scheme, calculate_water_balance, run_audit


class AuditEngineTests(TestCase):
    def setUp(self):
        self.end_date = timezone.localdate()
        self.start_date = self.end_date - timedelta(days=2)
        district = District.objects.create(
            name="Audit District", code="AUD", latitude=19.9, longitude=83.2,
        )
        self.scheme = Scheme.objects.create(
            name="Audit Scheme",
            district=district,
            latitude=19.9,
            longitude=83.2,
            command_area_ha=10,
        )
        self.pump = Pump.objects.create(
            scheme=self.scheme,
            name="Audit Pump",
            rated_power_kw=10,
            rated_discharge_m3h=20,
            rated_head_m=15,
            install_year=2020,
        )
        self.crop_season = CropSeason.objects.create(
            scheme=self.scheme,
            crop="paddy",
            area_ha=1,
            sowing_date=self.start_date - timedelta(days=5),
            season=CropSeason.Season.KHARIF,
        )
        for stage in CropCoefficient.Stage.values:
            CropCoefficient.objects.create(crop="paddy", stage=stage, kc=1, stage_days=30)
        for offset in range(3):
            day = self.start_date + timedelta(days=offset)
            WeatherDaily.objects.create(
                scheme=self.scheme,
                date=day,
                rainfall_mm=0,
                min_temperature_c=22,
                max_temperature_c=31,
                solar_radiation_mj_m2=18,
                wind_speed_m_s=2,
                relative_humidity_pct=65,
                et0_mm=5,
                is_forecast=False,
            )
            PumpLog.objects.create(
                pump=self.pump,
                date=day,
                run_hours=1,
                energy_kwh=10,
            )

    def test_calculates_period_water_balance(self):
        balance = calculate_water_balance(
            self.scheme,
            period_start=self.start_date,
            period_end=self.end_date,
        )

        self.assertEqual(balance.pumped_m3, Decimal("60.00"))
        self.assertEqual(balance.crop_need_m3, Decimal("250.00"))
        self.assertEqual(balance.delivered_est_m3, Decimal("36.00"))
        self.assertEqual(balance.deficit_m3, Decimal("190.00"))
        self.assertEqual(balance.efficiency_pct, Decimal("60.00"))

    def test_audit_creates_and_refreshes_tail_deficit_alert(self):
        first = audit_scheme(
            self.scheme,
            period_start=self.start_date,
            period_end=self.end_date,
        )
        second = audit_scheme(
            self.scheme,
            period_start=self.start_date,
            period_end=self.end_date,
        )

        self.assertIn(Alert.AlertType.TAIL_END_DEFICIT, {item.type for item in first.alerts})
        self.assertEqual(len(second.alerts), len(first.alerts))
        self.assertEqual(WaterBalance.objects.filter(scheme=self.scheme).count(), 1)
        self.assertEqual(
            Alert.objects.filter(
                scheme=self.scheme,
                type=Alert.AlertType.TAIL_END_DEFICIT,
                resolved=False,
            ).count(),
            1,
        )

    def test_detects_power_anomaly_and_two_missing_days(self):
        PumpLog.objects.filter(pump=self.pump, date=self.start_date).update(energy_kwh=20)
        PumpLog.objects.filter(pump=self.pump, date__gt=self.start_date).delete()

        result = audit_scheme(
            self.scheme,
            period_start=self.start_date,
            period_end=self.end_date,
        )

        self.assertIn(Alert.AlertType.PUMP_ANOMALY, {item.type for item in result.alerts})
        self.assertIn(Alert.AlertType.MISSING_LOG, {item.type for item in result.alerts})

    def test_audit_flags_all_phase_one_planted_cases(self):
        demo_end = date.today()
        call_command("seed_demo_data", end_date=demo_end, stdout=StringIO())
        results = run_audit(
            period_start=demo_end - timedelta(days=4),
            period_end=demo_end,
        )
        found = {
            (result.balance.scheme.name, alert.type)
            for result in results
            for alert in result.alerts
        }

        self.assertIn(("Demo Mukhiguda Overpumping", Alert.AlertType.LEAKAGE), found)
        self.assertIn(("Demo Attabira Deficit", Alert.AlertType.TAIL_END_DEFICIT), found)
        self.assertIn(("Demo Surada Energy Anomaly", Alert.AlertType.PUMP_ANOMALY), found)
        self.assertIn(("Demo Chhatrapur Missing Logs", Alert.AlertType.MISSING_LOG), found)
