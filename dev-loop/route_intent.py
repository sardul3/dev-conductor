"""Decide whether /dev-loop starts a product interview or a ticket."""

from __future__ import annotations

import re

_KEY = re.compile(r"^[A-Z][A-Z0-9]*-\d+$")


def route_intent(text: str) -> dict[str, object]:
    raw = " ".join((text or "").split())
    tokens = raw.split(" ") if raw else []
    if tokens and tokens[0] == "--":
        tokens = tokens[1:]
    repo = ""
    words: list[str] = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if token == "--repo" and i + 1 < len(tokens):
            repo = tokens[i + 1]
            i += 2
            continue
        if token.startswith("--repo="):
            repo = token.split("=", 1)[1]
            i += 1
            continue
        words.append(token)
        i += 1
    keys = [word.upper() for word in words if _KEY.match(word.upper())]
    if words and len(keys) == len(words):
        return {"mode": "tickets", "keys": keys, "repo": repo, "prompt": ""}
    if not words:
        return {"mode": "ask", "keys": [], "repo": repo, "prompt": ""}
    return {"mode": "product", "keys": [], "repo": repo, "prompt": raw}
