"""The portfolio data: its shape, its limits and how it is cleaned.

The AI never writes HTML. It only fills this data, and render.py turns the data into a web page.
"""
import re
import uuid

STYLES = ("paper", "night", "bold")
SECTIONS = ("projects", "experience", "education", "certificates", "achievements")
PROFILE_FIELDS = ("name", "headline", "about", "location", "email", "phone", "github", "linkedin", "website")
ITEM_FIELDS = {
    "projects": ("title", "description", "tech", "link", "repo"),
    "experience": ("title", "organisation", "period", "description"),
    "education": ("title", "organisation", "period", "description"),
    "certificates": ("title", "organisation", "period", "description"),
    "achievements": ("title", "organisation", "period", "description"),
}
LINK_FIELDS = ("github", "linkedin", "website", "link", "repo")
MAX_ITEMS = 15


def empty_portfolio():
    return {
        "profile": {field: "" for field in PROFILE_FIELDS},
        "skills": [],
        "projects": [],
        "experience": [],
        "education": [],
        "certificates": [],
        "achievements": [],
        "design": {"style": "paper", "accent": "#2347C5", "background": ""},  # "" = the background of the style
    }


def no_doubles(values):
    """Keep each value once: "Python, Python" becomes "Python"."""
    return list({v.lower(): v for v in reversed(values)}.values())[::-1]


def clean_text(value, limit=160):
    if not isinstance(value, (str, int, float)):
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()[:limit]


def clean_url(value):
    """Keep only normal web links. Anything else (for example javascript:) becomes empty."""
    url = clean_text(value, 300)
    if not url:
        return ""
    if not re.match(r"^[a-z][a-z0-9+.-]*:", url, re.I):
        url = "https://" + url
    return url if re.match(r"^https?://[^\s\"'<>]+\.[^\s\"'<>]+$", url, re.I) else ""


def clean_email(value):
    email = clean_text(value, 120)
    return email if re.match(r"^[^@\s\"'<>]+@[^@\s\"'<>]+\.[^@\s\"'<>]+$", email) else ""


def clean_item(section, raw):
    raw = raw if isinstance(raw, dict) else {}
    item = {"id": re.sub(r"[^A-Za-z0-9]", "", clean_text(raw.get("id"), 12)) or uuid.uuid4().hex[:6]}
    for field in ITEM_FIELDS[section]:
        value = raw.get(field)
        if field == "tech":
            item[field] = no_doubles([t for t in (clean_text(v, 40) for v in (value if isinstance(value, list) else [])) if t])[:12]
        elif field in LINK_FIELDS:
            item[field] = clean_url(value)
        else:
            item[field] = clean_text(value, 600 if field == "description" else 160)
    item["description"] = without_title(item["description"], item["title"])
    return item


def without_title(description, title):
    """Remove the title from the start of a description, so the page does not say the same thing twice."""
    if title and description.lower().startswith(title.lower()):
        rest = description[len(title):]
        if not rest.strip(" .") or re.match(r"\s*[-–—:,.]\s", rest):
            rest = rest.lstrip(" -–—:,.")
            return rest[:1].upper() + rest[1:]
    return description


def normalise(raw):
    """Turn anything the browser sends into a safe, complete portfolio."""
    raw = raw if isinstance(raw, dict) else {}
    result = empty_portfolio()

    profile = raw.get("profile") if isinstance(raw.get("profile"), dict) else {}
    for field in PROFILE_FIELDS:
        value = profile.get(field)
        if field == "email":
            result["profile"][field] = clean_email(value)
        elif field in LINK_FIELDS:
            result["profile"][field] = clean_url(value)
        else:
            result["profile"][field] = clean_text(value, 900 if field == "about" else 160)

    for group in (raw.get("skills") if isinstance(raw.get("skills"), list) else [])[:14]:
        if not isinstance(group, dict):
            continue
        items = group.get("items") if isinstance(group.get("items"), list) else []
        items = no_doubles([i for i in (clean_text(v, 40) for v in items) if i])[:30]
        if items:
            result["skills"].append({"group": clean_text(group.get("group"), 40) or "Skills", "items": items})

    for section in SECTIONS:
        items = raw.get(section) if isinstance(raw.get(section), list) else []
        cleaned = [clean_item(section, item) for item in items[:MAX_ITEMS]]
        result[section] = [item for item in cleaned if item["title"]]

    design = raw.get("design") if isinstance(raw.get("design"), dict) else {}
    if design.get("style") in STYLES:
        result["design"]["style"] = design["style"]
    for field in ("accent", "background"):
        colour = clean_text(design.get(field), 7)
        if re.match(r"^#[0-9a-fA-F]{6}$", colour):
            result["design"][field] = colour.upper()
    return result


def clean_github(raw):
    """The public GitHub projects that were read earlier in the chat."""
    found = []
    for repo in (raw if isinstance(raw, list) else [])[:20]:
        if isinstance(repo, dict) and clean_text(repo.get("name")):
            topics = repo.get("topics") if isinstance(repo.get("topics"), list) else []
            found.append({
                "name": clean_text(repo["name"]), "description": clean_text(repo.get("description"), 300),
                "language": clean_text(repo.get("language"), 40), "topics": [clean_text(t, 40) for t in topics[:10]],
                "repo": clean_url(repo.get("repo")), "link": clean_url(repo.get("link")),
            })
    return found


def known_facts(portfolio):
    """All the text already saved in the portfolio. It passed the fact check before."""
    found = [v for v in portfolio["profile"].values()]
    for group in portfolio["skills"]:
        found += [group["group"], *group["items"]]
    for section in SECTIONS:
        for item in portfolio[section]:
            for field in ITEM_FIELDS[section]:
                found += item[field] if isinstance(item[field], list) else [item[field]]
    return "\n".join(v for v in found if v)
