"""Exposes products currently available in the shop."""
from .database import fetch_rows

def list_products():
    return fetch_rows("products")
