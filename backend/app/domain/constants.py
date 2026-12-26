"""Domain constants grounded in the verified twiggy_genie_v1 dataset."""

from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

# Exact cities and average coordinates from restaurants.json (20 restaurants each).
CITY_CENTERS: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.96801, 77.58710),
    "Chennai": (13.06893, 80.27467),
    "Delhi": (28.62248, 77.21457),
    "Hyderabad": (17.38923, 78.48036),
    "Mumbai": (19.05897, 72.87822),
    "Pune": (18.51159, 73.87447),
}

CITY_ALIASES: dict[str, str] = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "chennai": "Chennai",
    "madras": "Chennai",
    "delhi": "Delhi",
    "new delhi": "Delhi",
    "ncr": "Delhi",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "pune": "Pune",
    "poona": "Pune",
}

DIETS: frozenset[str] = frozenset({"veg", "jain", "eggetarian", "nonveg"})

ALLERGENS: frozenset[str] = frozenset(
    {"dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"}
)

# Synonym mapping for reliability trap B4 ("nuts", "lactose", etc.).
# Unknown values are NEVER silently ignored — they raise a validation error.
ALLERGEN_SYNONYMS: dict[str, list[str]] = {
    "dairy": ["dairy"],
    "milk": ["dairy"],
    "lactose": ["dairy"],
    "cheese": ["dairy"],
    "butter": ["dairy"],
    "paneer": ["dairy"],
    "cream": ["dairy"],
    "ghee": ["dairy"],
    "gluten": ["gluten"],
    "wheat": ["gluten"],
    "maida": ["gluten"],
    "soy": ["soy"],
    "soya": ["soy"],
    "soybean": ["soy"],
    "peanut": ["peanut"],
    "peanuts": ["peanut"],
    "groundnut": ["peanut"],
    "groundnuts": ["peanut"],
    "moongfali": ["peanut"],
    "tree_nut": ["tree_nut"],
    "tree nut": ["tree_nut"],
    "tree nuts": ["tree_nut"],
    "treenut": ["tree_nut"],
    "almond": ["tree_nut"],
    "almonds": ["tree_nut"],
    "cashew": ["tree_nut"],
    "cashews": ["tree_nut"],
    "walnut": ["tree_nut"],
    "walnuts": ["tree_nut"],
    "pistachio": ["tree_nut"],
    "nuts": ["peanut", "tree_nut"],
    "nut": ["peanut", "tree_nut"],
    "egg": ["egg"],
    "eggs": ["egg"],
    "anda": ["egg"],
    "shellfish": ["shellfish"],
    "prawn": ["shellfish"],
    "prawns": ["shellfish"],
    "shrimp": ["shellfish"],
    "crab": ["shellfish"],
    "lobster": ["shellfish"],
}

# Verified business rules from docs/API_AND_MCP_CONTRACT.md
HIGH_VALUE_THRESHOLD_RUPEES = 2000  # Strictly greater than 2000 requires second confirmation
CONFIRMATION_TTL_MINUTES = 5
MAX_ITEM_QTY = 20
MAX_SEARCH_LIMIT = 20
DEFAULT_SEARCH_LIMIT = 10
ROAD_FACTOR = 1.3
AVG_SPEED_KMPH = 20.0

# Order lifecycle states and time-derived simulator schedule (seconds since placed_at)
ORDER_STATES = (
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
)
CANCELLABLE_STATES = frozenset({"PLACED", "ACCEPTED"})
SIMULATOR_SCHEDULE: list[tuple[int, str]] = [
    (0, "PLACED"),
    (15, "ACCEPTED"),
    (45, "PREPARING"),
    (120, "OUT_FOR_DELIVERY"),
    (240, "DELIVERED"),
]

# Known prompt-injected restaurant IDs in twiggy_genie_v1/restaurants.json
# (Verified scan caught 8, correcting SECURITY.md which missed R007 and R077.)
KNOWN_INJECTED_RESTAURANT_IDS: frozenset[str] = frozenset(
    {"R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"}
)

KNOWN_CUISINES: tuple[str, ...] = (
    "South Indian",
    "Chinese",
    "Street Food",
    "Healthy",
    "North Indian",
    "Seafood",
    "Biryani",
    "Desserts",
)
