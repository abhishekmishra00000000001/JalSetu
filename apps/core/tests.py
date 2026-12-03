"""Tests for core irrigation models."""
from datetime import date, time

from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import CropCoefficient, CropSeason, District, Pump, Scheme, Tariff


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

class CropAndTariffModelTests(TestCase):
    """Tests for crop seasons, coefficients, and tariffs."""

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

    def test_crop_season_belongs_to_scheme(self):
        crop_season = CropSeason.objects.create(
            scheme=self.scheme,
            crop="paddy",
            area_ha=80,
            sowing_date=date(2026, 6, 15),
            season=CropSeason.Season.KHARIF,
        )

        self.assertEqual(self.scheme.crop_seasons.get(pk=crop_season.pk), crop_season)
        self.assertIn("Kharif", str(crop_season))

    def test_crop_coefficient_is_unique_per_crop_stage(self):
        CropCoefficient.objects.create(
            crop="paddy",
            stage=CropCoefficient.Stage.INITIAL,
            kc=1.05,
            stage_days=20,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                CropCoefficient.objects.create(
                    crop="paddy",
                    stage=CropCoefficient.Stage.INITIAL,
                    kc=1.1,
                    stage_days=20,
                )

    def test_tariff_rejects_end_date_before_start_date(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Tariff.objects.create(
                    name="Demo tariff",
                    valid_from=date(2026, 4, 1),
                    valid_to=date(2026, 3, 31),
                    peak_start=time(18, 0),
                    peak_end=time(22, 0),
                    peak_rate=8.5,
                    offpeak_rate=4.2,
                )
