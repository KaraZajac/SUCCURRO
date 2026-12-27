"""Web addresses and phone numbers that work, or none.

Directories fill a blank with "https://", "n/a" or "999-999-9999", and a listing
whose name links to nowhere is worse than one without a link. Every record passes
through tidy() when it is written; the gate rejects what it would change.
"""
import re

LINKS = ("website", "url", "conference_url")
LINK = re.compile(r"https?://\w[\w-]*(\.[\w-]+)+(:\d+)?([/?#]\S*)?", re.I)
SHORT_CODES = {"211", "311", "411", "511", "711", "811", "911", "988"}


def link(text: str) -> str | None:
    """The address as given if it can be opened, else mended ("http://http://a.org",
    "http:///a.org"), else None."""
    if LINK.fullmatch(text):
        return text
    scheme = "http://" if text.lower().startswith("http:") else "https://"
    rest = re.sub(r"^\s*(?:(?:www\.)?https?\s*[:/]+\s*)*", "", text, flags=re.I)
    rest = re.sub(r"([-./?&=])\s+", r"\1", rest)  # a line break inside the address
    rest = re.split(r"\s+(?:or |and |(?=https?:|www\.))", rest)[0].strip(" .,;")
    rest = re.sub(r"\s+", "%20", rest)
    mended = scheme + re.sub(r"^([^/?#]*)\.(?=[/?#])", r"\1", rest)
    return mended if LINK.fullmatch(mended) else None


def phone(text: str) -> str | None:
    """The number if it can be called: not "443-", "999-999-9999" or an email."""
    digits = re.sub(r"\D", "", text)
    if "@" in text or len(digits) >= 10 and len(set(digits)) == 1:
        return None
    said = re.sub(r"[\W_]", "", text)  # letters count: 800-799-SAFE
    return text if len(said) >= 10 or SHORT_CODES & set(re.findall(r"\d+", text)) else None


def tidy(rec: dict) -> list[str]:
    """Mend or drop a record's links and phone in place; returns the fields changed."""
    changed = []
    for field, check in [(f, link) for f in LINKS] + [("phone", phone)]:
        if isinstance(rec.get(field), str):
            good = check(rec[field])
            if good != rec[field]:
                changed.append(field)
                if good:
                    rec[field] = good
                else:
                    del rec[field]
    return changed
