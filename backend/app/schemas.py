from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from .database import utc_iso

Text = Annotated[str, StringConstraints(strip_whitespace=True,min_length=1,max_length=160)]
PositiveInt = Annotated[int, Field(strict=True,ge=1,le=1_000_000)]
Money = Annotated[Decimal, Field(ge=0,le=10_000_000,max_digits=10,decimal_places=2)]


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Login(Input):
    email: Annotated[str,StringConstraints(strip_whitespace=True,min_length=3,max_length=254)]
    password: Annotated[str,Field(min_length=1,max_length=128)]

    @field_validator('email')
    @classmethod
    def valid_email(cls,value):
        if value.count('@') != 1 or not all(value.split('@')) or '.' not in value.split('@')[1] or any(c.isspace() for c in value):
            raise ValueError('Enter a valid email address')
        return value.lower()


class Register(Login):
    name: Text
    password: Annotated[str,Field(min_length=8,max_length=128)]


class EventInput(Input):
    event_code: Text
    name: Text
    venue: Text
    category: Text
    date_time: datetime
    ticket_price: Money
    seats_available: Annotated[int,Field(strict=True,ge=0,le=1_000_000)]

    @field_validator('event_code')
    @classmethod
    def normalize_code(cls,value):
        return value.upper()

    @field_validator('category')
    @classmethod
    def normalize_category(cls,value):
        return value.lower()

    @field_validator('date_time')
    @classmethod
    def timezone_required(cls,value):
        if value.tzinfo is None:
            raise ValueError('Date and time must include a timezone')
        return value.astimezone(timezone.utc)

    def db_values(self):
        return (self.event_code,self.name,self.venue,self.category,utc_iso(self.date_time),int(self.ticket_price*100),self.seats_available)


class BookInput(Input):
    tickets: PositiveInt


class SeatsInput(Input):
    seats: PositiveInt
