"""Entry point for a tiny shopping application."""
from .orders import checkout
from .catalog import list_products

def start():
    products = list_products()
    return checkout(products[0], 2)
