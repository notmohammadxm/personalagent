from __future__ import annotations

import keyring

SERVICE = "PersonalAgent"


def save_secret(name: str, value: str):
    if value:
        keyring.set_password(SERVICE, name, value)


def get_secret(name: str) -> str:
    try:
        return keyring.get_password(SERVICE, name) or ""
    except Exception:
        return ""


def delete_secret(name: str):
    try:
        keyring.delete_password(SERVICE, name)
    except Exception:
        pass
