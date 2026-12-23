"""Coordinates inventory, pricing and payment."""
from .inventory import reserve
from .pricing import total
from .payments import charge

def checkout(product, quantity):
    reserve(product, quantity)
    return charge(total(product, quantity))
