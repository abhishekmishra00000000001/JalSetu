"""Tests for audit input models."""
from datetime import date

from django.test import TestCase

from apps.core.models import District, Pump, Scheme

from .models import PumpLog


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
