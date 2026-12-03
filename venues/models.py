from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class SlotStatus(models.TextChoices):
    AVAILABLE = "AVAILABLE", "Available"
    HELD = "HELD", "Held"
    BOOKED = "BOOKED", "Booked"


class Venue(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="venues",
    )
    name = models.CharField(max_length=150, db_index=True)
    description = models.TextField(blank=True)
    location = models.CharField(max_length=255, db_index=True)
    category = models.CharField(
        max_length=50,
        default="Turf",
        help_text="Venue category such as Turf, Clinic, Salon",
    )
    price_per_slot = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["name", "location"]),
            models.Index(fields=["owner", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.name} - {self.location}"


class Slot(models.Model):
    venue = models.ForeignKey(
        Venue,
        on_delete=models.CASCADE,
        related_name="slots",
    )
    start_time = models.DateTimeField(db_index=True)
    end_time = models.DateTimeField()
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    status = models.CharField(
        max_length=20,
        choices=SlotStatus.choices,
        default=SlotStatus.AVAILABLE,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["start_time"]
        constraints = [
            models.UniqueConstraint(
                fields=["venue", "start_time"],
                name="unique_venue_slot_start_time",
            )
        ]
        indexes = [
            models.Index(
                fields=["venue", "start_time", "status"],
                name="idx_slot_v_st_stat",
            ),
            models.Index(fields=["status"]),
        ]

    def __str__(self) -> str:
        return f"{self.venue.name} [{self.start_time.strftime('%Y-%m-%d %H:%M')} - {self.status}]"

