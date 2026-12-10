"""Pydantic response models. The response models are the single contract the
tests assert against, including the visibility rule for reservations."""
from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

UnitStatus = Literal["rented", "pending_start", "reserved", "vacant"]


class UnitOut(BaseModel):
    unit_id: uuid.UUID
    building: str
    floor: int
    code: str
    product_type: str
    seat_count: int
    coordinate_x: int
    coordinate_y: int
    status: UnitStatus
    # Rented units expose the enterprise name to every consultant (AC of visibility).
    enterprise_name: str | None = None
    # A reservation held by someone else is only labelled; the lead enterprise
    # name and the reserver are absent from the payload for a plain consultant.
    reservation_label: str | None = None
    lead_enterprise_name: str | None = None
    reserver_name: str | None = None
    reservation_expires_at: date | None = None


class FloorGroupOut(BaseModel):
    building: str
    floor: int
    units: list[UnitOut]


class SpaceStatusOut(BaseModel):
    site_id: uuid.UUID
    date: date
    as_of_cache: str = Field(description="'hit' when served from Redis, otherwise 'miss'")
    viewer_role: str
    groups: list[FloorGroupOut]


class RatioOut(BaseModel):
    numerator: int
    denominator: int
    rate: float


class SummaryGroupOut(BaseModel):
    building: str
    floor: int
    product_type: str
    total_rentable_seats: int
    rented_seats: int
    pending_start_seats: int
    reserved_seats: int
    vacant_seats: int
    expiring_within_30d_seats: int
    occupancy_rate: RatioOut
    contracted_rate: RatioOut


class SummaryOut(BaseModel):
    site_id: uuid.UUID
    date: date
    as_of_cache: str
    viewer_role: str
    totals: SummaryGroupOut
    by_floor_and_product: list[SummaryGroupOut]


class ExpiringLeaseOut(BaseModel):
    lease_id: uuid.UUID
    enterprise_name: str
    unit_code: str
    building: str
    floor: int
    seat_count: int
    end_date: date
    days_remaining: int
    contract_no: str
    original_consultant: str
    handover_manager: str


class ExpiringLeasesOut(BaseModel):
    site_id: uuid.UUID
    within_days: int
    leases: list[ExpiringLeaseOut]


class ReminderOut(BaseModel):
    lease_id: uuid.UUID
    reminded_at: str
    next_allowed_at: str
    member_manager: str
