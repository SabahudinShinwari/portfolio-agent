"""Reading a CV: clean the text, find hidden links, and check that the agent did not forget anything."""
import re

from guard import MONTH, SMALL_WORDS, FactCheck, squeeze, words
from portfolio import SECTIONS, known_facts

HEADINGS = ("education", "experience", "skills", "projects", "certificat", "objective", "summary", "employment",
            "volunteer", "languages", "curriculum vitae", "resume", "achievements", "awards")
MORE_HEADINGS = ("training", "courses", "honours", "honors", "profile", "about", "research", "publications")
REFERENCES = re.compile(r"^[ \t]*(?:references?|referees?)[ \t]*:?[ \t]*$.*", re.I | re.M | re.S)
LINKS_TITLE = "Links in this file:"
LABEL = re.compile(r"^([A-Z][\w &/,-]{1,40}):(?!:)\s*")
YEAR = re.compile(r"\b(?:19|20)\d\d\b")
PROJECT_LIST = re.compile(r"^(?:(?:other|more|additional|further|small|smaller|minor|selected|personal|academic|university) )?"
                          r"projects$|^other project$", re.I)
BULLET = re.compile(r"^[•▪●◦*–-]\s*")


def looks_like_cv(text):
    """A CV has several of the usual headings, and nearly always an email address."""
    lines = [line.strip().lower() for line in text.splitlines() if len(line.strip()) < 60]
    headings = sum(any(line.startswith(h) or line.endswith(h) for line in lines) for h in HEADINGS)
    return headings >= 3 and bool(re.search(r"[^@\s]+@[^@\s]+\.\w+", text))


def without_references(text):
    """Other people's names, emails and phone numbers do not need to go to the AI."""
    found = REFERENCES.search(text)
    return text[:found.start()].rstrip() if found and found.start() > len(text) * 0.5 else text


def web_links(pages):
    """Web addresses that are hidden behind words such as GitHub or Live Demo."""
    links = []
    for page in pages:
        for note in page.get("/Annots") or []:
            action = note.get_object().get("/A") or {}
            link = str(action.get_object().get("/URI", "")) if hasattr(action, "get_object") else ""
            if link.lower().startswith(("http://", "https://")) and link not in links:
                links.append(link[:300])
    return links[:30]


def is_project_list(title):
    """True for a heading such as "Other projects". It is not the name of a project."""
    return bool(PROJECT_LIST.match(" ".join(words(title))))


def _lines(text):
    """Give (section, line) for every useful line of a CV. Lines that continue a skills list are joined."""
    section, found = "", []
    for raw in text.split(LINKS_TITLE)[0].splitlines():
        line, bullet = BULLET.sub("", raw.strip()), bool(BULLET.match(raw.strip()))
        low = line.lower()
        if not line:
            continue
        if not bullet and len(line) < 45 and not re.search(r"[\d,|:]", line) and (
                any(low.startswith(h) or low.endswith(h) for h in HEADINGS + MORE_HEADINGS)):
            section = low
        elif section and not re.search(r"@|\+?\d[\d\s-]{7,}\d", line):
            before = found[-1] if found and found[-1][0] == section and not bullet else None
            goes_on = before and (line[0].islower() or "skill" in section and LABEL.match(before[1])
                                  and not LABEL.match(line)
                                  or _has_projects(before[1]) and before[1].endswith((";", ",")))
            if goes_on:
                before[1] += " " + line
            else:
                found.append([section, line])
    return found


def _has_projects(line):
    label = LABEL.match(line)
    return bool(label and "project" in label[1].lower())


def not_used_yet(text, portfolio):
    """Compare a CV with the portfolio and list what is not in it. The AI decides what belongs there."""
    facts = known_facts(portfolio)
    known = set(words(facts))
    skills = squeeze(" ".join(i for g in portfolio["skills"] for i in g["items"]))
    titles = [item["title"] for section in SECTIONS for item in portfolio[section]]
    projects = squeeze(" ".join(p["title"] for p in portfolio["projects"]))
    missing, used = [], set()
    for section, line in _lines(text):
        if section.startswith(("professional summary", "summary", "objective", "profile", "about")):
            continue
        label = LABEL.match(line)
        rest = line[label.end():] if label else line
        parts = [p.strip(" .") for p in re.split(r"[,;|](?![^(]*\))", rest) if p.strip(" .")]
        is_list = "skill" in section or "language" in section or _has_projects(line)
        if label and "author" in label[1].lower():
            continue
        if is_list and len(parts) > 1:
            # Every small project needs its own title. A name inside the description of another project is not enough.
            place = projects if _has_projects(line) else skills
            left = [p for p in parts if squeeze(re.sub(r"\(.*?\)", "", p)) not in place]
            if left:
                missing.append(f"{label[1] if label else section}: {', '.join(left)}"
                               + (" (save each one as its own project)" if _has_projects(line) else ""))
        elif any(h in section for h in ("certificat", "award", "achievement", "training", "courses")):
            # Here every line is one item, so it must match the title of one item.
            match = next((t for t in titles if t not in used and _same(t, line)), None)
            if match:
                used.add(match)
            elif len(words(line)) > 2:
                missing.append(line)
        else:
            useful = [w for w in words(line) if len(w) > 2 and w not in SMALL_WORDS]
            if len(useful) > 2 and sum(w not in known for w in useful) > len(useful) / 2:
                missing.append(line)
    if not portfolio["profile"]["name"]:
        # The name stands at the top of a CV, before the first heading, so the lines above never look at it.
        missing.insert(0, "the name of the person, at the top of the CV. Save it with update_profile")
    for team in dict.fromkeys(re.findall(r"\bteam of \w+", text, re.I)):
        if team.lower() not in facts.lower():
            missing.append(f'the words "{team}" in the description of that work')
    for section in SECTIONS[1:]:
        for item in portfolio[section]:
            if not item["organisation"]:
                missing.append(f'place or organisation of "{item["title"]}" in {section}, if the CV gives it')
            dated = next((line for _, line in _lines(text) if _same(item["title"], line) and YEAR.search(line)), None)
            if dated and not item["period"]:
                missing.append(f'date of "{item["title"]}" in {section}. The CV says: {dated}')
    return missing[:45]


def project_part(text, title, others=()):
    """The lines of a CV about one project: from its name to the next heading or the next known project.
    None if the name is not in the CV. Where the name is found more than once, all those parts count."""
    lines = [line.strip() for line in text.split(LINKS_TITLE)[0].splitlines() if line.strip()]
    others = [o for o in others if squeeze(o) != squeeze(title)]
    parts = []
    for start, line in enumerate(lines):
        if not _same(title, line):
            continue
        part = [line]
        for nxt in lines[start + 1:]:
            low = BULLET.sub("", nxt).lower()
            heading = (not BULLET.match(nxt) and len(nxt) < 45 and not re.search(r"[\d,|:]", nxt)
                       and any(low.startswith(h) or low.endswith(h) for h in HEADINGS + MORE_HEADINGS))
            if heading or any(_same(o, nxt) for o in others):
                break
            part.append(nxt)
        parts.append("\n".join(part))
    return "\n".join(parts) if parts else None


def date_is_elsewhere(text, title, period):
    """True if the CV shows this item with no date or another date, so the AI took the date from a different item."""
    lines = [line.strip() for line in text.split(LINKS_TITLE)[0].splitlines() if line.strip()]
    dated = [line for line in lines if YEAR.search(line)]
    if sum(_only_date(line) for line in dated) * 2 > len(dated):
        return False  # this CV keeps its dates in a separate column, so the lines say nothing
    places = [i for i, line in enumerate(lines) if _same(title, line)]
    for i in places:
        near = lines[i:i + 2] + ([lines[i - 1]] if i and _only_date(lines[i - 1]) else [])
        if i + 1 < len(lines) and BULLET.match(lines[i]) and BULLET.match(lines[i + 1]):
            near.remove(lines[i + 1])  # the next point of a list is another item
        if not FactCheck("\n".join(near)).check_period(period):
            return False
    return bool(places)


def _only_date(line):
    return bool(YEAR.search(line)) and len(re.findall(r"[^\W\d]{3,}", re.sub(MONTH, "", line.lower()))) < 2


def _same(title, line):
    if squeeze(title) in squeeze(line):
        return True
    parts, there = [w for w in words(title) if w not in SMALL_WORDS], set(words(line))
    return bool(parts) and sum(w in there for w in parts) >= len(parts) * 0.85
