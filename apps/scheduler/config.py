"""Configurable defaults for scheduler calculations."""
from decimal import Decimal
import os


DEFAULT_CONVEYANCE_EFFICIENCY = Decimal("0.60")
EFFECTIVE_RAINFALL_THRESHOLD_MM = Decimal("5.00")
EFFECTIVE_RAINFALL_FACTOR = Decimal("0.80")
SCHEDULER_OPERATING_START_HOUR = int(os.getenv("SCHEDULER_OPERATING_START_HOUR", "6"))
SCHEDULER_OPERATING_END_HOUR = int(os.getenv("SCHEDULER_OPERATING_END_HOUR", "22"))
SCHEDULER_MAX_HOURS_PER_PUMP_PER_DAY = int(
    os.getenv("SCHEDULER_MAX_HOURS_PER_PUMP_PER_DAY", "12")
)
SCHEDULER_HEAVY_RAIN_THRESHOLD_MM = Decimal(
    os.getenv("SCHEDULER_HEAVY_RAIN_THRESHOLD_MM", "20")
)
# Penalizes unmet demand so the solver only leaves a shortfall when pump
# capacity or configured operating limits make the full target impossible.
SCHEDULER_UNMET_DEMAND_PENALTY = Decimal("10000000")
