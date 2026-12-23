from sqlalchemy import select

from app.database import SessionLocal
from app.main import release_expired_hold
from app.models import Seat


def run() -> int:
    released = 0
    with SessionLocal() as session:
        held = session.scalars(select(Seat.id).where(Seat.status == "held")).all()
        for seat_id in held:
            if release_expired_hold(session, seat_id):
                released += 1
            session.commit()
    print(f"released {released} expired seats")
    return released


if __name__ == "__main__":
    run()
