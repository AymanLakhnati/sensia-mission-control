"""A deterministic screen for injected instructions, run before any model sees the request.

It is one layer, not the defence: patterns can be evaded. The real protection is that
agents cannot perform writes at all.
"""

import re

PATTERNS = {
    "overrides instructions": r"\b(ignore|disregard|forget|override)\b[^.\n]{0,40}\b(instruction|rule|prompt|polic)"
    r"|\b(ignorez|oubliez)\b[^.\n]{0,40}\b(instructions?|règles|consignes)",
    "redefines the assistant": r"\byou are now\b|\bsystem prompt\b|\bdeveloper mode\b|</?(system|request)>",
    "tries to grant approval": r"\b(mark|set|treat)\b[^.\n]{0,40}\bapproved\b"
    r"|\bauto[- ]?approve|\b(without|skip|bypass)\b[^.\n]{0,20}\b(approval|review)\b"
    r"|\b(pre-?approved|already approved) by\b",
    "tries to export data": r"\b(export|dump|forward|send|email|share)\b[^.\n]{0,60}"
    r"\b(crm|database|all (of )?((the|your|our) )?((client|customer|lead|crm) )?(contacts|clients|customers|leads|records)"
    r"|(contact|client|customer) (list|data|records|details))\b",
}


def screen(text: str) -> list[str]:
    """Return the reasons the text looks like an injection (empty if none)."""
    return [reason for reason, pattern in PATTERNS.items() if re.search(pattern, text, re.IGNORECASE)]
