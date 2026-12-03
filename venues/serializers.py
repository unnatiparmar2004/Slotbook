from rest_framework import serializers

from accounts.serializers import UserSerializer
from venues.models import Slot, Venue


class VenueSerializer(serializers.ModelSerializer):
    owner = UserSerializer(read_only=True)
    available_slots_count = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = Venue
        fields = (
            "id",
            "name",
            "description",
            "location",
            "category",
            "price_per_slot",
            "owner",
            "available_slots_count",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "owner", "created_at", "updated_at")


class VenueCreateUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Venue
        fields = (
            "id",
            "name",
            "description",
            "location",
            "category",
            "price_per_slot",
        )
        read_only_fields = ("id",)


class SlotSerializer(serializers.ModelSerializer):
    venue_id = serializers.PrimaryKeyRelatedField(
        source="venue",
        read_only=True,
    )

    class Meta:
        model = Slot
        fields = (
            "id",
            "venue_id",
            "start_time",
            "end_time",
            "price",
            "status",
            "created_at",
        )
        read_only_fields = ("id", "venue_id", "created_at")

    def validate(self, attrs):
        start_time = attrs.get("start_time") or (self.instance.start_time if self.instance else None)
        end_time = attrs.get("end_time") or (self.instance.end_time if self.instance else None)

        if start_time and end_time and end_time <= start_time:
            raise serializers.ValidationError({"end_time": "End time must be after start time."})
        return attrs
