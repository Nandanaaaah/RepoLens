"""Computes a price from a product and a quantity."""
from decimal import Decimal

def total(product, quantity):
    return Decimal(product["price"]) * quantity
