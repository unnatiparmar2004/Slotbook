from datetime import datetime, time

from django.db.models import Count, Q
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import generics, permissions
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from accounts.permissions import IsVenueOwner, IsVenueOwnerOrReadOnly
from bookings.cache import get_cached_venue_slots, set_cached_venue_slots
from venues.filters import VenueFilter
from venues.models import Slot, SlotStatus, Venue
from venues.serializers import (
    SlotSerializer,
    VenueCreateUpdateSerializer,
    VenueSerializer,
)


class VenueListCreateView(generics.ListCreateAPIView):
    """
    List venues with filtering/searching or create a new venue (OWNER only).
    """
    permission_classes = [IsVenueOwnerOrReadOnly]
    filterset_class = VenueFilter
    search_fields = ["name", "location", "category", "description"]
    ordering_fields = ["price_per_slot", "created_at", "name"]
    ordering = ["-created_at"]

    def get_queryset(self):
        return (
            Venue.objects.select_related("owner")
            .annotate(
                available_slots_count=Count(
                    "slots",
                    filter=Q(
                        slots__status=SlotStatus.AVAILABLE,
                        slots__start_time__gte=timezone.now(),
                    ),
                )
            )
            .all()
        )

    def get_serializer_class(self):
        if self.request.method == "POST":
            return VenueCreateUpdateSerializer
        return VenueSerializer

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class VenueDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    Retrieve, update or delete a venue.
    """
    permission_classes = [IsVenueOwnerOrReadOnly]

    def get_queryset(self):
        return Venue.objects.select_related("owner").all()

    def get_serializer_class(self):
        if self.request.method in ["PUT", "PATCH"]:
            return VenueCreateUpdateSerializer
        return VenueSerializer


class VenueSlotsView(generics.ListCreateAPIView):
    """
    GET: Retrieve slots for a venue filtered by date (e.g., ?date=YYYY-MM-DD).
         Uses Redis caching when date parameter is provided.
    POST: Create a new slot for this venue.
    """
    serializer_class = SlotSerializer

    def get_permissions(self):
        if self.request.method == "POST":
            return [permissions.IsAuthenticated(), IsVenueOwner()]
        return [permissions.AllowAny()]

    def get_venue(self) -> Venue:
        venue_id = self.kwargs.get("venue_id")
        return generics.get_object_or_404(
            Venue.objects.select_related("owner"),
            pk=venue_id,
        )

    def list(self, request, *args, **kwargs):
        venue = self.get_venue()
        date_str = request.query_params.get("date")

        # Cache check for date-specific queries
        if date_str:
            target_date = parse_date(date_str)
            if target_date is not None:
                cached_data = get_cached_venue_slots(venue.id, target_date)
                if cached_data is not None:
                    return Response(cached_data)

        response = super().list(request, *args, **kwargs)

        if date_str:
            target_date = parse_date(date_str)
            if target_date is not None:
                set_cached_venue_slots(venue.id, target_date, response.data)

        return response

    def get_queryset(self):
        venue = self.get_venue()
        queryset = Slot.objects.filter(venue=venue).select_related("venue", "venue__owner")

        date_str = self.request.query_params.get("date")
        if date_str:
            target_date = parse_date(date_str)
            if target_date is None:
                raise ValidationError({"date": "Invalid date format. Expected YYYY-MM-DD."})

            start_of_day = timezone.make_aware(
                datetime.combine(target_date, time.min)
            )
            end_of_day = timezone.make_aware(
                datetime.combine(target_date, time.max)
            )
            queryset = queryset.filter(start_time__range=(start_of_day, end_of_day))

        return queryset.order_by("start_time")

    def perform_create(self, serializer):
        venue = self.get_venue()
        if venue.owner != self.request.user:
            raise PermissionDenied("You can only add slots to venues you own.")
        slot = serializer.save(venue=venue)
        from bookings.cache import invalidate_venue_slots_cache
        invalidate_venue_slots_cache(venue.id, slot.start_time.date())


class SlotDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    Retrieve, update or delete an individual slot.
    """
    serializer_class = SlotSerializer
    permission_classes = [IsVenueOwnerOrReadOnly]

    def get_queryset(self):
        return Slot.objects.select_related("venue", "venue__owner").all()
