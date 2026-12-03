from rest_framework import serializers

from accounts.serializers import UserSerializer
from bookings.models import Booking
from venues.serializers import SlotSerializer


class BookingSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    slot = SlotSerializer(read_only=True)

    class Meta:
        model = Booking
        fields = (
            "id",
            "user",
            "slot",
            "status",
            "expires_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "user",
            "slot",
            "status",
            "expires_at",
            "created_at",
            "updated_at",
        )


class CreateBookingSerializer(serializers.Serializer):
    slot_id = serializers.IntegerField(required=True)

