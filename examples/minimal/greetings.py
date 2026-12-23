"""Create a greeting with a shared formatter."""
from formatting import format_name

def greet(name):
    return "Hello " + format_name(name)
