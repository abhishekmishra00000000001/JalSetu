"""Configurable thresholds for rule-based pump and water audits."""
from decimal import Decimal
import os


LEAKAGE_PUMPED_TO_NEED_RATIO = Decimal(
    os.getenv("AUDIT_LEAKAGE_PUMPED_TO_NEED_RATIO", "1.5")
)
OVERDRAW_PUMPED_TO_NEED_RATIO = Decimal(
    os.getenv("AUDIT_OVERDRAW_PUMPED_TO_NEED_RATIO", "1.2")
)
TAIL_DEFICIT_RATIO = Decimal(os.getenv("AUDIT_TAIL_DEFICIT_RATIO", "0.20"))
TAIL_DEFICIT_CONSECUTIVE_DAYS = int(
    os.getenv("AUDIT_TAIL_DEFICIT_CONSECUTIVE_DAYS", "2")
)
MISSING_LOG_CONSECUTIVE_DAYS = int(
    os.getenv("AUDIT_MISSING_LOG_CONSECUTIVE_DAYS", "2")
)
PUMP_POWER_HIGH_RATIO = Decimal(os.getenv("AUDIT_PUMP_POWER_HIGH_RATIO", "1.30"))
PUMP_POWER_LOW_RATIO = Decimal(os.getenv("AUDIT_PUMP_POWER_LOW_RATIO", "0.50"))
