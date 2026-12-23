"""Provides in-memory example records."""
from .settings import CURRENCY

def fetch_rows(table):
    return [{"name": "Notebook", "price": "10.00", "currency": CURRENCY}]
