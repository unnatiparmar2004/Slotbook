from django.contrib import admin

from .models import Booking


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "slot",
        "status",
        "expires_at",
        "created_at",
    )
    list_filter = ("status", "created_at", "expires_at")
    search_fields = (
        "id",
        "user__username",
        "user__email",
        "slot__venue__name",
    )
    raw_id_fields = ("user", "slot")
    ordering = ("-created_at",)

