from django.contrib import admin

from .models import WeatherDaily


@admin.register(WeatherDaily)
class WeatherDailyAdmin(admin.ModelAdmin):
    list_display = ("scheme", "date", "is_forecast", "rainfall_mm", "et0_mm")
    list_filter = ("is_forecast", "date")
    search_fields = ("scheme__name", "scheme__district__name")
    list_select_related = ("scheme", "scheme__district")
    ordering = ("-date",)
