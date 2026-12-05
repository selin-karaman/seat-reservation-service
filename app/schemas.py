from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class EventCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    starts_at: datetime
    rows: int = Field(ge=1, le=26)
    seats_per_row: int = Field(ge=1, le=50)


class EventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    starts_at: datetime


class SeatRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    label: str
    status: str


class ReservationCreate(BaseModel):
    customer_name: str = Field(min_length=1, max_length=100)


class ReservationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    seat_id: int
    customer_name: str
    status: str
    created_at: datetime
