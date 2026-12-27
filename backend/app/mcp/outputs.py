"""Typed MCP output schemas. extra="allow" keeps every field the domain layer returns."""

from pydantic import BaseModel, ConfigDict


class _Out(BaseModel):
    model_config = ConfigDict(extra="allow")


class RestaurantRef(_Out):
    id: str
    name: str
    is_open: bool


class RestaurantHit(RestaurantRef):
    cuisine: str
    rating: float
    eta_minutes: int
    safe_dish_count: int


class Dish(_Out):
    id: str
    name: str
    price: int
    veg_type: str
    spice_level: int
    allergens: list[str]
    orderable: bool
    blocked_reason: str | None


class Line(_Out):
    dish_id: str
    name: str
    qty: int
    unit_price: int
    line_total: int


class Check(_Out):
    key: str
    status: str
    label: str
    detail: str


class Event(_Out):
    status: str
    at: str


class SearchResult(_Out):
    city: str
    count: int
    restaurants: list[RestaurantHit]


class Menu(_Out):
    restaurant: RestaurantRef
    dishes: list[Dish]


class Cart(_Out):
    restaurant: RestaurantRef | None
    items: list[Line]
    total: int
    eta_minutes: int | None  # None for an empty cart
    requires_high_value_confirmation: bool


class Preview(_Out):
    confirmation_id: str
    expires_at: str
    restaurant: RestaurantRef
    items: list[Line]
    total: int
    eta_minutes: int
    checks: list[Check]
    requires_high_value_confirmation: bool


class Order(_Out):
    order_id: str
    status: str
    total: int
    items: list[Line]
    eta_minutes: int
    events: list[Event]
