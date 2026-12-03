from datetime import datetime, time, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import UserRole
from venues.models import Slot, SlotStatus, Venue

User = get_user_model()


@pytest.mark.django_db
class TestVenuesAndSlotsAPI:
    def setup_method(self):
        self.client = APIClient()

        # Create Venue Owner
        self.owner = User.objects.create_user(
            username="venue_owner_1",
            email="owner1@example.com",
            password="Password123!",
            role=UserRole.OWNER,
        )

        # Create Another Venue Owner
        self.owner2 = User.objects.create_user(
            username="venue_owner_2",
            email="owner2@example.com",
            password="Password123!",
            role=UserRole.OWNER,
        )

        # Create Regular Customer
        self.customer = User.objects.create_user(
            username="customer_user",
            email="cust@example.com",
            password="Password123!",
            role=UserRole.CUSTOMER,
        )

        # Create a sample venue
        self.venue = Venue.objects.create(
            owner=self.owner,
            name="Green Valley Turf",
            description="Turf for football",
            location="North District",
            category="Turf",
            price_per_slot=Decimal("1500.00"),
        )

    def test_list_venues_public(self):
        response = self.client.get("/api/venues/")
        assert response.status_code == status.HTTP_200_OK
        results = response.data.get("results", response.data)
        assert len(results) >= 1
        assert results[0]["name"] == "Green Valley Turf"
        assert "owner" in results[0]

    def test_customer_cannot_create_venue(self):
        self.client.force_authenticate(user=self.customer)
        payload = {
            "name": "Unauthorized Arena",
            "location": "Central",
            "category": "Turf",
            "price_per_slot": "1000.00",
        }
        response = self.client.post("/api/venues/", payload, format="json")
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_owner_can_create_venue(self):
        self.client.force_authenticate(user=self.owner)
        payload = {
            "name": "Owner New Arena",
            "location": "South Bay",
            "category": "Clinic",
            "price_per_slot": "800.00",
        }
        response = self.client.post("/api/venues/", payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["name"] == "Owner New Arena"

    def test_owner_cannot_add_slot_to_another_owners_venue(self):
        self.client.force_authenticate(user=self.owner2)
        start = timezone.now() + timedelta(days=1)
        end = start + timedelta(hours=1)
        payload = {
            "start_time": start.isoformat(),
            "end_time": end.isoformat(),
            "price": "1500.00",
        }
        response = self.client.post(f"/api/venues/{self.venue.id}/slots/", payload, format="json")
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_filter_slots_by_date(self):
        # Target date
        target_date = (timezone.now() + timedelta(days=2)).date()
        target_time_1 = timezone.make_aware(datetime.combine(target_date, time(10, 0)))
        target_time_2 = timezone.make_aware(datetime.combine(target_date, time(11, 0)))

        # Create 2 slots on target date, 1 slot on different date
        Slot.objects.create(
            venue=self.venue,
            start_time=target_time_1,
            end_time=target_time_1 + timedelta(hours=1),
            price=Decimal("1500.00"),
            status=SlotStatus.AVAILABLE,
        )
        Slot.objects.create(
            venue=self.venue,
            start_time=target_time_2,
            end_time=target_time_2 + timedelta(hours=1),
            price=Decimal("1500.00"),
            status=SlotStatus.AVAILABLE,
        )
        other_time = timezone.make_aware(
            datetime.combine(target_date + timedelta(days=3), time(10, 0))
        )
        Slot.objects.create(
            venue=self.venue,
            start_time=other_time,
            end_time=other_time + timedelta(hours=1),
            price=Decimal("1500.00"),
            status=SlotStatus.AVAILABLE,
        )

        date_param = target_date.strftime("%Y-%m-%d")
        response = self.client.get(f"/api/venues/{self.venue.id}/slots/?date={date_param}")
        assert response.status_code == status.HTTP_200_OK
        results = response.data.get("results", response.data)
        assert len(results) == 2

