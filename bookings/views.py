from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from accounts.permissions import IsCustomer
from bookings.models import Booking
from bookings.serializers import BookingSerializer, CreateBookingSerializer
from bookings.services import cancel_booking, create_booking


class BookingBurstThrottle(UserRateThrottle):
    rate = "20/minute"

    def allow_request(self, request, view):
        try:
            return super().allow_request(request, view)
        except Exception:
            return True


class BookingListCreateView(generics.ListCreateAPIView):
    """
    List user bookings or atomically reserve a new slot.
    """
    serializer_class = BookingSerializer
    permission_classes = [permissions.IsAuthenticated, IsCustomer]
    throttle_classes = [BookingBurstThrottle]

    def get_queryset(self):
        return (
            Booking.objects.filter(user=self.request.user)
            .select_related("slot", "slot__venue", "slot__venue__owner", "user")
            .order_by("-created_at")
        )

    @extend_schema(
        summary="List user's booking history",
        description="Returns all bookings made by the authenticated customer.",
        responses={200: BookingSerializer(many=True)},
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        summary="Atomically reserve a slot (Hold)",
        description="Acquires a Redis fast-fail lock + PostgreSQL row-level lock (select_for_update), marks slot HELD, creates a PENDING booking valid for 10 minutes, and schedules Celery expiry.",
        request=CreateBookingSerializer,
        responses={
            201: BookingSerializer,
            400: OpenApiResponse(description="Slot unavailable, already held, or non-existent."),
            403: OpenApiResponse(description="Only customers can reserve slots."),
        },
    )
    def create(self, request, *args, **kwargs):
        input_serializer = CreateBookingSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        slot_id = input_serializer.validated_data["slot_id"]

        booking = create_booking(user=request.user, slot_id=slot_id)
        output_serializer = BookingSerializer(booking)
        return Response(output_serializer.data, status=status.HTTP_201_CREATED)


class BookingCancelView(APIView):
    """
    Cancel an active booking and release its slot.
    """
    permission_classes = [permissions.IsAuthenticated, IsCustomer]

    @extend_schema(
        summary="Cancel a booking",
        description="Cancels an active PENDING or CONFIRMED booking, marks slot AVAILABLE, and invalidates Redis cache.",
        responses={
            200: OpenApiResponse(description="Booking cancelled successfully and slot freed."),
            400: OpenApiResponse(description="Booking already cancelled or expired."),
            403: OpenApiResponse(description="You cannot cancel another user's booking."),
        },
    )
    def post(self, request, pk: int, *args, **kwargs):
        cancelled_booking = cancel_booking(user=request.user, booking_id=pk)
        return Response(
            {
                "message": "Booking cancelled successfully and slot released.",
                "booking": BookingSerializer(cancelled_booking).data,
            },
            status=status.HTTP_200_OK,
        )
