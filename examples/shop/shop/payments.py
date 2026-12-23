"""Demonstrates a payment interface without external payment calls."""
from .events import publish

def charge(amount):
    publish("charged", amount)
    return {"amount": amount, "status": "example"}
