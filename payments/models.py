from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from bookings.models import Booking


class PaymentStatus(models.TextChoices):
    CREATED = "CREATED", "Created"
    SUCCESS = "SUCCESS", "Success"
    CAPTURED = "CAPTURED", "Captured"
    FAILED = "FAILED", "Failed"
    REFUNDED = "REFUNDED", "Refunded"


class PaymentMethod(models.TextChoices):
    UPI = "UPI", "UPI"
    CARD = "CARD", "Debit / Credit Card"
    NET_BANKING = "NET_BANKING", "Net Banking"
    WALLET = "WALLET", "Wallet"


class Payment(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="payments",
        null=True,
        blank=True,
    )
    booking = models.ForeignKey(
        Booking,
        on_delete=models.CASCADE,
        related_name="payments",
    )
    transaction_id = models.CharField(
        max_length=100,
        unique=True,
        null=True,
        blank=True,
        db_index=True,
    )
    provider_payment_id = models.CharField(
        max_length=100,
        unique=True,
        db_index=True,
    )
    provider_order_id = models.CharField(
        max_length=100,
        blank=True,
        default="",
        db_index=True,
    )
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    currency = models.CharField(max_length=10, default="INR")
    payment_method = models.CharField(
        max_length=20,
        choices=PaymentMethod.choices,
        blank=True,
        default="",
    )
    status = models.CharField(
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.CREATED,
        db_index=True,
    )
    failure_reason = models.CharField(max_length=255, blank=True, default="")
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["booking", "status"]),
            models.Index(fields=["user", "-created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["booking"],
                condition=models.Q(status__in=["SUCCESS", "CAPTURED"]),
                name="unique_successful_payment_per_booking",
            )
        ]

    def __str__(self) -> str:
        return f"Payment {self.provider_payment_id} - Booking #{self.booking_id} ({self.status})"


class WebhookEvent(models.Model):
    event_id = models.CharField(
        max_length=120,
        unique=True,
        db_index=True,
        help_text="Unique event id from payment gateway for idempotency",
    )
    event_type = models.CharField(max_length=100, default="")
    payload = models.JSONField(default=dict)
    processed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-processed_at"]

    def __str__(self) -> str:
        return f"WebhookEvent {self.event_id} ({self.event_type})"

