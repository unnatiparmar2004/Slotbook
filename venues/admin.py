from django.contrib import admin

from .models import Slot, Venue


@admin.register(Venue)
class VenueAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "location", "price_per_slot", "owner", "created_at")
    list_filter = ("category", "created_at")
    search_fields = ("name", "location", "owner__username", "owner__email")
    raw_id_fields = ("owner",)


@admin.register(Slot)
class SlotAdmin(admin.ModelAdmin):
    list_display = ("venue", "start_time", "end_time", "price", "status", "created_at")
    list_filter = ("status", "start_time", "venue")
    search_fields = ("venue__name",)
    ordering = ("-start_time",)

