"""Web and email addresses and phone numbers that work, or none.

Directories fill a blank with "https://", "n/a" or "999-999-9999", and they go on naming
a website after its domain was sold. A listing that links to nowhere, or to a casino, is
worse than one without a link. Every record passes through tidy() when it is written;
the gate rejects what it would change.
"""
import functools
import re

from .util import DATA, load_yaml

LINKS = ("website", "url", "conference_url")
WEBSITES = DATA / "websites.yaml"  # {host: what became of it, or a host that works}
LINK = re.compile(r"https?://\w[\w-]*(\.[\w-]+)+(:\d+)?([/?#]\S*)?", re.I)
EMAIL = re.compile(r"[\w.+'&-]+@[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}", re.I)
SHORT_CODES = {"211", "311", "411", "511", "711", "811", "911", "988"}


@functools.cache
def websites() -> dict[str, str]:
    """What links.py found out about the websites that listings name. One that was not
    there for the first time last month keeps its links."""
    found = load_yaml(WEBSITES) if WEBSITES.exists() else {}
    return {host: what for host, what in found.items() if what != "missing"}


def host_of(url: str) -> str:
    found = re.match(r"https?://(?:[^/?#@]*@)?([^/?#:]+)", url, re.I)
    return found[1].lower() if found else ""


def link(text: str) -> str | None:
    """The address as given if it can be opened, else mended ("http://http://a.org",
    "http:///a.org"), else None. None too if the site is not the organization's any more."""
    url = text if LINK.fullmatch(text) else mended(text)
    host = host_of(url or "")
    now = websites().get(host)
    then = websites().get(now)
    if not now or then and "." in then:  # or each points to the other
        return url
    if then or "." not in now:
        return None
    if now.removeprefix("www.") == host.removeprefix("www."):
        return re.sub(r"//[^/?#]*", f"//{now}", url, count=1)
    return f"https://{now}/"


def mended(text: str) -> str | None:
    scheme = "http://" if text.lower().startswith("http:") else "https://"
    rest = re.sub(r"^\s*(?:(?:www\.)?https?\s*[:/]+\s*)*", "", text, flags=re.I)
    rest = re.sub(r"([-./?&=])\s+", r"\1", rest)  # a line break inside the address
    rest = re.split(r"\s+(?:or |and |(?=https?:|www\.))", rest)[0].strip(" .,;")
    rest = re.sub(r"\s+", "%20", rest)
    url = scheme + re.sub(r"^([^/?#]*)\.(?=[/?#])", r"\1", rest)
    return url if LINK.fullmatch(url) else None


def email(text: str) -> str | None:
    """The address without what sticks to it ("a@b.org&gt;"). None if there is none, or
    if the domain is somebody else's by now: they would get the mail. Whoever only moved
    the website reads it at the old domain still."""
    found = EMAIL.search(text)
    if not found:
        return None
    domain = found[0].rsplit("@", 1)[1].lower()
    now = websites().get(domain) or websites().get(f"www.{domain}") or "gone"
    return found[0] if now == "gone" or "." in now else None


def phone(text: str) -> str | None:
    """The number if it can be called: not "443-", "999-999-9999" or an email."""
    digits = re.sub(r"\D", "", text)
    if "@" in text or len(digits) >= 10 and len(set(digits)) == 1:
        return None
    said = re.sub(r"[\W_]", "", text)  # letters count: 800-799-SAFE
    return text if len(said) >= 10 or SHORT_CODES & set(re.findall(r"\d+", text)) else None


def tidy(rec: dict) -> list[str]:
    """Mend or drop a record's links, email and phone in place; returns the fields
    changed."""
    changed = []
    for field, check in [(f, link) for f in LINKS] + [("email", email), ("phone", phone)]:
        if isinstance(rec.get(field), str):
            good = check(rec[field])
            if good != rec[field]:
                changed.append(field)
                if good:
                    rec[field] = good
                else:
                    del rec[field]
    return changed
