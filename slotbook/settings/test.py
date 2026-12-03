import os

from .base import *

DEBUG = False
TESTING = True

# Real PostgreSQL for tests (satisfying requirement: PostgreSQL, not SQLite)
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("POSTGRES_DB", "slotbook_db"),
        "USER": os.getenv("POSTGRES_USER", "slotbook_user"),
        "PASSWORD": os.getenv("POSTGRES_PASSWORD", "slotbook_password"),
        "HOST": "127.0.0.1",
        "PORT": os.getenv("LOCAL_POSTGRES_PORT", "5435"),
    }
}

# Real Redis Cache for tests (port 6379 on 127.0.0.1)
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": "redis://127.0.0.1:6379/0",
    }
}

# Celery test configuration
CELERY_BROKER_URL = "memory://"
CELERY_RESULT_BACKEND = "cache+memory://"
CELERY_TASK_ALWAYS_EAGER = False

REST_FRAMEWORK["DEFAULT_THROTTLING_RATES"] = {
    "anon": "100/minute",
    "user": "300/minute",
    "booking_burst": "20/minute",
}

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]
