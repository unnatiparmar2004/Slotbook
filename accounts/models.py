from django.contrib.auth.models import AbstractUser
from django.db import models


class UserRole(models.TextChoices):
    CUSTOMER = "CUSTOMER", "Customer"
    OWNER = "OWNER", "Venue Owner"


class User(AbstractUser):
    role = models.CharField(
        max_length=20,
        choices=UserRole.choices,
        default=UserRole.CUSTOMER,
        help_text="Role determining user permissions on the platform",
        db_index=True,
    )
    phone = models.CharField(max_length=20, blank=True, default="")

    class Meta:
        ordering = ["-date_joined"]
        indexes = [
            models.Index(fields=["role", "is_active"]),
        ]

    def is_owner(self) -> bool:
        return self.role == UserRole.OWNER

    def is_customer(self) -> bool:
        return self.role == UserRole.CUSTOMER

    def __str__(self) -> str:
        return f"{self.username} ({self.get_role_display()})"

