"""REST endpoints for schemes, schedules, audits, and operator logs."""
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import authenticate, login, logout
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import Alert, PumpLog, WaterBalance
from apps.audit.services import AuditError, calculate_water_balance
from apps.core.models import District, OperatorAssignment, Scheme
from apps.scheduler.models import Schedule, ScheduleRun
from apps.scheduler.optimizer import ScheduleGenerationError, generate_schedule

from .permissions import (
    IsOfficialOrAdmin,
    IsOfficialOrAdminReadOnly,
    has_role,
    is_admin,
    is_official,
)
from .serializers import (
    AlertSerializer,
    DistrictSerializer,
    PumpLogSerializer,
    ScheduleSerializer,
    SchemeSerializer,
    WaterBalanceSerializer,
)

ZERO = Decimal("0")


@ensure_csrf_cookie
def csrf_cookie(request):
    """Set the CSRF cookie needed by the browser session login flow."""
    return JsonResponse({"detail": "CSRF cookie set."})


@method_decorator(csrf_protect, name="dispatch")
class SessionView(APIView):
    """Expose the current browser session and a small session login/logout API."""

    permission_classes = []

    @staticmethod
    def user_payload(user):
        return {
            "id": user.pk,
            "username": user.get_username(),
            "is_authenticated": user.is_authenticated,
            "roles": list(user.groups.values_list("name", flat=True)),
            "is_staff": user.is_staff,
        }

    def get(self, request):
        if not request.user.is_authenticated:
            return Response({"is_authenticated": False})
        return Response(self.user_payload(request.user))

    def post(self, request):
        action = request.data.get("action", "login")
        if action == "logout":
            logout(request)
            return Response({"is_authenticated": False})
        username = request.data.get("username", "")
        password = request.data.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user is None:
            return Response(
                {"detail": "Username or password is incorrect."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        login(request, user)
        return Response(self.user_payload(user))


class DistrictViewSet(viewsets.ReadOnlyModelViewSet):
    """List districts and scheme counts."""

    queryset = District.objects.annotate(scheme_total=Count("schemes")).order_by("name")
    serializer_class = DistrictSerializer


class SchemeViewSet(viewsets.ReadOnlyModelViewSet):
    """List or inspect schemes, optionally filtered by district."""

    queryset = Scheme.objects.select_related("district").prefetch_related("pumps")
    serializer_class = SchemeSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        district_id = self.request.query_params.get("district")
        if district_id:
            if not district_id.isdigit():
                raise ValidationError({"district": "Must be a district ID."})
            queryset = queryset.filter(district_id=district_id)
        return queryset


class SchemeScheduleView(APIView):
    """List schedules or generate a cost-aware schedule for one scheme."""

    permission_classes = [IsOfficialOrAdminReadOnly]

    def get(self, request, scheme_id: int):
        get_object_or_404(Scheme, pk=scheme_id)
        queryset = Schedule.objects.filter(scheme_id=scheme_id).select_related("pump")
        start_value = request.query_params.get("from")
        end_value = request.query_params.get("to")
        try:
            if start_value:
                queryset = queryset.filter(date__gte=date.fromisoformat(start_value))
            if end_value:
                queryset = queryset.filter(date__lte=date.fromisoformat(end_value))
        except ValueError as exc:
            raise ValidationError("Date filters must use YYYY-MM-DD format.") from exc
        return Response(ScheduleSerializer(queryset, many=True).data)

    def post(self, request, scheme_id: int):
        scheme = get_object_or_404(Scheme, pk=scheme_id)
        try:
            start_date = date.fromisoformat(
                request.data.get("start_date", timezone.localdate().isoformat()),
            )
            days = int(request.data.get("days", 7))
            result = generate_schedule(scheme, start_date=start_date, days=days)
        except (TypeError, ValueError, ScheduleGenerationError) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            {
                "scheme_id": result.scheme_id,
                "start_date": result.start_date,
                "end_date": result.end_date,
                "optimized_cost": result.optimized_cost,
                "baseline_cost": result.baseline_cost,
                "savings_pct": result.savings_pct,
                "unmet_volume_m3": result.unmet_volume_m3,
                "schedules": ScheduleSerializer(result.schedules, many=True).data,
            },
            status=status.HTTP_201_CREATED,
        )


class SchemeWaterBalanceView(APIView):
    """List or calculate a scheme's balance for a month/week/date period."""

    permission_classes = [IsOfficialOrAdmin]

    def get(self, request, scheme_id: int):
        scheme = get_object_or_404(Scheme, pk=scheme_id)
        today = timezone.localdate()
        period = request.query_params.get("period", "month")
        if period == "week":
            start, end = today - timedelta(days=6), today
        elif period == "month":
            start, end = today - timedelta(days=29), today
        else:
            try:
                month_start = date.fromisoformat(f"{period}-01")
                start = month_start
                end = month_start.replace(day=monthrange(month_start.year, month_start.month)[1])
            except ValueError as exc:
                raise ValidationError({"period": "Use week, month, or YYYY-MM."}) from exc

        start_value = request.query_params.get("from")
        end_value = request.query_params.get("to")
        try:
            if start_value:
                start = date.fromisoformat(start_value)
            if end_value:
                end = date.fromisoformat(end_value)
        except ValueError as exc:
            raise ValidationError("Date filters must use YYYY-MM-DD format.") from exc
        if end < start:
            raise ValidationError("The end date must be on or after the start date.")

        try:
            balance = calculate_water_balance(
                scheme,
                period_start=start,
                period_end=end,
            )
        except AuditError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(WaterBalanceSerializer(balance).data)


class AlertListView(APIView):
    """List alerts with district, severity, type, and resolved filters."""

    permission_classes = [IsOfficialOrAdmin]

    def get(self, request):
        queryset = Alert.objects.select_related("scheme", "pump", "scheme__district")
        district = request.query_params.get("district")
        severity = request.query_params.get("severity")
        resolved = request.query_params.get("resolved")
        alert_type = request.query_params.get("type")
        if district:
            if not district.isdigit():
                raise ValidationError({"district": "Must be a district ID."})
            queryset = queryset.filter(scheme__district_id=district)
        if severity:
            if severity not in Alert.Severity.values:
                raise ValidationError({"severity": "Unknown alert severity."})
            queryset = queryset.filter(severity=severity)
        if alert_type:
            if alert_type not in Alert.AlertType.values:
                raise ValidationError({"type": "Unknown alert type."})
            queryset = queryset.filter(type=alert_type)
        if resolved is not None:
            if resolved.lower() not in {"true", "false"}:
                raise ValidationError({"resolved": "Use true or false."})
            queryset = queryset.filter(resolved=resolved.lower() == "true")
        return Response(AlertSerializer(queryset, many=True).data)


class AlertResolveView(APIView):
    """Resolve an alert after an official has reviewed it."""

    permission_classes = [IsOfficialOrAdmin]

    def post(self, request, alert_id: int):
        alert = get_object_or_404(Alert, pk=alert_id)
        if not alert.resolved:
            alert.resolved = True
            alert.save(update_fields=("resolved",))
        return Response(AlertSerializer(alert).data)


class PumpLogViewSet(viewsets.ModelViewSet):
    """Read permitted pump logs and accept readings from assigned operators."""

    serializer_class = PumpLogSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = PumpLog.objects.select_related("pump", "pump__scheme")
        user = self.request.user
        if is_admin(user) or is_official(user):
            pass
        elif has_role(user, "operator"):
            scheme_ids = OperatorAssignment.objects.filter(
                user=user,
                is_active=True,
            ).values_list("scheme_id", flat=True)
            queryset = queryset.filter(pump__scheme_id__in=scheme_ids)
        else:
            return queryset.none()

        scheme_id = self.request.query_params.get("scheme_id")
        if scheme_id:
            if not scheme_id.isdigit() or int(scheme_id) < 1:
                raise ValidationError({"scheme_id": "Must be a positive scheme ID."})
            queryset = queryset.filter(pump__scheme_id=int(scheme_id))

        start_value = self.request.query_params.get("from")
        end_value = self.request.query_params.get("to")
        try:
            start = date.fromisoformat(start_value) if start_value else None
            end = date.fromisoformat(end_value) if end_value else None
        except ValueError as exc:
            raise ValidationError("Date filters must use YYYY-MM-DD.") from exc
        if start:
            queryset = queryset.filter(date__gte=start)
        if end:
            queryset = queryset.filter(date__lte=end)
        if start and end and end < start:
            raise ValidationError("The end date must be on or after the start date.")
        return queryset

    def perform_create(self, serializer):
        user = self.request.user
        pump = serializer.validated_data["pump"]
        allowed = is_admin(user) or (
            has_role(user, "operator")
            and OperatorAssignment.objects.filter(
                user=user,
                scheme=pump.scheme,
                is_active=True,
            ).exists()
        )
        if not allowed:
            raise PermissionDenied("You are not assigned to this pump's scheme.")
        serializer.save()


class DashboardSummaryView(APIView):
    """Return dashboard totals, recent savings, and schemes with greatest loss."""

    permission_classes = [IsOfficialOrAdmin]

    def get(self, request):
        today = timezone.localdate()
        balances = WaterBalance.objects.select_related("scheme", "scheme__district").order_by(
            "scheme_id", "-period_end", "-id",
        )
        latest_balances = {}
        for balance in balances:
            latest_balances.setdefault(balance.scheme_id, balance)
        top_losses = sorted(
            (
                {
                    "scheme_id": balance.scheme_id,
                    "scheme": balance.scheme.name,
                    "district": balance.scheme.district.name,
                    "loss_estimate_m3": max(
                        Decimal(str(balance.pumped_m3))
                        - Decimal(str(balance.delivered_est_m3)),
                        ZERO,
                    ),
                    "efficiency_pct": balance.efficiency_pct,
                }
                for balance in latest_balances.values()
            ),
            key=lambda row: row["loss_estimate_m3"],
            reverse=True,
        )[:5]
        scheme_performance = [
            {
                "scheme_id": balance.scheme_id,
                "scheme": balance.scheme.name,
                "district": balance.scheme.district.name,
                "district_id": balance.scheme.district_id,
                "loss_estimate_m3": max(
                    Decimal(str(balance.pumped_m3))
                    - Decimal(str(balance.delivered_est_m3)),
                    ZERO,
                ),
                "efficiency_pct": balance.efficiency_pct,
            }
            for balance in latest_balances.values()
        ]

        recent_runs = ScheduleRun.objects.filter(
            period_end__gte=today - timedelta(days=30),
        ).order_by("scheme_id", "-created_at")
        latest_runs = {}
        for run in recent_runs:
            latest_runs.setdefault(run.scheme_id, run)
        optimized_cost = sum((run.optimized_cost for run in latest_runs.values()), ZERO)
        baseline_cost = sum((run.baseline_cost for run in latest_runs.values()), ZERO)
        savings = max(baseline_cost - optimized_cost, ZERO)
        avg_efficiency = ZERO
        if latest_balances:
            avg_efficiency = sum(
                (Decimal(str(row.efficiency_pct)) for row in latest_balances.values()), ZERO,
            ) / len(latest_balances)

        return Response(
            {
                "district_count": District.objects.count(),
                "scheme_count": Scheme.objects.count(),
                "pump_count": Scheme.objects.aggregate(total=Count("pumps"))["total"] or 0,
                "open_alert_count": Alert.objects.filter(resolved=False).count(),
                "average_efficiency_pct": avg_efficiency.quantize(Decimal("0.01")),
                "baseline_cost_30d": baseline_cost,
                "optimized_cost_30d": optimized_cost,
                "estimated_savings_30d": savings,
                "top_loss_schemes": top_losses,
                "scheme_performance": scheme_performance,
            }
        )
