import logging
from datetime import date
from typing import Optional

from django.core.cache import cache

logger = logging.getLogger(__name__)

CACHE_TTL_SECONDS = 300  # 5 minutes


def get_venue_slots_cache_key(venue_id: int, slot_date: date) -> str:
    """
    Build Redis cache key for slot availability per venue and date.
    """
    return f"slots:venue:{venue_id}:date:{slot_date.strftime('%Y-%m-%d')}"


def get_cached_venue_slots(venue_id: int, slot_date: date):
    """
    Retrieve cached slots for a given venue and date if present.
    Falls back to None if the cache backend is unavailable.
    """
    key = get_venue_slots_cache_key(venue_id, slot_date)
    try:
        return cache.get(key)
    except Exception as exc:
        logger.warning("Cache get failed for %s: %s", key, exc)
        return None


def set_cached_venue_slots(venue_id: int, slot_date: date, data) -> None:
    """
    Store serialized slot availability in cache with a 5-minute TTL.
    """
    key = get_venue_slots_cache_key(venue_id, slot_date)
    try:
        cache.set(key, data, CACHE_TTL_SECONDS)
    except Exception as exc:
        logger.warning("Cache set failed for %s: %s", key, exc)


def invalidate_venue_slots_cache(venue_id: int, slot_date: Optional[date] = None) -> None:
    """
    Invalidates slot availability cache for a venue.
    If slot_date is provided, invalidates that specific day.
    """
    if slot_date:
        key = get_venue_slots_cache_key(venue_id, slot_date)
        try:
            cache.delete(key)
        except Exception as exc:
            logger.warning("Cache delete failed for %s: %s", key, exc)

