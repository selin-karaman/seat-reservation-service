from contextlib import asynccontextmanager
from string import ascii_uppercase

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

from app.database import Base, engine, get_session
from app.models import Event, Seat
from app.schemas import EventCreate, EventRead, SeatRead


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Seat Reservation Service", lifespan=lifespan)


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
