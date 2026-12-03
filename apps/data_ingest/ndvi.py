"""Optional vegetation-index interface; remote sensing is not required for MVP."""
from dataclasses import dataclass
from datetime import date
from typing import Protocol


@dataclass(frozen=True)
class NDVIReading:
    """Normalized NDVI value for one scheme and observation date."""

    date: date
    value: float


class NDVIProvider(Protocol):
    """Interface for future Sentinel or Earth Engine NDVI providers."""

    def fetch(self, scheme, start_date: date, end_date: date) -> list[NDVIReading]:
        """Return readings for the requested scheme and period."""
        ...


class SentinelNDVIStub:
    """No-network placeholder that keeps satellite data optional."""

    def fetch(self, scheme, start_date: date, end_date: date) -> list[NDVIReading]:
        """Return no readings until a satellite provider is configured."""
        return []
