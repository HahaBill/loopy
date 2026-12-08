"""Recognize the user's search subject, source choice and explicit Notion destination."""

import re
from dataclasses import dataclass
from typing import Literal

from .page_authoring import PageRequest, match_create_page


SEARCH = re.compile(r"(?:search|find|research|look up|look for|browse|check)\b", re.I)
PRIVATE_SOURCE = re.compile(
    r"\b(?:my|our|private|internal)\s+(?:(?:team|company)['’]s\s+)?(?:notion\b|notes?\b|pages?\b|workspace\b)|"
    r"\b(?:in|on|inside|within|from|through|across)\s+(?:(?:the|my|our)\s+)?notion\b|"
    r"^(?:search|find|browse|list|check)\s+(?:in\s+)?(?:the\s+)?notion\s+(?:for|pages?\b|workspace\b)|"
    r"\b(?:the|that|this|selected|current|saved)\s+(?:notion\s+)?(?:page|workspace)\b",
    re.I,
)
_SAVE_VERB = r"(?:save|write|store|put|publish|add)"
_DETERMINER = r"(?:the|this|that|these|those|your|my|our)"
_DRAFT_NOUN = (rf"(?:{_DETERMINER}\s+)?(?:(?:latest|last|current|previous|preceding|above|revised)\s+)?"
               r"(?:research(?:\s+(?:brief|draft|report|findings|results?))?|recipe|draft|report|results?|findings|brief|"
               r"answer|response|explanation|revision|rewrite)(?:\s+above)?")
_CONTENT_NOUN = r"(?:information|info|contents?|material|details|text|notes)"
_DEICTIC = (rf"(?:(?:all(?:\s+of)?\s+)?(?:the|this|that|these|those|your)\s+(?:(?:above|preceding|previous)\s+)?{_CONTENT_NOUN}"
            rf"(?:\s+above)?|{_CONTENT_NOUN}\s+above|(?:the\s+)?above|"
            r"what\s+you\s+(?:just\s+)?(?:explained|wrote|shared|said)|everything|all\s+of\s+(?:it|that|this)|it|that|this)")
_REFERENCE = rf"(?:{_DRAFT_NOUN}(?:\s+and\s+{_DRAFT_NOUN})?|{_DEICTIC})"
_ACKNOWLEDGMENT = (r"(?:(?:amazing|great|awesome|perfect|excellent|okay|ok|yes|thanks|thank you|hey|hi|hello)"
                   r"(?:\s+loopy)?[,!.\s]+)?")
_DESIRE = r"i(?:\s+want|\s+would\s+like|['’]d\s+like)"
_REQUEST_PREFIX = re.compile(
    _ACKNOWLEDGMENT + r"(?:please[,\s]+)?(?:(?:can|could|would|will)\s+you\s+|"
    + _DESIRE + r"\s+you\s+to\s+)?(?:(?:please|now)[,\s]+)*", re.I,
)
_SAVE_START = re.compile(
    rf"(?:{_DESIRE}\s+to\s+(?:(?:please|now)\s+)*)?(?P<verb>{_SAVE_VERB})\s+(?P<reference>{_REFERENCE})\b", re.I,
)
# A reader can explain their plans in one sentence, then ask us directly to save
# the answer in the next. Leave quoted examples and instructions about saving alone.
_READER_CONTEXT = re.compile(
    _ACKNOWLEDGMENT + r"i(?:\s+(?:want|need|plan|hope|intend|would\s+like)\s+to|['’]d\s+like\s+to|['’]ll)"
    r"\s+(?:learn|study|read|review|revisit|use|listen\s+to|practice|go\s+over)\b"
    r"(?:\s+(?:it|this|that|these|those)\b)?(?:\s+(?:on|at|for|during|before|after|when|later|again|tonight|tomorrow)"
    r"\b(?:\s+(?!(?:but|so|if|unless|example|prompt|quote|instruction)\b)[\w'’-]+){0,16})?"
    r"(?:[.!]\s+|,\s*(?=(?:can|could|would|will)\s+you\b))", re.I,
)
_NOTION = (r"(?:to|in|into|on)\s+(?:(?:my|our|the|a)\s+)?(?:new\s+)?"
           r"(?:notion(?:\s+pages?)?|page\s+in\s+notion)\b")
_DESTINATION = re.compile(_NOTION, re.I)
_FINAL_DESTINATION = re.compile(r"\s+" + _NOTION + r"$", re.I)
_NAMING = re.compile(
    r"[\s,;.!?]*\b(?:and\s+)?(?:(?:maybe|please)\s+)*(?:as|titled(?:\s+with)?|named|called|"
    r"(?:call|name|title)\s+(?:it|that|the\s+page)|with\s+(?:the\s+)?title)\b(?:\s*:\s*|\s+)", re.I,
)
_TITLE_SUFFIX = re.compile(r"\s+as\s+(?:a|the|its)\s+(?:page\s+)?title(?:\s+(?:of|for)\s+the\s+page)?$", re.I)
_QUOTES = {'"': '"', "'": "'", "“": "”", "‘": "’", "`": "`"}
_PAGE_REFERENCE = re.compile(
    r"[\s,;.!?]*(?:and\s+)?(?:then\s+)?(?:please\s+)?"
    r"(?:put|add|include|copy|paste|place|save|store|use|with|containing|including|using|fill\s+it\s+with)\s+"
    # "With research" describes a new page. "With the research" refers to an existing draft.
    rf"(?P<reference>{_DEICTIC}|(?={_DETERMINER}\s){_DRAFT_NOUN}(?:\s+and\s+{_DRAFT_NOUN})?)"
    r"(?:\s+(?:(?:in\s+)?there|(?:in|into|on|onto|to)\s+"
    r"(?:it|(?:the|this|that)\s+(?:new\s+)?page)))?[.!?]*", re.I,
)
_THEN = r"(?:\s*[,;.]\s*(?:(?:and\s+)?then\s+|and\s+)?|\s+(?:and(?:\s+then)?|then)\s+)"
SEQUENCED_SAVE = re.compile(_THEN + r"(?:please\s+)?(?P<verb>" + _SAVE_VERB + r")\b", re.I)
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


@dataclass(frozen=True)
class DraftSave:
    reference: str
    title: str
    create_new: bool = False

    @property
    def refers_to_last_reply(self) -> bool:
        return (self.names_answer or self.bare_reference
                or bool(re.match(r"(?:this|that|these|those|your)\b", self.reference, re.I)))

    @property
    def names_answer(self) -> bool:
        return bool(re.search(r"\b(?:answer|response|explanation|revision|rewrite)(?:\s+above)?$", self.reference, re.I))

    @property
    def bare_reference(self) -> bool:
        return bool(re.fullmatch(_DEICTIC, self.reference, re.I))


def match_page_request(command: str, *, allow_implicit: bool = False) -> DraftSave | PageRequest | None:
    """Resolve a new page's body as supplied Markdown, authoring instructions or existing conversation content."""
    context = _READER_CONTEXT.match(command)
    start = _REQUEST_PREFIX.match(command, context.end() if context else 0).end()
    creation = match_create_page(command[start:])
    if creation:
        if creation.markdown is None and (body := _PAGE_REFERENCE.fullmatch(creation.instructions)):
            return DraftSave(body["reference"], creation.title, create_new=True)
        return creation
    matched = _SAVE_START.match(command, start)
    if not matched:
        return None
    tail = command[matched.end():].strip().rstrip(".!?").rstrip()
    if destination := _DESTINATION.match(tail):
        tail = tail[destination.end():].strip()
    elif destination := _FINAL_DESTINATION.search(tail):
        tail = tail[:destination.start()].strip()
    # A bare "save it" can refer to the current draft. "Save it as a PDF on my
    # desktop" specifies an export, so only parse a page title with a named Notion destination.
    elif tail or not allow_implicit or matched["verb"].casefold() not in {"save", "publish", "store"}:
        return None
    title = ""
    if tail:
        naming = _NAMING.match(tail)
        if not naming:
            return None
        title = _TITLE_SUFFIX.sub("", tail[naming.end():]).strip()
        if closer := _QUOTES.get(title[:1]):
            if not title.endswith(closer):
                return None
            title = title[1:-1].strip()
        if not title:
            return None
    return DraftSave(matched["reference"], title)


def match_draft_save(command: str, *, allow_implicit: bool = False) -> DraftSave | None:
    """Return only requests to save previously produced content."""
    request = match_page_request(command, allow_implicit=allow_implicit)
    return request if isinstance(request, DraftSave) else None


SAVE_CLARIFICATION = ("I couldn’t tell exactly what to save. To put the preceding answer on a new page, "
                      "say “Save your last answer to Notion as Class notes” with the title you want.")


def mentions_notion_save(command: str) -> bool:
    """Spot a standalone save clause for clarification only. It cannot authorize a write."""
    if "notion" not in command.casefold() or SEARCH.match(command):
        return False  # A new search with a destination has its own routing.
    for boundary in re.finditer(r"^|(?<=[.!?])\s+", command):
        if unclosed_quote(command[:boundary.start()]):
            continue
        start = _REQUEST_PREFIX.match(command, boundary.end()).end()
        request = _SAVE_START.match(command, start)
        if request and _DESTINATION.match(command[request.end():].lstrip()):
            return True
        if boundary.end() and match_draft_save(command[boundary.end():]):
            return True
    return False


def search_and_save(command: str) -> tuple[str, DraftSave] | None:
    for sequence in SEQUENCED_SAVE.finditer(command):
        query = command[:sequence.start()].strip()
        if SEARCH.match(query) or source_choice(query):
            save = match_draft_save(command[sequence.start("verb"):])
            if save:
                return query, save
    return None


def unclosed_quote(text: str) -> bool:
    """A separator inside a quoted search term cannot introduce a real write."""
    closing = ""
    for index, char in enumerate(text):
        if char in {"'", "’"} and index and text[index - 1].isalnum() and text[index + 1:index + 2].isalnum():
            continue  # An apostrophe inside a word.
        if closing:
            if char == closing:
                closing = ""
        elif char in _QUOTES and not (char == "'" and index and text[index - 1].isalnum()):
            closing = _QUOTES[char]
    return bool(closing)


_TITLE_LOOKUPS = (
    r"(?:search|find|list|look in)\s+(?:in\s+)?(?:my |our )?notion(?:\s+pages)?(?:\s+(?:for|about))?\s*(.*)",
    r"(?:find|search for|look up)\s+(.+)\s+in\s+(?:my |our )?notion[.?!]?",
    r"(?:find|search for)\s+(?:the |a )?notion page\s+(?:called |named |titled )?(.+)",
)


def lookup_title(command: str) -> str | None:
    """Return the human's literal search target, or an empty string for a page listing."""
    for pattern in _TITLE_LOOKUPS:
        if match := re.fullmatch(pattern, command, re.I | re.S):
            return match[1]
    return None


_DISPLAY_PAGE = re.compile(
    r"(?:show|display|print(?:\s+out)?|paste|read|open|fetch|retrieve)\s+(?:(?:me|us)\s+)?"
    r"(?:(?:all(?:\s+of)?\s+)?(?:(?:the|this|that|these|those|its)\s+)?"
    r"(?:(?:whole|entire|complete|full|saved|selected|current)\s+)?(?:notion\s+)?"
    r"(?:notes?|contents?|text|document|page(?:\s+(?:contents?|text))?)|it|them|everything)"
    r"(?:\s+(?:of|from)\s+(?P<target>.+))?", re.I,
)


def full_page_target(command: str) -> str | None:
    """An empty target means display the selected page, preserving its full Markdown."""
    command = re.sub(r"(?:\s+(?:here|verbatim|in full|in (?:this |the )?chat|please))*[?!.]*$",
                     "", command.strip(), flags=re.I)
    match = _DISPLAY_PAGE.fullmatch(command)
    return (match["target"] or "") if match else None


_YES = r"(?:yes|yeah|yep|sure|ok(?:ay)?)"
_CONFIRM_CREATE = re.compile(
    r"(?:" + _YES + r"(?:[, ]+please)?|(?:" + _YES + r"[, ]+)?"
    r"(?:(?:please|as i said,?|you need to|go ahead and)\s+)*"
    r"(?:(?P<action>create|make|save) (?:it|(?:this|that|the)(?: new)? (?:one|(?:notion )?page))|go ahead|do it|please do))"
    r"[.!]*", re.I,
)


def page_creation_reply(command: str) -> Literal["create", "affirmative", ""]:
    """A general affirmative confirms creation only when a page offer is in focus."""
    if match := _CONFIRM_CREATE.fullmatch(command.strip()):
        return "create" if match["action"] else "affirmative"
    return ""
