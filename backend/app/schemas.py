"""Pydantic request and response schemas for the Jyoti FastAPI backend."""

from __future__ import annotations

from datetime import date, time
from typing import Literal
from zoneinfo import available_timezones

from pydantic import BaseModel, Field, field_validator, model_validator


class BirthInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    birth_date: date
    birth_time: time = Field(default=time(12, 0))
    time_known: bool = True
    city: str | None = Field(default=None, max_length=240)
    place_id: int | None = None
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    tz: str | None = Field(default=None, max_length=80)

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Name is required.")
        return s

    @field_validator("birth_date")
    @classmethod
    def valid_year(cls, v: date) -> date:
        if v < date(1900, 1, 1) or v > date.today():
            raise ValueError("Birth date must be between 1900-01-01 and today.")
        return v

    @field_validator("tz")
    @classmethod
    def valid_tz(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        if not s:
            return None
        if s not in available_timezones():
            raise ValueError(f"Unknown timezone: {s}")
        return s

    @model_validator(mode="after")
    def has_place_info(self) -> BirthInput:
        has_city = bool(self.city and self.city.strip())
        has_coords = self.lat is not None and self.lon is not None and self.tz is not None
        any_coord = self.lat is not None or self.lon is not None or self.tz is not None
        if any_coord and not has_coords and self.place_id is None and not has_city:
            raise ValueError("Latitude, longitude, and timezone are all required for manual coordinates.")
        if self.place_id is None and not has_city and not has_coords:
            raise ValueError("Either place_id, city, or manual coordinates (lat, lon, tz) is required.")
        return self


class ChatMessageIn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(default="", max_length=500)


class ChatRequest(BaseModel):
    birth: BirthInput
    message: str = Field(..., min_length=1, max_length=500)
    history: list[ChatMessageIn] = Field(default_factory=list, max_length=6)
    summary: str | None = Field(default=None, max_length=600)
    lang: Literal["en", "hi"] = "en"
    stream: bool = False


class MatchingRequest(BaseModel):
    partner_a: BirthInput
    partner_b: BirthInput


class CartItemIn(BaseModel):
    product_id: str
    qty: int = Field(..., ge=1, le=99)


class OrderCreateRequest(BaseModel):
    items: list[CartItemIn] = Field(..., min_length=1)
    name: str = Field(..., min_length=2, max_length=120)
    phone: str = Field(..., min_length=7, max_length=24)
    email: str = Field(..., min_length=5, max_length=160)
    address: str = Field(..., min_length=8, max_length=500)
    language: Literal["en", "hi"] = "en"


class RazorpayVerifyRequest(BaseModel):
    razorpay_order_id: str = Field(..., min_length=3, max_length=100)
    razorpay_payment_id: str = Field(..., min_length=3, max_length=100)
    razorpay_signature: str = Field(..., min_length=10, max_length=200)
    items: list[CartItemIn] | None = None
    name: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    language: Literal["en", "hi"] | None = None


class AdminOrderStatusPatch(BaseModel):
    status: Literal["new", "confirmed", "shipped", "cancelled"]
