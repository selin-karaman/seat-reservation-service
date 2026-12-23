from contextlib import asynccontextmanager
from string import ascii_uppercase

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text, update
from sqlalchemy.orm import Session

from app.database import Base, engine, get_session
from app.holds import drop_hold, get_hold, place_hold, redis_client
from app.models import Event, Reservation, Seat
from app.schemas import (
    EventCreate,
    EventRead,
    ReservationCreate,
    ReservationRead,
    SeatRead,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Seat Reservation Service", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready(session: Session = Depends(get_session)):
    try:
        session.execute(text("select 1"))
        redis_client.ping()
    except Exception:
        raise HTTPException(status_code=503, detail="Dependencies unavailable")
    return {"status": "ready"}


@app.post("/events", response_model=EventRead, status_code=201)
def create_event(payload: EventCreate, session: Session = Depends(get_session)):
    event = Event(name=payload.name, starts_at=payload.starts_at)
    event.seats = [
        Seat(label=f"{row}{number}")
        for row in ascii_uppercase[: payload.rows]
        for number in range(1, payload.seats_per_row + 1)
    ]
    session.add(event)
    session.commit()
    return event


@app.get("/events/{event_id}/seats", response_model=list[SeatRead])
def list_seats(event_id: int, session: Session = Depends(get_session)):
    event = session.get(Event, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return event.seats


def lock_held_seat(session: Session, seat_id: int) -> bool:
    locked = session.execute(
        update(Seat)
        .where(Seat.id == seat_id, Seat.status == "held")
        .values(status="held")
    )
    return locked.rowcount == 1


def release_expired_hold(session: Session, seat_id: int) -> bool:
    if not lock_held_seat(session, seat_id) or get_hold(seat_id) is not None:
        return False
    session.execute(
        update(Reservation)
        .where(Reservation.seat_id == seat_id, Reservation.status == "pending")
        .values(status="expired")
    )
    session.execute(update(Seat).where(Seat.id == seat_id).values(status="available"))
    return True


@app.post("/seats/{seat_id}/reservations", response_model=ReservationRead, status_code=201)
def create_reservation(
    seat_id: int, payload: ReservationCreate, session: Session = Depends(get_session)
):
    if session.get(Seat, seat_id) is None:
        raise HTTPException(status_code=404, detail="Seat not found")

    release_expired_hold(session, seat_id)
    claimed = session.execute(
        update(Seat)
        .where(Seat.id == seat_id, Seat.status == "available")
        .values(status="held")
    )
    if claimed.rowcount == 0:
        raise HTTPException(status_code=409, detail="Seat is not available")

    reservation = Reservation(seat_id=seat_id, customer_name=payload.customer_name)
    session.add(reservation)
    session.flush()
    place_hold(seat_id, reservation.id)
    session.commit()
    return reservation


@app.post("/reservations/{reservation_id}/confirm", response_model=ReservationRead)
def confirm_reservation(reservation_id: int, session: Session = Depends(get_session)):
    reservation = session.get(Reservation, reservation_id)
    if reservation is None:
        raise HTTPException(status_code=404, detail="Reservation not found")

    if reservation.status != "pending":
        raise HTTPException(status_code=409, detail="Reservation is not pending")

    seat_id = reservation.seat_id
    if not lock_held_seat(session, seat_id) or get_hold(seat_id) != reservation_id:
        raise HTTPException(status_code=409, detail="Hold has expired")

    confirmed = session.execute(
        update(Reservation)
        .where(Reservation.id == reservation_id, Reservation.status == "pending")
        .values(status="confirmed")
    )
    if confirmed.rowcount == 0:
        raise HTTPException(status_code=409, detail="Reservation is not pending")

    session.execute(update(Seat).where(Seat.id == seat_id).values(status="reserved"))
    session.commit()
    drop_hold(seat_id)
    return reservation
