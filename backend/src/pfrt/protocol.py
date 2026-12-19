"""Shared local preview transport settings. Never log the credential."""
import os
import re

MAX_RESPONSE = 65536


def preview_token():
    value = os.environ.get("QS_PREVIEW_TOKEN", "")
    if len(value) >= 32 and re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", value):
        return value
    return None
