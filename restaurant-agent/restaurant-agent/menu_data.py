"""Fixed restaurant facts (copied from knowledge_base.md). Prices are in Rs and include tax."""
from datetime import time, timedelta, timezone

PKT = timezone(timedelta(hours=5))  # Pakistan Standard Time

MENU = {
    "S1": ("Chicken corn soup", 450),
    "S2": ("Vegetable spring rolls (6)", 550),
    "S3": ("Dahi baray", 400),
    "S4": ("Fish fingers (8)", 950),
    "M1": ("Chicken karahi (half)", 1400),
    "M2": ("Mutton karahi (half)", 2600),
    "M3": ("Chicken biryani (single)", 550),
    "M4": ("Daal makhani (vegetarian)", 700),
    "M5": ("Grilled chicken with vegetables", 1250),
    "M6": ("Beef burger with fries", 900),
    "M7": ("Vegetable Alfredo pasta", 1100),
    "B1": ("Chicken tikka (quarter)", 500),
    "B2": ("Seekh kebab, beef (4)", 900),
    "B3": ("Malai boti (8 pieces)", 950),
    "R1": ("Tandoori roti", 40),
    "R2": ("Garlic naan", 180),
    "D1": ("Gulab jamun (4)", 350),
    "D2": ("Kheer", 300),
    "D3": ("Chocolate brownie", 500),
    "K1": ("Mint margarita", 350),
    "K2": ("Sweet or salted lassi", 300),
    "K3": ("Soft drink (345 ml)", 150),
    "K4": ("Mineral water (500 ml)", 80),
}

# key (lowercase) -> (display name, delivery fee, estimated time)
DELIVERY = {
    "clifton": ("Clifton", 100, "30 to 40 minutes"),
    "dha": ("DHA", 150, "35 to 50 minutes"),
    "saddar": ("Saddar", 200, "40 to 55 minutes"),
    "pechs": ("PECHS", 250, "45 to 60 minutes"),
}

# table number -> (seats, location)
TABLES = {
    1: (2, "Indoor"), 2: (2, "Indoor"), 3: (2, "Indoor"),
    4: (4, "Indoor"), 5: (4, "Indoor"), 6: (4, "Indoor"), 7: (4, "Indoor"),
    8: (6, "Family hall"), 9: (6, "Family hall"),
    10: (10, "Private room"),
}

MIN_ORDER = 800
MAX_QTY = 20
MAX_PARTY = 10
BOOKING_MINUTES = 90
BOOK_AHEAD_DAYS = 30
CANCEL_ORDER_MINUTES = 5
CANCEL_RESERVATION_HOURS = 2
COMPLAINT_HOURS = 24

CLOSE_TIME = time(23, 0)
LAST_DELIVERY_ORDER = time(22, 15)
LAST_RESERVATION_START = time(21, 30)


def opening_time(day):
    """Friday opens at 14:00, every other day at 12:00."""
    return time(14, 0) if day.weekday() == 4 else time(12, 0)
