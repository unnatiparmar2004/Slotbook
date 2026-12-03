from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import User, UserRole
from venues.models import Slot, SlotStatus, Venue


class Command(BaseCommand):
    help = "Seed initial demonstration data for venues, slots, and users"

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("Seeding demo data..."))

        # Create or update Demo Owner
        owner, created = User.objects.get_or_create(
            username="owner_demo",
            defaults={
                "email": "owner@slotbook.local",
                "first_name": "Oliver",
                "last_name": "Owner",
                "role": UserRole.OWNER,
                "is_staff": True,
            },
        )
        if created:
            owner.set_password("owner123")
            owner.save()
            self.stdout.write(self.style.SUCCESS(f"Created owner: {owner.username}"))
        else:
            self.stdout.write(f"Owner already exists: {owner.username}")

        # Create or update Demo Customer
        customer, created = User.objects.get_or_create(
            username="customer_demo",
            defaults={
                "email": "customer@slotbook.local",
                "first_name": "Charlie",
                "last_name": "Customer",
                "role": UserRole.CUSTOMER,
            },
        )
        if created:
            customer.set_password("customer123")
            customer.save()
            self.stdout.write(self.style.SUCCESS(f"Created customer: {customer.username}"))
        else:
            self.stdout.write(f"Customer already exists: {customer.username}")

        # Venue 1: Turf Arena
        turf_venue, _ = Venue.objects.get_or_create(
            owner=owner,
            name="Downtown Football Arena",
            defaults={
                "category": "Turf",
                "location": "Sector 18, Central City",
                "description": "Premium 7-a-side artificial turf with LED floodlights and locker rooms.",
                "price_per_slot": Decimal("1200.00"),
            },
        )

        # Venue 2: Wellness Clinic & Salon
        clinic_venue, _ = Venue.objects.get_or_create(
            owner=owner,
            name="Glow & Care Wellness Spa",
            defaults={
                "category": "Salon & Spa",
                "location": "North Boulevard, Suite 402",
                "description": "Luxury haircut, rejuvenation therapies, and personal consultation slots.",
                "price_per_slot": Decimal("750.00"),
            },
        )

        venues = [turf_venue, clinic_venue]
        slots_created_count = 0

        # Generate slots for next 7 days (9:00 AM to 6:00 PM in 1-hour increments)
        now = timezone.now()
        base_date = now.date()

        for day_offset in range(7):
            current_day = base_date + timedelta(days=day_offset)
            # Create slots from 9:00 to 18:00
            for hour in range(9, 18):
                start_dt = timezone.make_aware(
                    timezone.datetime.combine(current_day, timezone.datetime.min.time().replace(hour=hour))
                )
                end_dt = start_dt + timedelta(hours=1)

                for venue in venues:
                    slot, created = Slot.objects.get_or_create(
                        venue=venue,
                        start_time=start_dt,
                        defaults={
                            "end_time": end_dt,
                            "price": venue.price_per_slot,
                            "status": SlotStatus.AVAILABLE,
                        },
                    )
                    if created:
                        slots_created_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Successfully seeded demo data: 2 venues and {slots_created_count} slots created for the next 7 days."
            )
        )

