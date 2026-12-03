"""Load concise reference notes used by the copilot's knowledge search."""
from django.core.management.base import BaseCommand

from apps.copilot.models import KnowledgeDoc


KNOWLEDGE = {
    "Water audit estimates and limits": """The audit estimates pumped volume from pump-log run hours multiplied by the pump's rated discharge. It compares this estimate with crop demand and effective rainfall to calculate estimated delivery, efficiency, and deficit. Estimated loss is pumped volume minus estimated delivered volume when positive. These are screening estimates, not meter readings or proof of leakage. Field staff should inspect records and equipment before taking action.""",
    "Audit alert review guide": """Possible leakage and overdraw alerts are generated when pumped estimates are high relative to crop need. Tail-end deficit alerts indicate a repeated shortfall. Missing-log alerts mean expected operator readings were absent. Pump anomaly alerts in this MVP use rated-power sanity checks on energy per run hour; a statistical detector is not active. Review the suggested action and recent field readings; an alert is advisory.""",
    "Crop water demand assumptions": """The scheduler estimates crop evapotranspiration as ETc = Kc × ET0. It chooses a crop coefficient from crop growth stage and uses effective rainfall to reduce net irrigation need. Millimetres over hectares are converted to cubic metres, then adjusted for a configured conveyance efficiency. Missing crop, weather, or coefficient data can limit or prevent a reliable estimate.""",
    "Pump schedule and operator safety": """The optimizer creates a proposed schedule using estimated water demand, pump discharge and power ratings, weather forecasts, operating-hour limits, and electricity tariffs. It compares estimated cost with a simple baseline. Schedule rows are advisory only and do not control pumps or contact operators. An operator must review local conditions and make the final decision.""",
    "Demo data and field interpretation": """The local demo dataset is synthetic and includes planted cases for high pumping, deficit, abnormal energy use, and missing logs. Do not interpret demo scheme values as official measurements. Real flow meters, verified crop areas, local weather, and tariff data would improve accuracy.""",
}


class Command(BaseCommand):
    help = "Create any missing default JalSetu copilot reference documents."

    def handle(self, *args, **options):
        created = skipped = 0
        for title, content in KNOWLEDGE.items():
            _, was_created = KnowledgeDoc.objects.get_or_create(
                title=title,
                defaults={"content": content},
            )
            if was_created:
                created += 1
            else:
                skipped += 1
        self.stdout.write(self.style.SUCCESS(f"Knowledge documents ready: {created} created, {skipped} already present."))
