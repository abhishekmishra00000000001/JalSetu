"""Read-only copilot data-tool and deterministic fallback tests."""
from datetime import timedelta, time
from decimal import Decimal

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.audit.models import Alert, WaterBalance
from apps.core.models import District, Pump, Scheme
from apps.scheduler.models import Schedule, ScheduleRun

from .models import KnowledgeDoc
from .services import answer_question
from .tools import (
    CopilotToolError,
    compare_to_baseline,
    find_schemes,
    get_schedule,
    get_scheme_summary,
    list_open_alerts,
    rank_schemes_by_loss,
    search_knowledge,
    tool_chart,
)


class CopilotToolTests(TestCase):
    def setUp(self):
        today = timezone.localdate()
        self.start = today - timedelta(days=6)
        self.district = District.objects.create(
            name="Kalahandi", code="KAL", latitude=19.7, longitude=83.1,
        )
        self.scheme = Scheme.objects.create(
            name="Mukhiguda Lift", district=self.district,
            latitude=19.7, longitude=83.1, command_area_ha=20,
        )
        self.other_scheme = Scheme.objects.create(
            name="Karlapat East", district=self.district,
            latitude=19.8, longitude=83.2, command_area_ha=12,
        )
        self.pump = Pump.objects.create(
            scheme=self.scheme, name="Pump 1", rated_power_kw=20,
            rated_discharge_m3h=40, rated_head_m=18, install_year=2020,
        )
        Pump.objects.create(
            scheme=self.other_scheme, name="Pump 1", rated_power_kw=10,
            rated_discharge_m3h=30, rated_head_m=15, install_year=2021,
        )
        WaterBalance.objects.create(
            scheme=self.scheme, period_start=self.start, period_end=today,
            pumped_m3=500, crop_need_m3=300, effective_rain_m3=20,
            delivered_est_m3=200, efficiency_pct=40, deficit_m3=100,
        )
        WaterBalance.objects.create(
            scheme=self.other_scheme, period_start=self.start, period_end=today,
            pumped_m3=200, crop_need_m3=180, effective_rain_m3=10,
            delivered_est_m3=150, efficiency_pct=75, deficit_m3=30,
        )
        Alert.objects.create(
            scheme=self.scheme, pump=self.pump, type=Alert.AlertType.LEAKAGE,
            severity=Alert.Severity.CRITICAL, message="Possible high loss.",
            suggested_action="Inspect the pump.",
        )
        Schedule.objects.create(
            scheme=self.scheme, pump=self.pump, date=today + timedelta(days=1),
            start_time=time(6), end_time=time(8), planned_volume_m3=80,
            planned_cost=20, reason="Off-peak tariff.",
        )
        ScheduleRun.objects.create(
            scheme=self.scheme, period_start=today, period_end=today + timedelta(days=6),
            optimized_cost=Decimal("200"), baseline_cost=Decimal("300"),
            savings_pct=Decimal("33.33"), unmet_volume_m3=Decimal("0"),
        )
        KnowledgeDoc.objects.create(
            title="Leakage audit SOP",
            content="Compare pumped volume with estimated delivery and inspect the pump before concluding there is leakage.",
        )

    def test_scheme_search_and_summary_return_database_values(self):
        found = find_schemes("Mukhiguda")
        summary = get_scheme_summary(self.scheme.pk, "week")
        self.assertEqual(found["results"][0]["scheme_id"], self.scheme.pk)
        self.assertEqual(summary["balance"]["loss_estimate_m3"], "300.00")
        self.assertEqual(summary["balance"]["efficiency_pct"], "40.00")

    def test_rank_filters_district_and_produces_chart_payload(self):
        result = rank_schemes_by_loss("KAL", "week", 5)
        self.assertEqual(result["results"][0]["scheme"], self.scheme.name)
        self.assertEqual(result["results"][0]["loss_estimate_m3"], "300.00")
        chart = tool_chart("rank_schemes_by_loss", result)
        self.assertEqual(chart["data"][0]["value"], 300)

    def test_alert_query_filters_open_severity(self):
        result = list_open_alerts("Kalahandi", "critical")
        self.assertEqual(len(result["results"]), 1)
        self.assertEqual(result["results"][0]["scheme"], self.scheme.name)
        with self.assertRaises(CopilotToolError):
            list_open_alerts(severity="urgent")

    def test_schedule_and_baseline_tools_return_saved_rows(self):
        today = timezone.localdate()
        schedule = get_schedule(self.scheme.pk, (today + timedelta(days=1)).isoformat())
        baseline = compare_to_baseline(self.scheme.pk, "week")
        self.assertEqual(schedule["results"][0]["pump"], self.pump.name)
        self.assertEqual(baseline["result"]["estimated_savings"], "100.00")
        self.assertEqual(tool_chart("compare_to_baseline", baseline)["data"][0]["value"], 300)

    def test_knowledge_search_returns_matching_document(self):
        result = search_knowledge("what should I do for a possible leakage?")
        self.assertEqual(result["results"][0]["title"], "Leakage audit SOP")

    @override_settings(LLM_PROVIDER="anthropic", ANTHROPIC_API_KEY="")
    def test_offline_fallback_answers_common_questions_from_safe_tools(self):
        result = answer_question("Which schemes in Kalahandi lost the most water this week?")
        self.assertEqual(result["mode"], "offline")
        self.assertIn("Mukhiguda Lift", result["answer"])
        self.assertIn("300", result["answer"])
        self.assertIsNotNone(result["chart"])

    @override_settings(LLM_PROVIDER="anthropic", ANTHROPIC_API_KEY="")
    def test_offline_fallback_handles_an_odia_question(self):
        result = answer_question("Kalahandi ରେ କେଉଁ ଯୋଜନାରେ ଅଧିକ ଜଳ କ୍ଷୟ?")
        self.assertIn("Mukhiguda Lift", result["answer"])
        self.assertIn("କ୍ଷୟ", result["answer"])
