"""The tools the agent can use. Each tool changes the portfolio data or looks something up."""
import colorsys
import json
import os
import re
import urllib.error
import urllib.request

from cv import date_is_elsewhere, is_project_list, project_part
from guard import SMALL_WORDS, FactCheck, squeeze, words
from portfolio import (ITEM_FIELDS, LINK_FIELDS, MAX_ITEMS, PROFILE_FIELDS, SECTIONS, STYLES, clean_github,
                       clean_item, known_facts, normalise)

NAME_FIELDS = ("name", "location", "title", "organisation")
# Words that add nothing when the rest of the description only repeats the title.
EMPTY_WORDS = SMALL_WORDS | {"certificate", "certification", "certified", "completion", "completed", "course", "courses", "study", "studies", "studied",
                             "programme", "program", "training", "award", "awarded", "received", "degree", "diploma"}


STYLE_NAMES = {"paper": "light and calm", "night": "cards", "bold": "big and strong"}
# Words that ask for another style. "dark" and "light" are not here: in "dark green" they are part of a colour.
STYLE_WORDS = re.compile(r"\b(?:style|styles|look|looks|design|theme|layout|cards?|calm|bold|strong|big|night|plain|"
                         r"simple|modern|fancy)\b", re.I)
# What the accent colour really colours in each style, so that nobody says "the whole page" when it is only a part.
ACCENT_PARTS = {"paper": "the section titles and links", "night": "the dark background, headline and links",
                "bold": "the top part and links"}
ACCENT_PARTS_OWN = {"paper": "the section titles and links", "night": "the headline and links", "bold": "the links"}


class ToolError(Exception):
    """A problem that the AI can read and fix."""


def fetch_github(username):
    request = urllib.request.Request(
        f"https://api.github.com/users/{username}/repos?per_page=30&sort=updated",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "portfolio-agent"},
    )
    if os.getenv("GITHUB_TOKEN"):
        request.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    with urllib.request.urlopen(request, timeout=8) as response:
        return json.load(response)


# A dash with spaces in the organisation line: "Albukhary University – Dean's List, Year 1".
EXTRA = re.compile(r"\s+[-–—]\s+")
# Words after a title that make a normal sentence, so the title must stay: "QRShield AI is an app".
VERBS = {"is", "was", "are", "were", "has", "had", "helps", "shows", "lets", "gives", "makes"}


def extra_details(organisation):
    """Split "School – Top student, 1596/1600 marks" into the school and the details. Short places stay."""
    parts = EXTRA.split(organisation, maxsplit=1)
    if len(parts) == 2 and len(words(parts[1])) > 3:
        return parts[0].strip(" ,"), parts[1].strip(" ,")
    return organisation, ""


def without_repeats(description, title, organisation):
    """Remove the title and the organisation where a description only says them again."""
    text = description.strip().rstrip(".")
    for name in (title, organisation):
        name = name.strip().rstrip(".")
        if not name or not text:
            continue
        before = text[:-len(name)] if text.lower().endswith(name.lower()) else None
        # At the end only after a comma or a dash, or after one or two words: "taught at Hilltop School" stays.
        if before is not None and (re.search(r"[,;:\-–—(]\s*$", before) or len(words(before)) <= 2):
            text = before.rstrip(" ,;:-–—(")
        elif text.lower().startswith(name.lower()):
            rest = text[len(name):]
            first = (words(rest) or [""])[0]
            if re.match(r"\s*[-–—:,.;]", rest) or (rest[:1] == " " and rest.strip()[:1].islower() and first not in VERBS):
                text = rest.lstrip(" -–—:,.;")
    if not text or says_nothing_new(text, f"{title} {organisation}"):
        return ""
    text = text[:1].upper() + text[1:]
    return text + "." if description.strip().endswith(".") else text


def colour_name(colour):
    """#1F3A8A becomes "dark blue", so people understand which colour it is."""
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    hue, light, strength = colorsys.rgb_to_hls(*parts)
    # How light the eye sees it: blue looks much darker than green with the same numbers.
    seen = sum(w * (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4) for w, c in zip((0.2126, 0.7152, 0.0722), parts))
    if light < 0.1:
        return "black"
    if light > 0.93:
        return "white"
    if strength < 0.15:
        name = "grey"
    else:
        degrees = hue * 360
        name = next(n for limit, n in ((15, "red"), (40, "orange"), (65, "yellow"), (170, "green"), (195, "teal"),
                                       (255, "blue"), (290, "purple"), (335, "pink"), (361, "red")) if degrees < limit)
        if name in ("orange", "red") and light < 0.3:
            return "brown" if name == "orange" else "dark red"
    return ("dark " if seen < 0.075 else "light " if light > 0.75 else "") + name


def named(colour):
    return f"{colour_name(colour)} ({colour})"


def says_nothing_new(description, title):
    """True for text such as "Python course completion." below the title "Python Course"."""
    known = words(title)
    return all(w in EMPTY_WORDS or any(w == k or min(len(w), len(k)) >= 4 and (w.startswith(k) or k.startswith(w))
                                       for k in known) for w in words(description))


class Toolbox:
    def __init__(self, portfolio, facts, github=fetch_github, repos=None, cv="", said=None):
        self.portfolio = normalise(portfolio)
        self.facts = facts
        self.cv = cv  # the text of a CV, if the person gave one
        self.said = said  # facts from normal messages, without the CV
        self.github = github
        self.repos = clean_github(repos)  # GitHub projects read now or earlier in this chat
        if self.repos:
            self.facts.add(json.dumps(self.repos))
        self.blocked = []  # (problem, title) of facts that were not saved
        self.not_built_with = []  # (skill, project) left out of "Built with", because the CV does not connect them
        self.asked = ""  # the last message of the person; set_design changes the style only if it asks for one
        self.only_parts = ""  # the parts that got a new colour, if the background of the page did not change
        self.steps = []  # shown to the user, so they can see what the agent did

    def run(self, name, arguments):
        actions = {
            "update_profile": self.update_profile, "save_item": self.save_item, "remove_item": self.remove_item,
            "set_skills": self.set_skills, "set_design": self.set_design, "import_github": self.import_github,
            "add_github_projects": self.add_github_projects,
            "review_portfolio": self.review_portfolio,
        }
        if name not in actions:
            raise ToolError(f"There is no tool called {name}.")
        try:
            return actions[name](**arguments)
        except TypeError as error:
            raise ToolError(f"Wrong arguments for {name}: {error}") from error

    def left_out(self):
        """What was blocked and is still not in the portfolio, so the person can be told."""
        saved, left = squeeze(known_facts(self.portfolio)), []
        for problem, title in self.blocked:
            if squeeze(problem.split('"')[1]) not in saved:
                left.append(f"{problem} ({title})" if title and title not in problem else problem)
        return list(dict.fromkeys(left))

    def _stop_if_invented(self, problems, title=""):
        if problems:
            self.blocked += [(problem, title) for problem in problems]
            listed = ", ".join(dict.fromkeys(problems))
            step = {"ok": False, "text": f"Blocked by the fact check: {listed}"}
            if step not in self.steps:
                self.steps.append(step)
            raise ToolError(f"Not saved. The person never gave you {listed}. Ask them, or leave it out.")

    def _check_field(self, field, value):
        if field == "tech":
            return [p for item in value for p in self.facts.check_name(item)]
        if field in LINK_FIELDS or field == "email":
            return self.facts.check_link(value)
        if field in NAME_FIELDS:
            return self.facts.check_name(value)
        if field == "period":
            return self.facts.check_period(value)
        return self.facts.check_sentence(value)

    def update_profile(self, **fields):
        unknown = [f for f in fields if f not in PROFILE_FIELDS]
        if unknown:
            raise ToolError(f"Unknown profile fields: {unknown}. Use {list(PROFILE_FIELDS)}.")
        cleaned = normalise({"profile": fields})["profile"]
        rejected = [f for f, value in fields.items() if value and not cleaned[f]]
        if rejected:
            raise ToolError(f"These values are not valid: {rejected}.")
        self._stop_if_invented([p for f in fields for p in self._check_field(f, cleaned[f])])
        changed = [f for f in fields if self.portfolio["profile"][f] != cleaned[f]]
        for field in changed:
            self.portfolio["profile"][field] = cleaned[field]
        saved, deleted = [f for f in changed if cleaned[f]], [f for f in changed if not cleaned[f]]
        for verb, names in (("Updated", saved), ("Deleted", deleted)):
            if names:
                self.steps.append({"ok": True, "text": f"{verb} {', '.join(names)}"})
        return {"saved": {f: cleaned[f] for f in saved}, "deleted": deleted}

    def save_item(self, section, id=None, **fields):
        if section not in SECTIONS:
            raise ToolError(f"Unknown section. Use one of {list(SECTIONS)}.")
        unknown = [f for f in fields if f not in ITEM_FIELDS[section]]
        if unknown:
            raise ToolError(f"{section} does not have {unknown}. Use {list(ITEM_FIELDS[section])}.")
        items = self.portfolio[section]
        old = next((item for item in items if id and item["id"] == id), None)
        if id and not old:
            raise ToolError(f"There is no item with id {id} in {section}. Leave id out to add a new one.")
        if not old and len(items) >= MAX_ITEMS:
            raise ToolError(f"{section} is full ({MAX_ITEMS} items). Remove one first.")
        new = clean_item(section, {**(old or {}), **fields})
        if not new["title"]:
            raise ToolError("Every item needs a title.")
        if section == "projects" and "title" in fields and is_project_list(new["title"]):
            raise ToolError(f'"{new["title"]}" is a heading, not a project. Call save_item once for each project '
                            "under it, with the name of that project as the title.")
        if not old and any(item["title"].lower() == new["title"].lower() for item in items):
            raise ToolError(f'"{new["title"]}" is already in {section}. Use its id to change it.')
        if "period" in fields and not self.facts.is_date(new["period"]):
            new["period"] = ""
        problems = [p for f in fields for p in self._check_field(f, new[f])]
        if ("period" in fields and new["period"] and not problems and self.cv
                and date_is_elsewhere(self.cv, new["title"], new["period"])
                and not (self.said and not self.said.check_period(new["period"]))):
            problems.append(f'the date "{new["period"]}"')
        self._stop_if_invented(problems, new["title"])
        left = self._tech_not_in_project(new) if section == "projects" and "tech" in fields else []
        if left:
            new["tech"] = [t for t in new["tech"] if t not in left]
            self.not_built_with += [(t, new["title"]) for t in left]
        if section != "projects":
            # The AI sometimes puts details in the organisation line. They belong in the description.
            new["organisation"], details = extra_details(new["organisation"])
            if section == "education":
                # Sometimes the details go into the title instead: "Bachelor of Science - Dean's List, Year 1".
                new["title"], more = extra_details(new["title"])
                details = "; ".join(d for d in (more, details) if d)
            if details and squeeze(details) not in squeeze(new["description"]):
                start = new["description"].rstrip()
                new["description"] = (f"{start}{'' if start.endswith(('.', '!', '?')) else '.'} {details}" if start
                                       else details)[:600]
            new["description"] = without_repeats(new["description"], new["title"], new["organisation"])
        if old:
            items[items.index(old)] = new
        else:
            items.append(new)
        text = f'{"Changed" if old else "Added"} {new["title"]} in {section}'
        self.steps.append({"ok": True, "text": text + (f'. Left out of Built with: {", ".join(left)}' if left else "")})
        result = {"saved": new}
        if left:
            result["not_added_to_built_with"] = left
            result["note"] = ("These skills are in the CV, but not in the part about this project, so they were left "
                              "out. Do not add them again unless the person says that this project uses them.")
        return result

    def _tech_not_in_project(self, item):
        """A skill in "Built with" must stand in the part of the CV about this project, not just anywhere in it.
        Allowed too: what the person wrote in the chat, and the language of a GitHub project with this name."""
        others = [p["title"] for p in self.portfolio["projects"]]
        part = project_part(self.cv, item["title"], others) if self.cv else None
        if part is None:
            return []  # the project is not in a CV, or its name was changed: the normal fact check is enough
        here = FactCheck(part)
        github = {r["language"].lower() for r in self.repos if r["language"]
                  and (squeeze(r["name"]) == squeeze(item["title"]) or squeeze(r["name"]) in squeeze(part))}
        return [t for t in item["tech"] if here.check_name(t) and t.lower() not in github
                and not (self.said and not self.said.check_name(t))]

    def remove_item(self, section, id):
        if section not in SECTIONS:
            raise ToolError(f"Unknown section. Use one of {list(SECTIONS)}.")
        item = next((i for i in self.portfolio[section] if i["id"] == id), None)
        if not item:
            raise ToolError(f"There is no item with id {id} in {section}.")
        self.portfolio[section].remove(item)
        self.steps.append({"ok": True, "text": f'Removed {item["title"]} from {section}'})
        return {"removed": item["title"]}

    def set_skills(self, groups):
        cleaned = normalise({"skills": groups})["skills"]
        self._stop_if_invented([p for g in cleaned for item in g["items"] for p in self.facts.check_name(item)])
        self.portfolio["skills"] = cleaned
        self.steps.append({"ok": True, "text": f'Set {sum(len(g["items"]) for g in cleaned)} skills'})
        return {"saved": cleaned}

    def set_design(self, style=None, accent=None, background=None):
        if style is not None and style not in STYLES:
            raise ToolError(f"Unknown style. Use one of {list(STYLES)}.")
        for name, colour in (("accent", accent), ("background", background)):
            if colour is not None and not re.match(r"^#[0-9a-fA-F]{6}$", str(colour)) and (name, colour) != ("background", ""):
                raise ToolError(f"The {name} must be a colour code such as #1F3A8A.")
        design, old = self.portfolio["design"], dict(self.portfolio["design"])
        kept = ""
        if style not in (None, old["style"]) and self.asked and not STYLE_WORDS.search(self.asked):
            # The AI sometimes changes the style when the person only asked for a colour. Change only what was asked.
            style, kept = None, STYLE_NAMES[old["style"]]
        design.update({k: v if k == "style" else v.upper() for k, v in
                       (("style", style), ("accent", accent), ("background", background)) if v is not None})
        own, changed = design["background"], []
        if design["style"] != old["style"]:
            changed.append(f"the style to {STYLE_NAMES[design['style']]}")
        if own != old["background"]:
            changed.append(f"the background of the whole page to {named(own) if own else 'the normal one of this style'}")
        if design["accent"] != old["accent"]:
            parts = (ACCENT_PARTS_OWN if own else ACCENT_PARTS)[design["style"]]
            changed.append(f"the colour of {parts} to {named(design['accent'])}")
            self.only_parts = parts
        # The dark style makes its background from the accent, so there the whole page changes too.
        whole = own != old["background"] or design["style"] == "night" and not own
        if whole:
            self.only_parts = ""
        text = "Changed " + " and ".join(changed) if changed else "The design already looks like this"
        self.steps.append({"ok": True, "text": text})
        result = {"design": design, "what_changed": text}
        if kept:
            result["style_kept"] = (f"The style stays {kept}, because the person did not ask for another style. "
                                    "Do not say that the style changed.")
        if changed and not whole:
            result["note"] = (f"The page still has its own background {named(own)}. " if own else
                              "The page still has the normal background of the style. ") + (
                "If the person wants another colour for the whole page, call set_design again with background. "
                "Do not say that the whole page has a new colour.")
        return result

    def import_github(self, username):
        username = str(username).strip().rstrip("/").split("/")[-1].lstrip("@")
        if not re.match(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$", username):
            raise ToolError("That is not a valid GitHub username.")
        self._stop_if_invented([] if username.lower() in self.facts.text else [f'the GitHub username "{username}"'])
        try:
            repos = self.github(username)
        except urllib.error.HTTPError as error:
            raise ToolError("GitHub has no user with that name." if error.code == 404
                            else "GitHub is busy now. Ask the person to describe the projects.") from error
        except (OSError, ValueError) as error:
            raise ToolError("GitHub did not answer. Ask the person to describe the projects.") from error
        self.repos = clean_github([{**r, "repo": r.get("html_url"), "link": r.get("homepage")}
                                   for r in repos if isinstance(r, dict) and not r.get("fork")])
        self.facts.add(json.dumps(self.repos))
        self.steps.append({"ok": True, "text": f"Read {len(self.repos)} public projects from GitHub"})
        return {"projects": self.repos,
                "note": "Nothing is added yet. Ask which projects to add, unless they already said."}

    def add_github_projects(self, names):
        """Copy projects straight from GitHub, so the links and languages are always right."""
        if not self.repos:
            raise ToolError("No GitHub projects were read yet. Use import_github first.")
        saved, missing = [], []
        for name in names if isinstance(names, list) else [names]:
            repo = next((r for r in self.repos if squeeze(r["name"]) == squeeze(str(name))), None)
            if not repo:
                missing.append(str(name))
                continue
            title = " ".join(w.capitalize() if w.islower() else w for w in re.split(r"[-_]+", repo["name"]) if w)
            items = self.portfolio["projects"]
            old = next((i for i in items if squeeze(i["title"]) == squeeze(title)), None)
            if not old and len(items) >= MAX_ITEMS:
                raise ToolError(f"projects is full ({MAX_ITEMS} items). Remove one first.")
            facts = {"title": title, "description": repo["description"], "repo": repo["repo"], "link": repo["link"],
                     "tech": [repo["language"]] if repo["language"] else []}
            if old:
                old.update({k: v for k, v in facts.items() if v and not (k in ("description", "tech") and old[k])})
            else:
                items.append(clean_item("projects", facts))
            self.steps.append({"ok": True, "text": f'{"Completed" if old else "Added"} {title} from GitHub'})
            saved.append(old or items[-1])
        return {"saved": saved, "not_found": missing}

    def review_portfolio(self):
        p, missing = self.portfolio, []
        profile = p["profile"]
        for field, label in (("name", "name"), ("headline", "a one-line headline"), ("about", "a short about text"),
                             ("email", "a contact email")):
            if not profile[field]:
                missing.append(label)
        if not p["projects"]:
            missing.append("at least one project")
        missing += [f'a description for {i["title"]}' for i in p["projects"] if not i["description"]]
        missing += [f'a link for {i["title"]}' for i in p["projects"] if not (i["link"] or i["repo"])]
        if not p["skills"]:
            missing.append("skills")
        if not (p["education"] or p["experience"]):
            missing.append("education or experience")
        count = f"{len(missing)} thing{'' if len(missing) == 1 else 's'} missing: {'; '.join(missing)}"
        self.steps.append({"ok": True, "text": f"Checked the portfolio. {count if missing else 'Nothing is missing'}"})
        return {"missing": missing, "ready": not missing}


def _tool(name, description, properties, required=()):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties, "required": list(required)}}}


TEXT = {"type": "string"}
TEXT_LIST = {"type": "array", "items": TEXT}
SECTION = {"type": "string", "enum": list(SECTIONS)}

TOOL_LIST = [
    _tool("update_profile", "Save facts about the person. Send only the fields that change. Send an empty text to "
          "delete a field.", {f: TEXT for f in PROFILE_FIELDS}),
    _tool("save_item", "Add one project, job, degree, certificate or achievement, or change one by its id. Projects use title, "
          "description, tech, link (live page) and repo. The other sections use title, organisation, period and "
          "description. organisation is only the name of the employer, school or the place that gave the certificate or award, "
          "with its town if given: send it if the person gave it. Awards, marks, majors and other details go in the "
          "description, not in organisation. Send period only if the person gave that date. Leave the description out if it would "
          "only repeat the title.", {"section": SECTION, "id": TEXT, "title": TEXT, "description": TEXT, "organisation": TEXT,
                           "period": TEXT, "tech": TEXT_LIST, "link": TEXT, "repo": TEXT}, ["section"]),
    _tool("remove_item", "Delete one item by its id.", {"section": SECTION, "id": TEXT}, ["section", "id"]),
    _tool("set_skills", "Replace the whole skills list. Include the old skills that should stay. Keep the groups and "
          "every skill of the CV.",
          {"groups": {"type": "array", "items": {"type": "object", "properties": {"group": TEXT, "items": TEXT_LIST},
                                                 "required": ["group", "items"]}}}, ["groups"]),
    _tool("set_design", "Change the look. Send only what should change. paper = light and calm, night = cards on a dark "
          "background (or on the background colour), bold = big coloured top. Projects are cards in every style. accent = the colour of links and small parts only. background = the colour "
          "of the WHOLE page: use it when the person wants the whole page, the whole portfolio, everything or the "
          "background in a colour. Any colour is fine, the text colour changes by itself. An empty background gives "
          "back the normal background of the style. Colours are codes such as #1F3A8A.",
          {"style": {"type": "string", "enum": list(STYLES)}, "accent": TEXT, "background": TEXT}),
    _tool("import_github", "Read a person's public GitHub projects. It does not add them to the portfolio.",
          {"username": TEXT}, ["username"]),
    _tool("add_github_projects", "Add projects that import_github found, with their real links. Also fills in missing "
          "links of projects that are already there. Use this instead of save_item for GitHub projects.",
          {"names": TEXT_LIST}, ["names"]),
    _tool("review_portfolio", "List what is still missing in the portfolio.", {}),
]
