"""Tests for core irrigation models."""
from django.test import TestCase

from .models import District, Pump, Scheme


class DistrictSchemeModelTests(TestCase):
    """Tests for the district-to-scheme relationship."""

    def test_scheme_belongs_to_district(self):
        district = District.objects.create(
            name="Kalahandi",
            code="KAL",
            latitude=19.9,
            longitude=83.1,
        )
        scheme = Scheme.objects.create(
            name="Mukhiguda Lift",
            district=district,
            latitude=19.7,
            longitude=83.2,
            command_area_ha=125.5,
        )

        self.assertEqual(scheme.district, district)
        self.assertEqual(district.schemes.get(pk=scheme.pk), scheme)
        self.assertEqual(str(scheme), "Mukhiguda Lift (Kalahandi)")

class PumpModelTests(TestCase):
    """Tests for the pump-to-scheme relationship."""

    def test_pump_belongs_to_scheme(self):
        district = District.objects.create(
            name="Bargarh",
            code="BAR",
            latitude=21.3,
            longitude=83.6,
        )
        scheme = Scheme.objects.create(
            name="Attabira Lift",
            district=district,
            latitude=21.34,
            longitude=83.61,
            command_area_ha=220,
        )
        pump = Pump.objects.create(
            scheme=scheme,
            name="Pump 1",
            rated_power_kw=75,
            rated_discharge_m3h=180,
            rated_head_m=24,
            install_year=2018,
        )

        self.assertEqual(pump.scheme, scheme)
        self.assertEqual(scheme.pumps.get(pk=pump.pk), pump)
        self.assertEqual(pump.status, Pump.Status.ACTIVE)
        self.assertEqual(str(pump), "Pump 1 (Attabira Lift)")
