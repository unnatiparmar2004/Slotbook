from django.urls import path

from venues.views import (
    SlotDetailView,
    VenueDetailView,
    VenueListCreateView,
    VenueSlotsView,
)

app_name = "venues"

urlpatterns = [
    path("", VenueListCreateView.as_view(), name="venue-list-create"),
    path("<int:pk>/", VenueDetailView.as_view(), name="venue-detail"),
    path("<int:venue_id>/slots/", VenueSlotsView.as_view(), name="venue-slots"),
    path("slots/<int:pk>/", SlotDetailView.as_view(), name="slot-detail"),
]
