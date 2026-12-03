"""Create repeatable demo records for the JalSetu Phase 1 workflow."""
from datetime import date, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.audit.models import PumpLog
from apps.core.models import (
    CropCoefficient,
    CropSeason,
    District,
    Pump,
    Scheme,
    Tariff,
)
from apps.data_ingest.models import WeatherDaily


DISTRICTS = (
    {"name": "Demo Kalahandi", "code": "DEMO-KAL", "latitude": "19.91", "longitude": "83.16"},
    {"name": "Demo Bargarh", "code": "DEMO-BAR", "latitude": "21.33", "longitude": "83.62"},
    {"name": "Demo Ganjam", "code": "DEMO-GAN", "latitude": "19.38", "longitude": "84.88"},
)

# Each entry has a stable scheme name, area, coordinates, pump ratings, and
# an optional planted scenario used by the Phase 1 dashboard/demo.
SCHEMES = (
    {"district": "DEMO-KAL", "name": "Demo Mukhiguda Overpumping", "area": "20", "lat": "19.72", "lon": "83.24", "pumps": [("P1", "75", "400")], "scenario": "overpumping"},
    {"district": "DEMO-KAL", "name": "Demo Junagarh North", "area": "70", "lat": "19.86", "lon": "82.93", "pumps": [("P1", "55", "180"), ("P2", "55", "180")], "scenario": "normal"},
    {"district": "DEMO-KAL", "name": "Demo Karlapat East", "area": "110", "lat": "19.68", "lon": "83.42", "pumps": [("P1", "75", "200"), ("P2", "75", "200"), ("P3", "45", "120")], "scenario": "normal"},
    {"district": "DEMO-BAR", "name": "Demo Attabira Deficit", "area": "120", "lat": "21.19", "lon": "83.58", "pumps": [("P1", "45", "150"), ("P2", "45", "150")], "scenario": "deficit"},
    {"district": "DEMO-BAR", "name": "Demo Padampur Main", "area": "90", "lat": "20.98", "lon": "83.07", "pumps": [("P1", "55", "180"), ("P2", "55", "180")], "scenario": "normal"},
    {"district": "DEMO-BAR", "name": "Demo Bheden Canal", "area": "55", "lat": "21.07", "lon": "83.80", "pumps": [("P1", "37", "110")], "scenario": "normal"},
    {"district": "DEMO-GAN", "name": "Demo Surada Energy Anomaly", "area": "75", "lat": "19.76", "lon": "84.43", "pumps": [("P1", "55", "180")], "scenario": "energy_anomaly"},
    {"district": "DEMO-GAN", "name": "Demo Rushikulya West", "area": "85", "lat": "19.52", "lon": "84.78", "pumps": [("P1", "55", "180"), ("P2", "55", "180"), ("P3", "37", "110")], "scenario": "normal"},
    {"district": "DEMO-GAN", "name": "Demo Chhatrapur Missing Logs", "area": "45", "lat": "19.36", "lon": "84.98", "pumps": [("P1", "37", "110"), ("P2", "37", "110")], "scenario": "missing_logs"},
)

STAGES = (
    (CropCoefficient.Stage.INITIAL, "0.60", 20),
    (CropCoefficient.Stage.DEVELOPMENT, "1.00", 30),
    (CropCoefficient.Stage.MID_SEASON, "1.20", 45),
    (CropCoefficient.Stage.LATE_SEASON, "0.90", 25),
)


class Command(BaseCommand):
    help = "Create or refresh the repeatable Phase 1 demo dataset."

    def add_arguments(self, parser):
        parser.add_argument(
            "--end-date",
            type=date.fromisoformat,
            default=date.today(),
            help="Last date to generate (YYYY-MM-DD; defaults to today).",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        end_date = options["end_date"]
        if end_date is None:
            raise CommandError("--end-date must use YYYY-MM-DD format.")
        start_date = end_date - timedelta(days=89)

        districts = {}
        for item in DISTRICTS:
            district, _ = District.objects.update_or_create(
                code=item["code"],
                defaults={key: value for key, value in item.items() if key != "code"},
            )
            districts[item["code"]] = district

        CropCoefficient.objects.update_or_create(
            crop="paddy",
            stage=CropCoefficient.Stage.INITIAL,
            defaults={"kc": STAGES[0][1], "stage_days": STAGES[0][2]},
        )
        for stage, kc, days in STAGES[1:]:
            CropCoefficient.objects.update_or_create(
                crop="paddy",
                stage=stage,
                defaults={"kc": kc, "stage_days": days},
            )

        Tariff.objects.update_or_create(
            name="JalSetu Demo Tariff",
            defaults={
                "valid_from": end_date - timedelta(days=365),
                "valid_to": end_date + timedelta(days=365),
                "peak_start": "18:00",
                "peak_end": "22:00",
                "peak_rate": "8.50",
                "offpeak_rate": "4.20",
            },
        )

        seeded_pumps = []
        schemes = {}
        for spec in SCHEMES:
            scheme, _ = Scheme.objects.update_or_create(
                district=districts[spec["district"]],
                name=spec["name"],
                defaults={
                    "latitude": spec["lat"],
                    "longitude": spec["lon"],
                    "command_area_ha": spec["area"],
                    "source_type": Scheme.SourceType.RIVER,
                    "operator_name": "Demo Operator",
                    "operator_phone": "0000000000",
                    "preferred_language": Scheme.Language.ENGLISH,
                },
            )
            schemes[spec["name"]] = scheme
            CropSeason.objects.update_or_create(
                scheme=scheme,
                crop="paddy",
                season=CropSeason.Season.KHARIF,
                defaults={
                    "area_ha": spec["area"],
                    "sowing_date": end_date - timedelta(days=120),
                },
            )
            for index, (suffix, power, discharge) in enumerate(spec["pumps"], start=1):
                pump, _ = Pump.objects.update_or_create(
                    scheme=scheme,
                    name=f"Demo Pump {suffix}",
                    defaults={
                        "rated_power_kw": power,
                        "rated_discharge_m3h": discharge,
                        "rated_head_m": "24",
                        "install_year": 2018 + (index % 6),
                        "status": Pump.Status.ACTIVE,
                    },
                )
                seeded_pumps.append((pump, spec["scenario"], index))

        pump_ids = [pump.pk for pump, _, _ in seeded_pumps]
        # Only replace logs belonging to these demo pumps in the generated window.
        PumpLog.objects.filter(
            pump_id__in=pump_ids,
            date__range=(start_date, end_date),
        ).delete()

        for scheme in schemes.values():
            for day_index in range(90):
                record_date = start_date + timedelta(days=day_index)
                WeatherDaily.objects.update_or_create(
                    scheme=scheme,
                    date=record_date,
                    is_forecast=False,
                    defaults={
                        "rainfall_mm": "18.00" if day_index % 11 == 0 else "0.00",
                        "min_temperature_c": str(21 + day_index % 3),
                        "max_temperature_c": str(31 + day_index % 4),
                        "solar_radiation_mj_m2": str(18 + day_index % 5),
                        "wind_speed_m_s": str(1.2 + (day_index % 4) / 10),
                        "relative_humidity_pct": str(55 + day_index % 15),
                        "et0_mm": str(Decimal("4.80") + Decimal(day_index % 3) / 10),
                    },
                )

        for pump, scenario, pump_index in seeded_pumps:
            for day_index in range(90):
                record_date = start_date + timedelta(days=day_index)
                if scenario == "missing_logs" and day_index >= 87:
                    continue
                run_hours = Decimal(4 + (day_index + pump_index) % 3)
                energy_factor = Decimal("0.82")
                if scenario == "overpumping":
                    run_hours = Decimal("10.00") if day_index == 89 else Decimal("4.00")
                elif scenario == "deficit":
                    run_hours = Decimal("2.00")
                elif scenario == "energy_anomaly" and day_index == 89:
                    energy_factor = Decimal("1.60")
                rated_power_kw = Decimal(str(pump.rated_power_kw))
                energy = rated_power_kw * run_hours * energy_factor
                PumpLog.objects.create(
                    pump=pump,
                    date=record_date,
                    run_hours=run_hours,
                    energy_kwh=energy,
                    canal_level_m=Decimal("1.80"),
                    source=PumpLog.Source.MANUAL,
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded 3 demo districts, 9 schemes, {len(seeded_pumps)} pumps, "
                f"and 90 days of weather/log data through {end_date}."
            )
        )
