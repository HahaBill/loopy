"""Recognize the user's search subject, source choice and explicit Notion destination."""

import re


SEARCH = re.compile(r"(?:search|find|research|look up|look for|browse|check)\b", re.I)
PRIVATE_SOURCE = re.compile(
    r"\b(?:my|our|private|internal)\s+(?:(?:team|company)['’]s\s+)?(?:notion\b|notes?\b|pages?\b|workspace\b)|"
    r"\b(?:in|on|inside|within|from|through|across)\s+(?:(?:the|my|our)\s+)?notion\b|"
    r"^(?:search|find|browse|list|check)\s+(?:in\s+)?(?:the\s+)?notion\s+(?:for|pages?\b|workspace\b)|"
    r"\b(?:the|that|this|selected|current|saved)\s+(?:notion\s+)?(?:page|workspace)\b",
    re.I,
)
_SAVE_VERB = r"(?:save|write|store|put|publish|add)"
_SAVE = _SAVE_VERB + (
    r"\s+(?:it|that|this|(?:(?:the|this|that|these|those|your|my|our)\s+)?"
    r"(?:recipe|draft|answer|report|results?|findings|brief))\s+(?:to|in|into|on)\s+"
    r"(?:(?:my|our|the|a)\s+)?notion(?:\s+pages?)?"
    r"(?:\s+(?:as|titled|named|called)\s+(?P<title>.+?))?[.!?]?"
)
SAVE = re.compile(_SAVE, re.I)
_THEN = r"(?:\s*[,;.]\s*(?:(?:and\s+)?then\s+|and\s+)?|\s+(?:and(?:\s+then)?|then)\s+)"
SEQUENCED_SAVE = re.compile(_THEN + r"(?:please\s+)?" + _SAVE_VERB + r"\b", re.I)
_SEARCH_AND_SAVE = re.compile(r"(?P<query>.+?)" + _THEN + r"(?:please\s+)?" + _SAVE, re.I | re.S)
_SOURCE_CHOICE = re.compile(
    r"(?:(?:well|actually|yes|okay|ok)[, ]+)?"
    r"(?:for (?:the|that|this) [\w -]+?[, ]+)?"
    r"(?:(?:only|just|please)\s+)?(?:(?:search|use|check|look)\s+)?"
    r"(?:(?:just|only|for|on|in|at|the|my|our)\s+)*"
    r"(?P<source>web|internet|online|notion(?:\s+pages?)?)(?:\s+only)?[.!?]?",
    re.I,
)


def source_choice(text: str) -> str:
    match = _SOURCE_CHOICE.fullmatch(text)
    if not match:
        return ""
    return "notion" if match["source"].lower().startswith("notion") else "web"


def search_and_save(command: str) -> re.Match | None:
    pair = _SEARCH_AND_SAVE.fullmatch(command)
    if pair and (SEARCH.match(pair["query"]) or source_choice(pair["query"])):
        return pair
    return None


def unclosed_quote(text: str) -> bool:
    """A separator inside a quoted search term cannot introduce a real write."""
    pairs = {'"': '"', "'": "'", "“": "”", "‘": "’", "`": "`"}
    closing = ""
    for index, char in enumerate(text):
        if char in {"'", "’"} and index and text[index - 1].isalnum() and text[index + 1:index + 2].isalnum():
            continue  # An apostrophe inside a word.
        if closing:
            if char == closing:
                closing = ""
        elif char in pairs and not (char == "'" and index and text[index - 1].isalnum()):
            closing = pairs[char]
    return bool(closing)
