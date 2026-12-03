"""Tests for schedule models."""
from datetime import date, time
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.core.models import District, Pump, Scheme

from .models import Schedule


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
