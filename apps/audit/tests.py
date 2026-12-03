"""Tests for audit input models."""
from datetime import date

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.core.models import District, Pump, Scheme

from .models import Alert, PumpLog, WaterBalance


class PumpLogModelTests(TestCase):
    """Tests for pump operation logs."""

    def test_log_belongs_to_pump_and_defaults_to_manual(self):
        district = District.objects.create(
            name="Ganjam",
            code="GAN",
            latitude=19.4,
            longitude=84.8,
        )
        scheme = Scheme.objects.create(
            name="Surada Lift",
            district=district,
            latitude=19.7,
            longitude=84.4,
            command_area_ha=95,
        )
        pump = Pump.objects.create(
            scheme=scheme,
            name="Pump 1",
            rated_power_kw=55,
            rated_discharge_m3h=140,
            rated_head_m=20,
            install_year=2019,
        )
        log = PumpLog.objects.create(
            pump=pump,
            date=date(2026, 12, 1),
            run_hours=6.5,
            energy_kwh=357.5,
        )

        self.assertEqual(log.pump, pump)
        self.assertEqual(pump.logs.get(pk=log.pk), log)
        self.assertEqual(log.source, PumpLog.Source.MANUAL)
        self.assertIsNone(log.canal_level_m)
        self.assertEqual(str(log), "Pump 1 log — 2026-12-01")


class WaterBalanceModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        district = District.objects.create(
            name="Ganjam", code="GAN", latitude=19.4, longitude=84.8,
        )
        scheme = Scheme.objects.create(
            name="Surada Lift",
            district=district,
            latitude=19.7,
            longitude=84.4,
            command_area_ha=95,
        )
        cls.balance_fields = {
            "scheme": scheme,
            "period_start": date(2026, 12, 1),
            "period_end": date(2026, 12, 7),
            "pumped_m3": 1000,
            "crop_need_m3": 900,
            "effective_rain_m3": 50,
            "delivered_est_m3": 800,
            "efficiency_pct": 80,
            "deficit_m3": 50,
        }

    def test_balance_belongs_to_scheme(self):
        balance = WaterBalance.objects.create(**self.balance_fields)
        scheme = self.balance_fields["scheme"]

        self.assertEqual(balance.scheme, scheme)
        self.assertEqual(scheme.water_balances.get(), balance)

    def test_database_rejects_end_before_start(self):
        invalid_fields = {**self.balance_fields, "period_end": date(2026, 11, 30)}

        with self.assertRaises(IntegrityError), transaction.atomic():
            WaterBalance.objects.create(**invalid_fields)

    def test_database_rejects_duplicate_scheme_and_period(self):
        WaterBalance.objects.create(**self.balance_fields)

        with self.assertRaises(IntegrityError), transaction.atomic():
            WaterBalance.objects.create(**self.balance_fields)

class AlertModelTests(TestCase):
    """Tests for alert targets and validation."""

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
        self.pump = Pump.objects.create(
            scheme=self.scheme,
            name="Pump 1",
            rated_power_kw=55,
            rated_discharge_m3h=140,
            rated_head_m=20,
            install_year=2019,
        )

    def test_alert_can_target_pump_and_defaults_to_unresolved(self):
        alert = Alert.objects.create(
            scheme=self.scheme,
            pump=self.pump,
            type=Alert.AlertType.PUMP_ANOMALY,
            severity=Alert.Severity.WARNING,
            message="Energy use is above the rated draw.",
            suggested_action="Inspect Pump 1.",
        )

        self.assertFalse(alert.resolved)
        self.assertEqual(self.pump.alerts.get(pk=alert.pk), alert)
        self.assertEqual(str(alert), "Pump anomaly — Pump 1")

    def test_alert_requires_a_scheme_or_pump(self):
        alert = Alert(
            type=Alert.AlertType.MISSING_LOG,
            severity=Alert.Severity.INFO,
            message="No operator log was received.",
        )

        with self.assertRaises(ValidationError):
            alert.full_clean()

    def test_alert_rejects_pump_from_another_scheme(self):
        other_scheme = Scheme.objects.create(
            name="Attabira Lift",
            district=self.scheme.district,
            latitude=21.34,
            longitude=83.61,
            command_area_ha=220,
        )
        alert = Alert(
            scheme=other_scheme,
            pump=self.pump,
            type=Alert.AlertType.PUMP_ANOMALY,
            severity=Alert.Severity.WARNING,
            message="Pump belongs to another scheme.",
        )

        with self.assertRaises(ValidationError):
            alert.full_clean()
