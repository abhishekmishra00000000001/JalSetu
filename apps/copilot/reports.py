"""Deterministic, PDF-ready Markdown water-audit reports."""
from collections import Counter
from decimal import Decimal

from django.utils import timezone

from apps.audit.models import Alert
from apps.core.models import Scheme

from .tools import CopilotToolError, _balance_rows, _district, _loss, _period_dates


def build_audit_report(*, scheme_id: int | None, district: str | None, period: str = "month") -> dict:
    """Create an evidence-based report without generating values absent from the database."""
    if bool(scheme_id) == bool(district):
        raise CopilotToolError("Provide exactly one of scheme_id or district.")
    start, end = _period_dates(period)
    selected_district = _district(district) if district else None
    schemes = Scheme.objects.select_related("district")
    if scheme_id:
        schemes = schemes.filter(pk=scheme_id)
        if not schemes.exists():
            raise CopilotToolError(f"Scheme {scheme_id} was not found.")
        scope = schemes.first().name
    else:
        schemes = schemes.filter(district=selected_district)
        scope = selected_district.name
    scheme_ids = list(schemes.values_list("id", flat=True))
    balances = _balance_rows(start, end, district=selected_district, scheme_id=scheme_id)
    total_pumped = sum((Decimal(str(item.pumped_m3)) for item in balances), Decimal("0"))
    total_need = sum((Decimal(str(item.crop_need_m3)) for item in balances), Decimal("0"))
    total_delivered = sum((Decimal(str(item.delivered_est_m3)) for item in balances), Decimal("0"))
    total_deficit = sum((Decimal(str(item.deficit_m3)) for item in balances), Decimal("0"))
    total_loss = sum((_loss(item) for item in balances), Decimal("0"))
    average_efficiency = (
        sum((Decimal(str(item.efficiency_pct)) for item in balances), Decimal("0")) / len(balances)
        if balances else None
    )

    alert_query = Alert.objects.filter(
        scheme_id__in=scheme_ids,
        created_at__date__range=(start, end),
    ).select_related("scheme", "pump")
    severity_counts = Counter(alert_query.filter(resolved=False).values_list("severity", flat=True))
    alerts = list(alert_query.order_by("-created_at")[:15])
    ranked = sorted(balances, key=_loss, reverse=True)[:5]

    lines = [
        "# JalSetu Water Audit Report",
        "",
        f"- **Scope:** {scope}",
        f"- **Period:** {start.isoformat()} to {end.isoformat()}",
        f"- **Generated:** {timezone.localtime():%Y-%m-%d %H:%M %Z}",
        "",
        "## Summary",
    ]
    if balances:
        lines.extend([
            f"- Schemes with a saved audit balance: {len(balances)}",
            f"- Pumped estimate: {total_pumped:,.2f} m³",
            f"- Crop need: {total_need:,.2f} m³",
            f"- Estimated delivered volume: {total_delivered:,.2f} m³",
            f"- Estimated possible loss: {total_loss:,.2f} m³",
            f"- Recorded deficit: {total_deficit:,.2f} m³",
            f"- Average recorded efficiency: {average_efficiency:.2f}%",
        ])
    else:
        lines.append("No saved water-balance audits overlap this period. Run `python manage.py run_audit` to calculate them.")
    lines.extend([
        "",
        "## Open alerts",
        f"- Critical: {severity_counts.get(Alert.Severity.CRITICAL, 0)}",
        f"- Warning: {severity_counts.get(Alert.Severity.WARNING, 0)}",
        f"- Info: {severity_counts.get(Alert.Severity.INFO, 0)}",
        "",
        "## Highest estimated losses",
    ])
    if ranked:
        lines.extend([
            "| Scheme | District | Estimated loss (m³) | Efficiency | Deficit (m³) |",
            "|---|---|---:|---:|---:|",
        ])
        lines.extend(
            f"| {item.scheme.name} | {item.scheme.district.name} | {_loss(item):,.2f} | {item.efficiency_pct}% | {item.deficit_m3:,.2f} |"
            for item in ranked
        )
    else:
        lines.append("No balances are available for ranking.")
    lines.extend(["", "## Alert details"])
    if alerts:
        lines.extend(
            f"- **{item.severity.upper()} · {item.get_type_display()} · {item.scheme.name if item.scheme_id else 'General'}**"
            f" — {item.message} {'(resolved)' if item.resolved else ''}"
            for item in alerts
        )
    else:
        lines.append("No alerts were created during this period.")
    lines.extend([
        "",
        "## Interpretation and limits",
        "Pumped volume is estimated from pump-log run hours multiplied by rated discharge. Possible loss is estimated as pumped volume minus estimated delivered volume; it is not a confirmed leak. Schedule and audit results are advisory and should be checked against field readings before action.",
    ])
    return {
        "scope": scope,
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "markdown": "\n".join(lines),
        "balance_count": len(balances),
        "alert_count": sum(severity_counts.values()),
    }
