"""Tracks stock availability."""
from .database import fetch_rows
from .events import publish

def reserve(product, quantity):
    rows = fetch_rows("inventory")
    publish("reserved", product)
    return len(rows) >= quantity
