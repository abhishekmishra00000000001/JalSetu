"""Tests for core irrigation models."""
from django.test import TestCase

from .models import District, Scheme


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
