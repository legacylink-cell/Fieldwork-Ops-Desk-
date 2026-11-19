"""Robust JSON from model output: strips code fences, takes the first valid JSON object only, never joins attempts."""
import json
import re
from typing import Optional

FENCE = re.compile(r"```[a-zA-Z]*")
LEAK = re.compile(r"```|\{\s*\"[A-Za-z_]+\"\s*:|^\s*correction\s*:|\bthe required format\b", re.I | re.M)
_DEC = json.JSONDecoder()


def first_json(raw) -> Optional[dict]:
    """Field values keep any fences they had (so leaks can be detected); fences are only stripped when nothing parses otherwise."""
    for t in (str(raw or ""), FENCE.sub(" ", str(raw or ""))):
        for m in re.finditer(r"\{", t):
            try:
                obj, _ = _DEC.raw_decode(t, m.start())
            except ValueError:
                continue
            if isinstance(obj, dict):
                return obj
    return None


def parse_json(raw) -> dict:
    d = first_json(raw)
    if d is None:
        raise ValueError("no JSON object in model output")
    return d


def leaked(text: str) -> bool:
    """True when a text field carries raw JSON, code fences or format talk that must never reach a person."""
    return bool(LEAK.search(text or ""))
