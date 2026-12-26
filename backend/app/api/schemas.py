"""Strict Pydantic v2 request/response schemas (no ellipsis, no RootModel)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class EvalTokenRequest(BaseModel):
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list, max_length=15)
    city: str = "Bengaluru"
    budget: int = Field(default=500, ge=50, le=50000)


class SignupRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(default="Guest", max_length=120)
    city: str = "Bengaluru"
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list, max_length=15)
    budget: int = Field(default=500, ge=50, le=50000)
    address: str = Field(default="City Centre", max_length=300)


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class ProfileUpdateRequest(BaseModel):
    address: str | None = Field(default=None, max_length=300)
    city: str | None = None
    diet: str | None = None
    allergens: list[str] | None = Field(default=None, max_length=15)
    budget: int | None = Field(default=None, ge=50, le=50000)


class CartItemRequest(BaseModel):
    dish_id: str = Field(min_length=2, max_length=16)
    quantity: int = Field(default=1, ge=0, le=20)
    replace_cart: bool = False


class PreviewOrderRequest(BaseModel):
    max_total: int | None = Field(default=None, ge=1, le=200000)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=4, max_length=80)
    confirm_high_value: bool = False


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    session_id: str | None = Field(default=None, max_length=64)


class GroupCreateRequest(BaseModel):
    restaurant_id: str | None = Field(default=None, max_length=16)


class GroupJoinRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list, max_length=15)


class GroupItemRequest(BaseModel):
    member_id: int = Field(ge=1)
    dish_id: str = Field(min_length=2, max_length=16)
    quantity: int = Field(default=1, ge=0, le=10)
