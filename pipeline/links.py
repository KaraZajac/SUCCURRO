"""Do the websites that listings link to still belong to the organizations?

A domain that runs out is bought for the visitors that old links still bring. In December
2026, 75 of 19,700 sites showed gambling, porn or a fake check in place of a clinic or a
food pantry, 85 were for sale, and 430 were not there. The directories the listings come
from go on naming them. This pass asks every site for one page and writes down in
data/websites.yaml which ones not to link to:

  taken over     gambling, porn, a fake check for robots
  for sale       a broker's page, or one with nothing but ads
  gone           no such domain, or a web host's notice in place of a site
  missing        the same, for the first time: many are back the next day, so listings
                 keep the link until the check a month later finds the site gone too
  www.a.org      the address without its www., or with one, where only that works
  unrelated      by hand: somebody else's by now, for any other reason; an entry by hand
                 can also name the organization's new site

contacts.tidy keeps to it whenever a listing is written, and this pass rewrites the ones
on file. An entry not made by hand goes when the site shows a page of its own again; the
next pull of its source brings the link back. A site that refuses or does not answer stays
as it was.

Usage: python3 -m pipeline.links [--dry | --rewrite]
  --dry      only print what would change
  --rewrite  ask nobody, only bring the listings into line: after an entry by hand
"""
import html
import re
import socket
import ssl
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError, URLError
from urllib.request import HTTPSHandler, Request, build_opener

from .contacts import LINKS, WEBSITES, host_of, tidy, websites
from .emit import MERGED, _reflow, merged_orgs
from .util import DATA, UA, dump_yaml, load_yaml

WORKERS = 60
TIMEOUT = 20
SIZE = 90_000

# one address, many owners: whether it works depends on the rest of the link
PLATFORMS = re.compile(
    r"(^|\.)(zoom\.(us|com)|(facebook|fb|google|microsoft|live|webex|gotomeeting|goto|youtube"
    r"|instagram|twitter|x|linkedin|skype|discord|freeconferencecall|whereby|whatsapp|tinyurl"
    r")\.com|gotomeet\.me|goo\.gl|bit\.ly|linktr\.ee|t\.me|meet\.jit\.si|discord\.gg)$")

# words that no clinic or church has on its page by accident; "casino" and "porn" alone
# are on those of tribes and of addiction therapists
TAKEN = re.compile(
    r"\b(?:gacor|togel|judi|sbobet|ufabet|maxwin|kasyno|casibom|vavada|situs|toto macau"
    r"|bandar(?:qq| slot| togel)|slot ?(?:777|88|gacor|online|qris|demo)|slot oyunlar\w*"
    r"|online (?:casinos?|sportsbooks?|slots?|poker)|casinos? online|casino zonder"
    r"|(?:crypto|sweepstakes|bitcoin|real money) casinos?|betting (?:platforms|sites)"
    r"|free porn|porn videos?|escorts?)\b"
    r"|казино|카지노|토토|바카라|เว็บแทงบอล|สล็อต|บาคาร่า|คาสิโน"
    r"|百家乐|博彩|娱乐城|真人娱乐|世界杯|激情视频|国产|成人", re.I)
FAKE_CHECK = re.compile(r"Checking if you.re a real user", re.I)
# the betting sites of Indonesia, whatever they call themselves this month
INDONESIAN = re.compile(r"\b(?:yang|untuk|dengan|permainan|hiburan|daftar|terpercaya|resmi"
                        r"|terbaru|terbaik|tanpa|mudah|akses|menang)\b", re.I)
FOREIGN = ("id", "th", "tr", "az")
FOR_SALE = re.compile(
    r"\b(?:domain (?:name )?(?:is|may ?be|might be) (?:available )?for sale|domain for sale"
    r"|buy this domain|this (?:domain|web ?page) is (?:for sale|parked)|parked domain"
    r"|domain has expired|expired domain|make an offer on|domain broker)\b"
    r"|^\s*do not sell or share my personal information\s*$"
    r"|location\.href\s*=\s*\"/lander\"|\?ch=1&js=|parkingcrew|bodis\.com|sedoparking", re.I)
BROKER = re.compile(r"(^|\.)(hugedomains|sedo|dan|afternic|expireddomains|premiumdomains"
                    r"|pureleads|etumaw)\.com$")
NOTHING = re.compile(
    r"^(?:(?:web)?site not found|site not found\W+dreamhost|hosting expired|account suspended"
    r"|squarespace - website expired|domain not found|(?:domain|web server's) default page"
    r"|apache2 \w+ default page.*|welcome to nginx!?|index of /|lost redirection"
    r"|inmotion hosting|welcome \S+ - bluehost\.com|site down\b.*"
    r"|error\. page cannot be displayed.*)\W*$", re.I)
DESCRIPTION = r"<meta[^>]+name=[\"']description[\"'][^>]+content=[\"']([^\"']*)"


class Page:
    """What a site answered. `gone`: there is no such domain. `instead`: the host that
    answered in its place, with a www. more or less."""

    def __init__(self, body=b"", host="", status=0, gone=False):
        self.raw, self.host = body.decode("utf-8", "replace"), host
        self.status, self.gone, self.instead = status, gone, None
        self.title = self._first(r"<title[^>]*>(.*?)</title>")
        self.lang = self._first(r"<html[^>]+lang=[\"']?([\w-]+)").lower().split("-")[0]
        self.head = f"{self.title} {self._first(DESCRIPTION)}"
        text = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", self.raw)
        text = html.unescape(re.sub(r"<[^>]+>", " ", text))
        self.text = re.sub(r"\s+", " ", text).strip()[:2000]

    def _first(self, pattern):
        found = re.search(pattern, self.raw, re.I | re.S)
        return html.unescape(found[1]).strip() if found else ""

    def verdict(self) -> str | None:
        indonesian = {m[0].lower() for m in INDONESIAN.finditer(f"{self.head} {self.text}")}
        words = {m[0].lower() for m in TAKEN.finditer(self.text)} | indonesian
        # a clinic's own page can have such words hidden in it by a break-in
        name = self.host.removeprefix("www.").split(".")[0].replace("-", "")
        own = len(name) > 5 and name in re.sub(r"[^a-z0-9]", "", self.head.lower())
        if (TAKEN.search(self.head) or self.lang in FOREIGN or len(indonesian) > 3
                or len(words) > 2 and not own or FAKE_CHECK.search(self.text)):
            return "taken over"
        if (BROKER.search(self.host) or FOR_SALE.search(self.head)
                or len(self.raw) < 5000 and FOR_SALE.search(self.raw)
                or len(self.text) < 400 and FOR_SALE.search(self.text)):
            return "for sale"
        if self.gone or NOTHING.match(self.title or self.text[:60]):
            return "gone"
        return self.instead

    def its_own(self, host: str) -> bool:
        """A page worth the name, and not somewhere else: ads change with every visit."""
        return (self.status == 200 and len(self.text) > 500
                and self.host.removeprefix("www.") == host.removeprefix("www."))


def fetch(url: str, trusting=False) -> Page | None:
    """The start of a page, None if the site refuses; raises if it cannot be reached."""
    context = ssl.create_default_context()
    if trusting:
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    request = Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*;q=0.5"})
    try:
        with build_opener(HTTPSHandler(context=context)).open(request, timeout=TIMEOUT) as r:
            body, start = b"", time.time()
            while len(body) < SIZE and time.time() - start < TIMEOUT:
                if not (part := r.read(16_384)):
                    break
                body += part
            return Page(body, host_of(r.geturl()), r.status)
    except HTTPError as e:
        host = host_of(e.geturl())
        if e.code == 404:
            return Page(e.read(SIZE), host, 404)
        return Page(host=host) if BROKER.search(host) else None  # they refuse as well


def no_address(error: Exception) -> bool:
    """Whether a site could not be reached because its name leads nowhere."""
    why = error.reason if isinstance(error, URLError) else error
    return (isinstance(why, socket.gaierror)
            and why.errno in (socket.EAI_NONAME, socket.EAI_NODATA))


def ask(url: str) -> Page | None:
    """What the site shows; None if it refuses or does not answer."""
    page, gone = None, False
    try:
        page = fetch(url)
        if not page or page.verdict() != "gone":
            return page
    except Exception as e:  # noqa: BLE001 - whatever a stranger's server does
        gone = no_address(e)
        if not gone and "CERTIFICATE" not in repr(e).upper():
            return None
    # no such domain, a bad certificate, a web host's notice: or only with (out) the www.
    host = host_of(url)
    other = host.removeprefix("www.") if host.startswith("www.") else f"www.{host}"
    try:
        found = fetch(re.sub(r"//[^/?#]*", f"//{other}", url, count=1))
        if found and found.status == 200 and not found.verdict():
            found.instead = other
            return found
        if gone and not found:
            return None  # www.des.az.gov is no address, but des.az.gov is, and refuses us
    except Exception as e:  # noqa: BLE001
        if gone and not no_address(e):
            return None
    if page or gone:
        return page or Page(gone=True)
    try:
        return fetch(url, trusting=True)  # a bad certificate still shows who is there
    except Exception:  # noqa: BLE001
        return None


def listings():
    """Every file of listings as (path, records), the parts of merged orgs included."""
    for kind in ("orgs", "sites", "meetings"):
        for path in sorted((DATA / kind).rglob("*.yaml")):
            records = load_yaml(path) or []
            yield path, records if isinstance(records, list) else [records]
    yield MERGED, [part for entry in merged_orgs() for part in entry["parts"]]


def addresses() -> dict[str, str]:
    """{host: the shortest link to it}."""
    found = {}
    for _, records in listings():
        for rec in records:
            for field in LINKS:
                host = host_of(rec.get(field) or "")
                if host and not PLATFORMS.search(host):
                    found[host] = min(found.get(host, rec[field]), rec[field], key=len)
    return found


def check(urls: dict[str, str], workers=WORKERS) -> dict[str, Page | None]:
    with ThreadPoolExecutor(workers) as pool:
        return dict(zip(urls, pool.map(ask, urls.values())))


def by_hand(host: str, entry: str) -> bool:
    other = entry.removeprefix("www.") != host.removeprefix("www.")
    return entry == "unrelated" or "." in entry and other


def entry(host: str, was: str | None, page: Page | None) -> str | None:
    """What the list says of a site from now on, None for nothing, after what it `was`."""
    now = page and page.verdict()
    if by_hand(host, was or "") or now == "gone" and was in ("taken over", "for sale"):
        return was  # a stranger who takes the page down still has the domain
    if now == "gone":
        return "gone" if was in ("missing", "gone") else "missing"
    if now or was == "missing" or page and page.its_own(host):
        return now
    return was


def rewrite() -> int:
    """Bring the listings on file into line with the list; returns how many changed."""
    websites.cache_clear()
    count = 0
    for path, records in listings():
        changed = sum(bool(tidy(rec)) for rec in records)
        count += changed
        if changed and path != MERGED:
            records = [_reflow(rec) for rec in records]
            dump_yaml(records[0] if path.parent.parent.name == "orgs" else records, path)
    entries = merged_orgs()
    if sum(bool(tidy(part)) for entry in entries for part in entry["parts"]):
        dump_yaml([{**entry, "parts": [_reflow(part) for part in entry["parts"]]}
                   for entry in entries], MERGED)
    return count


def main(argv):
    if "--rewrite" in argv:
        print(f"links: {rewrite()} listings brought into line")
        return
    before = load_yaml(WEBSITES) if WEBSITES.exists() else {}
    urls = addresses() | {host: f"https://{host}/" for host in before}
    pages = check(urls)

    def news(answers):
        """{host: entry} where the answer changes what the list says."""
        after = {host: entry(host, before.get(host), page) for host, page in answers.items()}
        return {host: now for host, now in after.items() if now != before.get(host)}

    # ask again, and slowly, before anything changes: name servers have bad moments
    first = news(pages)
    second = news(check({host: urls[host] for host in first}, workers=6))
    changes = {host: now for host, now in first.items() if second.get(host, "") == now}
    counts = Counter("fine again" if not now else "mended" if "." in now else now
                     for now in changes.values())
    answered = sum(page is not None for page in pages.values())
    print(f"links: {answered} of {len(urls)} sites answered; new: {dict(counts)}")
    for host, now in sorted(changes.items(), key=lambda item: (item[1] or "", item[0])):
        title = pages[host].title if pages[host] else ""
        print(f"  {host}: {now or 'fine again'} {title[:60]!r}")
    if before and len(changes) > 300:
        raise SystemExit("links: too many at once to believe; nothing changed")
    if "--dry" in argv:
        return
    after = {host: now for host, now in (before | changes).items() if now}
    dump_yaml(dict(sorted(after.items())), WEBSITES)
    print(f"links: {rewrite()} listings brought into line with {len(after)} entries")


if __name__ == "__main__":
    main(sys.argv[1:])
