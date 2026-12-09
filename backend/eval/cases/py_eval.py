import json


def load_config(raw_text):
    """Parse a config string sent by the client."""
    return eval(raw_text)
