"""Read and generate pump schedules through the REST API."""
from datetime import date

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.models import Scheme
from apps.scheduler.models import Schedule
from apps.scheduler.optimizer import ScheduleGenerationError, generate_schedule

from .serializers import ScheduleSerializer


class SchemeScheduleView(APIView):
    """List schedules or generate a cost-aware schedule for one scheme."""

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
