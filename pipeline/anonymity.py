"""12-step anonymity: the notes of a meeting without the people in them.

Many groups name a member to call: "Dave C. 555-201-1234". The fellowship's own list
prints that for as long as the member agrees; a copy would go on without them. So a
listing keeps what helps to find the meeting and to get in, a helpline and the mailbox
of a group too, and says "contact the group" in place of a member's name, phone number
or private address. Who that is stands in the source that every listing links to.

Every recovery meeting passes through withhold_people() when it is written, and the gate
rejects what it would change (DATA-RIGHTS.md).

Usage: python3 -m pipeline.anonymity [--check]    # the listings on file
"""
import re
import sys

from .util import DATA, dump_yaml, load_yaml

FIELDS = ("notes", "venue_name")

PHONE = re.compile(r"(?<![\d/=.-])(?:(?:\+?1[-. ]?)?\(?\d{3}\)?[-. /]{0,3}\d{3}[-. ]{0,3}\d{4}"
                   r"|\d{3}-\d{4})(?![\d-])")
MAIL = re.compile(r"[\w.+'&-]+@[\w.-]+\w")
# what is not a person's: the number of a video meeting, of a conference line ...
JOIN = re.compile(
    r"(?:\bids?|\bde identificaci[oó]n|reuni[oó]n|reuni[aã]o|zoom|code|contrase[nñ]a|\bpin"
    r"|pass\w*|\bpw|\bdial(?:[- ]?in)?(?: any of these| one of)?|(?:tele)?conference\w*(?:\.com)?"
    r"|\brooms?|\bmeeting(?: only)?|tap mobile|\bmobile|call[- ]in|phone only|(?:by|via|on the) phone)"
    r"[^\w.]{0,4}(?:(?:is|are|now|no|number|line|call|by|phone|us|usa|id)\b\W{0,4}){0,3}$", re.I)
CODE = re.compile(r"\W{0,4}(?:\(us\w*\)|,,|(?:and |then |the |with )*(?:access|participant"
                  r"|conference|meeting id|pin|pw|pass\w*|code|id)\b)", re.I)
# ... of a helpline, an office, a bus
PUBLIC = re.compile(r"hot ?line|help ?line|customer service|toll[- ]free|transit|\boffice\b"
                    r"|intergroup|visitor|\bvvc\b|reservation|front desk|base access", re.I)
# ... and the mailbox of a group, which says so: apexnaranon, tuesdaystudy
MAILBOX = re.compile(
    r"aca|acoa|a\.?noo?n|nfg|afg|groups?|meeting|mtg|newcomer|seren|recover|hope|days?\b"
    r"|(?:sun|mon|tues|wednes|thurs|fri|satur)day|weds|thurs|night|morning|sunrise|virtual"
    r"|zoom|online|stud(?:y|ies)|steps|sisters|women|moms|dads|pops|grandparents|change"
    r"|courage|healing|clarity|laundry|path|journey|odat|info|contact|outreach|spiritual"
    r"|miracle|freedom|voices|winds|harbor|circle|strength|begin|alone|winners|heart"
    r"|workshop|screen", re.I)

# Words that start with a capital and are not somebody's name
OTHER = (r"(?!(?i:e-?mail|call|text|txt|contacts?|phone|tel|please|pass\w*|zoom|meetings?|group"
         r"|must|first|only|from|this|these|the|us|our|your|for|if|to|in|or|and|at|on|we|you|am"
         r"|pm|est|edt|cst|pst|directions|questions|info\w*|secretary|church|club|center|rooms?"
         r"|suite|building|bldg|hall|door|entrance|unit|section|lot|gate|floor|step|steps"
         r"|tradition|type|intergroup|area|region|central|service|dr|link|id|online|virtual"
         r"|hybrid|no|not|all|any|every|see|visit|check|join|send|use|dial|historic)\b)"
         r"(?!(?:A[KLRZ]|C[AOT]|D[CE]|FL|GA|HI|I[ADLN]|K[SY]|LA|M[ADEINOST]|N[CDEHJMVY]|O[HKR]|PA"
         r"|PR|RI|S[CD]|T[NX]|UT|V[AT]|W[AIVY])\b)")
NAME = r"\b" + OTHER + r"[A-ZÁÉÍÓÚÑ][\w'’]*"
WHO = rf"(?:{NAME}(?:\s+(?:{OTHER}[A-Z]{{1,2}}\b\.?|\.))?(?:\s+in\s+[A-Z]{{2}}\b)?)"  # Dave, Dave C.
FULL = rf"(?:{NAME}(?:\s+{NAME}\.?){{0,2}}(?:\s+\.)?)"  # Dave Carpenter, where nothing else can be meant
ASIDE = r"(?:\s*\([^()\0]{1,25}\))"
ASK = (r"(?i:(?:please\s+|pls\s+)?(?:\b(?:contact|call|phone|text|txt|message|e-?mail|tel"
       r"|reach out(?: to| by)?|get in touch with|send (?:an? )?(?:quick )?(?:text|e-?mail|message))"
       r"\b[\s:./,-]*(?:(?:or|and|to|person|only|inquiry)\b[\s:/,-]*)*)+"
       r"(?:(?:us|me|him|her|them)\b\s*|(?:our |the |a )?(?:meeting |group |zoom )*"
       r"(?:group|secretary|contact|host|coordinator|chair\w*|leader|member)\b[\s:,-]*)?)")
VIA = (r"(?i:\s*(?:[(@:;,/&–-]|\b(?:at|on|or|and|by|via|to|is|also|o|y|text|call|phone|cell|email"
       r"|e-mail|telephone)\b))*\s*")
CONTACT = re.compile(
    rf"(?:(?:(?P<ask>{ASK})(?:(?:{WHO}|{FULL}){ASIDE}?)?|(?:^|(?<=[.;:)/&*]\s)|(?<=\0)|(?<=\0\s)){FULL}|{WHO})"
    rf"{VIA}|[\s(:–-]*)\0(?:{VIA}(?:{WHO}|{FULL})?{VIA}\0)*\)?(?:{ASIDE}(?=\s+(?i:for|if|to)\b))?"
    rf"(?:[\s.,-]*{NAME}\s+[A-Z]\b\.?\s*$)?")
# "Call Dave for the link: 555-201-1234"
LATER = r"(?i:for|to|if|in advance|prior|before|by|via)\b"
FIRST = re.compile(rf"(?P<ask>{ASK})(?:{FULL}{ASIDE}?)(?P<why>\s*{LATER}[^.;!\0]{{0,60}}?)"
                   r"(?:\s+(?:at|on|by|via))?[\s:,.–-]*\0(?:\s*(?i:or|and|[/,&])?\s*\0)*")
ASKED = re.compile(rf"{ASK}{WHO}[^.;!]{{0,60}}$")  # the number is Dave's, whatever it is next to
# "Call Dave prior to the meeting", "Dave at apexnaranon@gmail.com", "Dave C. has the key"
NAMED = re.compile(rf"(?P<ask>{ASK}){WHO}(?=\s+(?:{LATER}|\d|\([A-Za-z]))")
KEEPER = re.compile(rf"(?:(?P<ask>{ASK}){WHO}|(?:^|(?<=[.;:)/&*]\s)){FULL})"
                    r"(?:(?:\s*(?i:\b(?:at|on|via)\b|[@:,-]))+\s*|\s+)(?=[\w.+'&-]+@[\w.-]+\w)")
MEMBER = re.compile(rf"\b(?!Bill W|Tony A){NAME}\s+[A-Z]\b(?:\.(?=\s|$))?(?=\s*(?:[,;(.]|$|(?i:has|is|will|via|by)\b))")
PURPOSE = re.compile(r"[\s.]*(?i:for|if|to|in|or|and|prior|ahead|before|sooner|e-?mail for)\b")
OPEN = re.compile(r"(?i:\b(?:for|if|questions|need|info\w*|to [a-z]+)\b[^.;!]*)$")
REST = re.compile(r"(?i:(?:^|(?<=[.;!?])\s*)(?:for )?(?:more |further |zoom )?"
                  r"(?:info(?:rmation)?|informaci[oó]n|questions|contacts?|tel|call))\W*$"
                  r"|(?<=\w)\s+(?i:is|at|to|or|al)\W*$")


def private(text: str) -> str:
    """The text with a \\0 for each phone number and address of a person."""
    kept = -99  # where the last number ended that is not a person's: a list of them follows

    def phone(found):
        nonlocal kept
        before = text[:found.start()]
        sentence = text[max(before.rfind(end) for end in (". ", "; ", "! ", "\n")) + 1:found.end() + 40]
        if PUBLIC.search(sentence) or not ASKED.search(before) and (
                JOIN.search(before) or CODE.match(text[found.end():]) or found.start() - kept < 6):
            kept = found.end()
            return found[0]
        return "\0"

    hidden = PHONE.sub(phone, text)
    return MAIL.sub(lambda m: m[0] if MAILBOX.search(m[0]) else "\0", hidden)


def without_people(text: str) -> str:
    """The text without members of the group, or "" if there was nothing else in it."""
    def words(found):
        said = "contact the group"
        if (found["ask"] or "").lstrip().lower().startswith("pl"):
            said = "please " + said
        before = found.string[:found.start()]
        if not before.strip() or re.search(r"[.!?*]\s*$", before):
            said = said[0].upper() + said[1:]
        return said if not before or before[-1].isspace() else " " + said

    def group(found):
        before, after = found.string[:found.start()], found.string[found.end():]
        if re.search(r"@[\w.-]+\w\W*(?i:or\s*)?$|[Cc]ontact the group\b[^.]*$", before):
            return " "  # the mailbox of the group is enough, and so is saying it once
        if PURPOSE.match(after) or found["ask"] and OPEN.search(before):
            return words(found)
        return " "

    hidden = private(text)
    out = KEEPER.sub(lambda found: found["ask"] or "", hidden)
    out = FIRST.sub(lambda found: words(found) + found["why"], out)
    out = CONTACT.sub(group, out).replace("\0", " ")
    out = NAMED.sub(words, out)
    if "\0" in hidden:
        out = MEMBER.sub("a member", out)
    if out == text:
        return text
    out = re.sub(r"\s+([,.;!?])", r"\1", re.sub(r"\s+", " ", out))
    out = re.sub(r"([,.;:!?])(?:\s*[,.;:])+", r"\1", out)
    out = re.sub(r"(@[\w.-]+\w) or\b\s*(?=[.,;!?]|$|(?i:for|if|to|at)\b)", r"\1 ", out)
    out = re.sub(r"\b([Pp]lease) please\b", r"\1", out)
    out = re.sub(r"(the group)\. (?=(?:for|if|to)\b)", r"\1 ", out)
    out = re.sub(r"(\*+)\s+\*+$", r"\1", REST.sub("", out)).strip(" ,;:/&|-–")
    return out if re.search(r"[^\W\d_]{3}", out) else ""


def withhold_people(rec: dict) -> bool:
    """Take the members of a 12-step group out of its listing, in place. True if there
    were any."""
    if "recovery-meeting" not in rec.get("categories", []):
        return False
    found = False
    for field in FIELDS:
        said = rec.get(field)
        if said and (kept := without_people(said)) != said:
            found = True
            if kept:
                rec[field] = kept
            else:
                del rec[field]
    return found


def main(argv):
    from .emit import _reflow
    count = 0
    for path in sorted((DATA / "meetings").rglob("*.yaml")):
        records = load_yaml(path) or []
        changed = sum(map(withhold_people, records))
        count += changed
        if changed and "--check" not in argv:
            dump_yaml([_reflow(rec) for rec in records], path)
    print(f"anonymity: {count} meetings named a member")
    if count and "--check" in argv:
        raise SystemExit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
