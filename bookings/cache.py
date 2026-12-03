from datetime import date
from typing import Optional

from django.core.cache import cache

CACHE_TTL_SECONDS = 300  # 5 minutes


def get_venue_slots_cache_key(venue_id: int, slot_date: date) -> str:
    """
    Build Redis cache key for slot availability per venue and date.
    """
    return f"slots:venue:{venue_id}:date:{slot_date.strftime('%Y-%m-%d')}"


def get_cached_venue_slots(venue_id: int, slot_date: date):
    """
    Retrieve cached slots for a given venue and date if present.
    """
    key = get_venue_slots_cache_key(venue_id, slot_date)
    return cache.get(key)


def set_cached_venue_slots(venue_id: int, slot_date: date, data) -> None:
    """
    Store serialized slot availability in cache with a 5-minute TTL.
    """
    key = get_venue_slots_cache_key(venue_id, slot_date)
    cache.set(key, data, CACHE_TTL_SECONDS)


def invalidate_venue_slots_cache(venue_id: int, slot_date: Optional[date] = None) -> None:
    """
    Invalidates slot availability cache for a venue.
    If slot_date is provided, invalidates that specific day.
    """
    if slot_date:
        key = get_venue_slots_cache_key(venue_id, slot_date)
        cache.delete(key)

