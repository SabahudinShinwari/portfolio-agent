"""The tools the agent can use. Each tool changes the portfolio data or looks something up."""
import json
import os
import re
import urllib.error
import urllib.request

from portfolio import (ITEM_FIELDS, LINK_FIELDS, MAX_ITEMS, PROFILE_FIELDS, SECTIONS, STYLES, clean_item,
                       clean_text, normalise)

NAME_FIELDS = ("name", "location", "title", "organisation")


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


class Toolbox:
    def __init__(self, portfolio, facts, github=fetch_github):
        self.portfolio = normalise(portfolio)
        self.facts = facts
        self.github = github
        self.steps = []  # shown to the user, so they can see what the agent did

    def run(self, name, arguments):
        actions = {
            "update_profile": self.update_profile, "save_item": self.save_item, "remove_item": self.remove_item,
            "set_skills": self.set_skills, "set_design": self.set_design, "import_github": self.import_github,
            "review_portfolio": self.review_portfolio,
        }
        if name not in actions:
            raise ToolError(f"There is no tool called {name}.")
        try:
            return actions[name](**arguments)
        except TypeError as error:
            raise ToolError(f"Wrong arguments for {name}: {error}") from error

    def _stop_if_invented(self, problems):
        if problems:
            listed = ", ".join(dict.fromkeys(problems))
            self.steps.append({"ok": False, "text": f"Blocked by the fact check: {listed}"})
            raise ToolError(f"Not saved. The person never gave you {listed}. Ask them, or leave it out.")

    def _check_field(self, field, value):
        if field == "tech":
            return [p for item in value for p in self.facts.check_name(item)]
        if field in LINK_FIELDS or field == "email":
            return self.facts.check_link(value)
        if field in NAME_FIELDS:
            return self.facts.check_name(value)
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
        for field in fields:
            self.portfolio["profile"][field] = cleaned[field]
        self.steps.append({"ok": True, "text": "Updated " + ", ".join(fields)})
        return {"saved": {f: cleaned[f] for f in fields}}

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
        if not old and any(item["title"].lower() == new["title"].lower() for item in items):
            raise ToolError(f'"{new["title"]}" is already in {section}. Use its id to change it.')
        self._stop_if_invented([p for f in fields for p in self._check_field(f, new[f])])
        if old:
            items[items.index(old)] = new
        else:
            items.append(new)
        self.steps.append({"ok": True, "text": f'{"Changed" if old else "Added"} {new["title"]} in {section}'})
        return {"saved": new}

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

    def set_design(self, style=None, accent=None):
        if style is not None:
            if style not in STYLES:
                raise ToolError(f"Unknown style. Use one of {list(STYLES)}.")
            self.portfolio["design"]["style"] = style
        if accent is not None:
            if not re.match(r"^#[0-9a-fA-F]{6}$", str(accent)):
                raise ToolError("The accent must be a colour code such as #1F3A8A.")
            self.portfolio["design"]["accent"] = accent.upper()
        self.steps.append({"ok": True, "text": "Changed the design"})
        return {"design": self.portfolio["design"]}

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
        found = [{
            "title": clean_text(r.get("name")), "description": clean_text(r.get("description") or "", 300),
            "language": clean_text(r.get("language") or ""), "repo": clean_text(r.get("html_url"), 300),
            "link": clean_text(r.get("homepage") or "", 300),
        } for r in repos if isinstance(r, dict) and not r.get("fork")][:20]
        self.facts.add(json.dumps(found))
        self.steps.append({"ok": True, "text": f"Read {len(found)} public projects from GitHub"})
        return {"projects": found, "note": "Nothing is added yet. Ask which projects to add, unless they already said."}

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
        self.steps.append({"ok": True, "text": f"Checked the portfolio: {len(missing)} things missing"})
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
    _tool("save_item", "Add one project, job, degree or achievement, or change one by its id. Projects use title, "
          "description, tech, link (live page) and repo. The other sections use title, organisation, period and "
          "description.", {"section": SECTION, "id": TEXT, "title": TEXT, "description": TEXT, "organisation": TEXT,
                           "period": TEXT, "tech": TEXT_LIST, "link": TEXT, "repo": TEXT}, ["section"]),
    _tool("remove_item", "Delete one item by its id.", {"section": SECTION, "id": TEXT}, ["section", "id"]),
    _tool("set_skills", "Replace the whole skills list. Include the old skills that should stay.",
          {"groups": {"type": "array", "items": {"type": "object", "properties": {"group": TEXT, "items": TEXT_LIST},
                                                 "required": ["group", "items"]}}}, ["groups"]),
    _tool("set_design", "Change the look. paper = light and calm, night = dark with cards, bold = big coloured top. "
          "accent is a colour code such as #1F3A8A.",
          {"style": {"type": "string", "enum": list(STYLES)}, "accent": TEXT}),
    _tool("import_github", "Read a person's public GitHub projects. It does not add them to the portfolio.",
          {"username": TEXT}, ["username"]),
    _tool("review_portfolio", "List what is still missing in the portfolio.", {}),
]
