import os
from typing import Optional

from redis import Redis

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
HOLD_SECONDS = int(os.getenv("HOLD_SECONDS", "300"))

redis_client = Redis.from_url(REDIS_URL, decode_responses=True)


def hold_key(seat_id: int) -> str:
    return f"hold:{seat_id}"


def place_hold(seat_id: int, reservation_id: int):
    redis_client.set(hold_key(seat_id), reservation_id, ex=HOLD_SECONDS)


def get_hold(seat_id: int) -> Optional[int]:
    value = redis_client.get(hold_key(seat_id))
    return int(value) if value is not None else None


def drop_hold(seat_id: int):
    redis_client.delete(hold_key(seat_id))
