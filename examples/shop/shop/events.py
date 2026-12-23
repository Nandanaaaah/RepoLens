"""A deliberately circular example dependency with inventory."""
from .inventory import reserve

def publish(event, payload):
    return {"event": event, "payload": payload}

def run_callback(callback, payload):
    return callback(payload)
