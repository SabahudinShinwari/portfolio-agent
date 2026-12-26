import io
import sys
import urllib.error
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]

import app as web
from fake_ai import FakeAI
from cv import date_is_elsewhere, looks_like_cv, not_used_yet, without_references
from guard import FactCheck, separate
from portfolio import STYLES, empty_portfolio, normalise
from render import BACKGROUNDS, contrast, night_colours, own_colours, readable, render
from tools import ToolError, Toolbox, colour_name

REPOS = [{"name": "weather-bot", "description": "Daily weather", "language": "Python", "fork": False, "topics": ["telegram"],
          "html_url": "https://github.com/sam-dev/weather-bot", "homepage": ""},
         {"name": "copied", "fork": True, "html_url": "https://github.com/sam-dev/copied"}]


def toolbox(said, portfolio=None, github=lambda _name: REPOS):
    return Toolbox(portfolio or empty_portfolio(), FactCheck(said), github)


@pytest.fixture
def ai(monkeypatch):
    fake = FakeAI()
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setenv("LLM_BASE_URL", fake.url)
    web.recent.clear()
    return fake


def talk(text, portfolio=None):
    return web.app.test_client().post("/api/chat", json={
        "messages": [{"role": "user", "content": text}], "portfolio": portfolio})


# The fact check

def test_true_facts_are_saved():
    box = toolbox("I am Sam Lee from Penang. I know Python, JS and scikit-learn. mail sam@site.com")
    box.run("update_profile", {"name": "Sam Lee", "location": "Penang", "email": "sam@site.com"})
    box.run("set_skills", {"groups": [{"group": "Programming", "items": ["Python", "JavaScript", "sklearn"]}]})
    assert box.portfolio["profile"]["name"] == "Sam Lee"
    assert box.portfolio["skills"][0]["items"] == ["Python", "JavaScript", "sklearn"]


@pytest.mark.parametrize("tool,arguments", [
    ("set_skills", {"groups": [{"group": "AI", "items": ["Python", "TensorFlow"]}]}),
    ("update_profile", {"email": "sam@invented.com"}),
    ("update_profile", {"headline": "Award-winning expert developer"}),
    ("update_profile", {"about": "I have 5 years of work behind me."}),
    ("update_profile", {"linkedin": "https://linkedin.com/in/samlee"}),
    ("save_item", {"section": "experience", "title": "Engineer", "organisation": "Google"}),
    ("save_item", {"section": "projects", "title": "Shop", "tech": ["Java"]}),
    ("import_github", {"username": "somebody-else"}),
])
def test_invented_facts_are_blocked(tool, arguments):
    box = toolbox("I am Sam Lee. I know Python and JavaScript. I made a shop app.")
    with pytest.raises(ToolError):
        box.run(tool, arguments)
    assert box.portfolio == empty_portfolio()
    assert box.steps[-1]["ok"] is False


def test_spelling_mistakes_can_be_corrected():
    box = toolbox("i am studant of computr scince at Penang univercity")
    box.run("save_item", {"section": "education", "title": "Computer Science", "organisation": "Penang University"})
    assert box.portfolio["education"][0]["title"] == "Computer Science"


# The tools

def test_add_change_and_remove_an_item():
    box = toolbox("My project is Bus Time. It is also called Bus Time Two")
    item = box.run("save_item", {"section": "projects", "title": "Bus Time", "description": "Shows buses."})["saved"]
    with pytest.raises(ToolError):
        box.run("save_item", {"section": "projects", "title": "bus time"})
    box.run("save_item", {"section": "projects", "id": item["id"], "title": "Bus Time Two"})
    assert box.portfolio["projects"][0]["title"] == "Bus Time Two"
    assert box.portfolio["projects"][0]["description"] == "Shows buses."
    box.run("remove_item", {"section": "projects", "id": item["id"]})
    assert box.portfolio["projects"] == []


def test_github_projects_are_read_without_forks():
    box = toolbox("my github is github.com/sam-dev")
    found = box.run("import_github", {"username": "https://github.com/sam-dev/"})["projects"]
    assert [p["name"] for p in found] == ["weather-bot"]
    assert box.portfolio["projects"] == []
    box.run("save_item", {"section": "projects", "title": "Weather Bot", "repo": found[0]["repo"], "tech": ["Python"]})
    assert box.portfolio["projects"][0]["repo"] == "https://github.com/sam-dev/weather-bot"


def test_github_problems_are_explained():
    def missing(_name):
        raise urllib.error.HTTPError("", 404, "", None, None)
    with pytest.raises(ToolError, match="no user"):
        toolbox("github sam-dev", github=missing).run("import_github", {"username": "sam-dev"})


def test_bad_tool_use_gives_an_error_the_ai_can_read():
    box = toolbox("hello")
    for name, arguments in [("nothing", {}), ("remove_item", {"section": "projects"}), ("set_design", {"style": "x"}),
                            ("set_design", {"accent": "blue"}), ("save_item", {"section": "jobs"})]:
        with pytest.raises(ToolError):
            box.run(name, arguments)


# The web page

@pytest.mark.parametrize("style", STYLES)
def test_page_is_safe_and_readable(style):
    html = render({"profile": {"name": "<script>alert(1)</script>", "website": "javascript:alert(1)"},
                   "projects": [{"title": "A", "link": 'https://a.com/"onclick="x'}],
                   "design": {"style": style, "accent": "#FFFF00"}})
    assert "<script" not in html and "javascript:" not in html and 'onclick="x' not in html


@pytest.mark.parametrize("colour", ["#FFFF00", "#000000", "#FFFFFF", "#0B1F5C", "#FF0000", "#00FF00", "#808080"])
def test_text_is_easy_to_read_in_every_colour(colour):
    night = night_colours(colour)
    for background in (*BACKGROUNDS.values(), night["bg"], night["panel"]):
        assert contrast(readable(colour, background), background) >= 4.5
    for text in ("#EDF0F4", "#B4BCC9"):
        assert contrast(text, night["panel"]) >= 4.5


def test_strange_data_does_not_break_anything():
    for raw in (None, [], {"profile": 3, "skills": [1], "projects": ["x", {"title": ["a"]}], "design": "red"}):
        assert normalise(raw) == empty_portfolio()


# The agent loop

def test_full_conversation(ai):
    ai.answers = [
        [("update_profile", {"name": "Sam Lee"}), ("set_skills", {"groups": [{"group": "AI", "items": ["PyTorch"]}]})],
        [("set_design", {"style": "night", "accent": "#1f3a8a"})],
        "Saved your name. Which skills do you have?",
    ]
    result = talk("I am Sam Lee, make it dark blue with cards").get_json()
    assert result["portfolio"]["profile"]["name"] == "Sam Lee"
    assert result["portfolio"]["skills"] == []
    assert [s["ok"] for s in result["steps"]] == [True, False, True]
    assert 'class="night"' in result["html"]
    # Gemini needs its own extra data back, and the AI must see why a fact was blocked.
    second = ai.requests[1]["messages"]
    assert second[2]["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == "sig_0"
    assert "never gave you" in second[4]["content"]


def test_github_projects_are_remembered_in_the_next_message(ai, monkeypatch):
    """This went wrong in the first real test: real links were blocked one message later."""
    defaults = (lambda _name: REPOS, *Toolbox.__init__.__defaults__[1:])
    monkeypatch.setattr(Toolbox.__init__, "__defaults__", defaults)
    ai.answers = [[("import_github", {"username": "sam-dev"})], "I found **weather-bot**. Add it?",
                  [("add_github_projects", {"names": ["Weather Bot", "unknown"]})], "Added."]
    client = web.app.test_client()
    messages = [{"role": "user", "content": "my github is sam-dev"}]
    first = client.post("/api/chat", json={"messages": messages}).get_json()
    assert first["reply"] == "I found weather-bot. Add it?"
    messages += [{"role": "assistant", "content": first["reply"]}, {"role": "user", "content": "yes add it"}]
    second = client.post("/api/chat", json={
        "messages": messages, "portfolio": first["portfolio"], "github": first["github"]}).get_json()
    project = second["portfolio"]["projects"][0]
    assert (project["title"], project["tech"]) == ("Weather Bot", ["Python"])
    assert project["repo"] == "https://github.com/sam-dev/weather-bot"
    assert all(step["ok"] for step in second["steps"])


def test_missing_github_links_are_filled_in():
    old = normalise({"projects": [{"title": "Weather-Bot", "description": "My own text"}]})
    box = Toolbox(old, FactCheck(""), repos=[{"name": "weather-bot", "description": "Daily weather",
                                              "language": "Python", "repo": "https://github.com/sam-dev/weather-bot"}])
    box.run("add_github_projects", {"names": ["weather-bot"]})
    assert len(box.portfolio["projects"]) == 1
    assert box.portfolio["projects"][0]["description"] == "My own text"
    assert box.portfolio["projects"][0]["repo"].endswith("/weather-bot")


def test_agent_stops_after_too_many_steps(ai):
    ai.answers = [[("review_portfolio", {})]] * 7 + ["I stop here."]
    assert talk("hello").get_json()["reply"] == "I stop here."
    assert len(ai.requests) == 8 and "tools" not in ai.requests[-1]


def test_user_is_told_when_nothing_was_saved(ai):
    ai.answers = [[("update_profile", {"email": "fake@mail.com"})], "I added your email."]
    assert talk("add my email").get_json()["reply"].startswith("Nothing was saved")


def test_broken_tool_arguments_do_not_crash(ai):
    ai.answers = [[("update_profile", "{not json")], "Sorry, tell me again."]
    assert talk("hello").status_code == 200


@pytest.mark.parametrize("code,words", [(401, "key"), (429, "limit"), (400, "problem")])
def test_ai_problems_are_shown_in_simple_words(ai, code, words):
    ai.answers = [code] * 3
    response = talk("hello")
    assert response.status_code == 503 and words in response.get_json()["error"]


def test_missing_key_and_message_limit(ai, monkeypatch):
    monkeypatch.setattr(web, "MESSAGES_PER_HOUR", 1)
    monkeypatch.delenv("GEMINI_API_KEY")
    assert "key is missing" in talk("hello").get_json()["error"]
    assert talk("hello").status_code == 429


def test_wrong_files_are_refused():
    client = web.app.test_client()
    for content in (b"hello", b"%PDF-1.4 broken"):
        response = client.post("/api/cv", data={"file": (io.BytesIO(content), "cv.pdf")})
        assert response.status_code == 400 and response.get_json()["error"]


# Problems found with a real CV

CV = """Sam Lee
Email: sam@site.com
Education
Bachelor of Computer Science 2024 - Present
Dean's List, Year 1 Semester 1
Experience
Secretary, Student Community Mar 2025 - Mar 2026
Skills
Python
References
Prof. Jane Doe, jane.doe@uni.edu, +60 11 222 3333"""


def test_dates_from_different_places_are_not_a_period():
    box = toolbox(CV)
    box.run("save_item", {"section": "experience", "title": "Secretary", "period": "March 2025 to March 2026"})
    box.run("save_item", {"section": "education", "title": "Bachelor of Computer Science", "period": "2024 – Present"})
    with pytest.raises(ToolError, match="2024 - 2025"):
        box.run("save_item", {"section": "achievements", "title": "Dean's List", "period": "2024 - 2025"})


def test_title_is_not_repeated_in_the_description():
    item = normalise({"education": [
        {"title": "Diploma in English", "description": "Diploma in English."},
        {"title": "High School", "description": "High School - top student"},
        {"title": "Web", "description": "Webinar host"}]})["education"]
    assert [i["description"] for i in item] == ["", "Top student", "Webinar host"]


def test_empty_fields_are_not_shown_as_updated():
    box = toolbox("I am Sam Lee")
    box.run("update_profile", {"name": "Sam Lee", "website": ""})
    assert box.steps == [{"ok": True, "text": "Updated name"}]


def test_cv_is_recognised_and_references_are_removed():
    assert looks_like_cv(CV)
    assert not looks_like_cv("CCS3133 Project\nInstructions\nBuild a dashboard with Streamlit.\nMarks: 30")
    assert "jane" not in without_references(CV).lower() and "Python" in without_references(CV)


def test_certificates_are_on_the_page():
    assert "Certificates</h2>" in render({"certificates": [{"title": "Machine Learning Using Python"}]})


# Problems found in the second test with a real CV

LONG_CV = """Sam Lee
sam@site.com
Education
Bachelor of Computer Science 2024 - Present
Penang University
Technical Skills
Programming: Python, SQL
Tools: Git, VS Code, Docker, Eclipse,
Code::Blocks
Professional Skills: Leadership, Teamwork
Research Experience
Co-author13 - 15 Oct 2026
Wrote, in a team of five, a paper about Python
Volunteer Experience
Facilitator, STEM Carnival 202425 - 28 Oct 2024
Volunteer TeacherSep 2020 - Aug 2021
Projects
Other projects: Moodle LMS (UML, SRS); Food Orders (UML)
Awards
Finalist, Web Competition, Surabaya State University Oct 2026
Certifications
Full Stack Developer Course, SkillUp Jun 2026
How to Become a Full Stack Developer in 2026 (Masterclass), SkillUp Jun 2026"""


def test_dates_without_a_space_before_them_are_understood():
    box = toolbox(LONG_CV)
    for title, period in (("Volunteer Teacher", "Sep 2020 - Aug 2021"), ("Facilitator", "25 - 28 Oct 2024"),
                          ("Co-author", "13 - 15 Oct 2026")):
        box.run("save_item", {"section": "experience", "title": title, "period": period})
    assert "Carnival 2024 25 - 28 Oct 2024" in separate(LONG_CV)
    assert separate("March 2025, Developer 2026, 12 December 2024") == "March 2025, Developer 2026, 12 December 2024"


def test_forgotten_parts_of_a_cv_are_found():
    page = normalise({
        "skills": [{"group": "Programming", "items": ["Python", "SQL"]}, {"group": "Tools", "items": ["Git"]}],
        "experience": [{"title": "Volunteer Teacher"}, {"title": "Co-author", "description": "Wrote a paper"}],
        "achievements": [{"title": "Finalist, Web Competition", "period": "Oct 2026"}],
        "certificates": [{"title": "Full Stack Developer Course", "organisation": "SkillUp", "period": "Jun 2026"}]})
    found = "\n".join(not_used_yet(separate(LONG_CV), page))
    for part in ("Tools: VS Code, Docker, Eclipse, Code::Blocks", "Professional Skills: Leadership, Teamwork",
                 "Moodle LMS (UML, SRS), Food Orders (UML)", "Masterclass", "team of five",
                 'date of "Volunteer Teacher"', 'organisation of "Finalist, Web Competition"'):
        assert part in found
    assert "Full Stack Developer Course" not in found and "Programming" not in found


def test_agent_is_asked_once_to_finish_a_cv(ai):
    ai.answers = [[("save_item", {"section": "education", "title": "Bachelor of Computer Science"})], "All saved!",
                  [("set_skills", {"groups": [{"group": "Professional Skills", "items": ["Leadership", "Teamwork"]}]})],
                  "Your CV is on the page."]
    result = talk(LONG_CV).get_json()
    assert "2 skills and 1 school or degree" in result["reply"]  # Python counts, so the AI cannot say too much
    assert result["portfolio"]["skills"][0]["items"] == ["Leadership", "Teamwork"]
    assert "Automatic check" in ai.requests[2]["messages"][-1]["content"] and len(ai.requests) == 4


def test_user_is_told_what_was_left_out(ai):
    ai.answers = [[("save_item", {"section": "experience", "title": "Teacher", "period": "Jan 2019"})],
                  [("save_item", {"section": "experience", "title": "Teacher"})], "Saved."]
    reply = talk("I was a teacher").get_json()["reply"]
    assert 'the date "Jan 2019" (Teacher)' in reply and "Edit" in reply


def test_nothing_is_reported_when_the_ai_corrects_itself():
    box = toolbox("I was a teacher in 2020")
    with pytest.raises(ToolError):
        box.run("save_item", {"section": "experience", "title": "Teacher", "organisation": "Google"})
    assert box.left_out() == ['"Google" (Teacher)']
    box.facts.add("Google")
    box.run("save_item", {"section": "experience", "title": "Teacher", "organisation": "Google"})
    assert box.left_out() == []


@pytest.mark.parametrize("title,text,kept", [
    ("Machine Learning Using Python", "Machine Learning Using Python certification.", False),
    ("Finalist, International Web Tech Competition", "Finalist in the international web technology competition.", False),
    ("Dean's List Award", "Awarded for Year 1 Semester 1.", True)])
def test_descriptions_that_only_repeat_the_title_are_removed(title, text, kept):
    box = toolbox(f"{title}. {text}")
    box.run("save_item", {"section": "certificates", "title": title, "description": text})
    assert bool(box.portfolio["certificates"][0]["description"]) is kept


# The menu, the pictures and editing by hand

def test_menu_shows_only_sections_that_exist():
    html = render({"profile": {"email": "sam@site.com"}, "projects": [{"title": "Bus"}], "education": [{"title": "BSc"}]})
    for section in ("projects", "education", "contact"):
        assert f'href="#{section}"' in html and f'id="{section}"' in html
    assert 'href="#skills"' not in html
    assert "<nav" not in render({"profile": {"name": "Sam"}})


def test_certificates_have_a_safe_place_for_a_picture():
    html = render({"certificates": [{"id": 'a"><b>', "title": "ML"}]})
    assert 'id="pic-ab"' in html and "<b>" not in html


def test_editing_by_hand_needs_no_ai_and_keeps_ids():
    result = web.app.test_client().post("/api/render", json={"portfolio": {
        "profile": {"name": "Sam"}, "projects": [{"id": "abc123", "title": "Bus"}, {"id": "new111", "title": ""}]}}).get_json()
    assert [p["id"] for p in result["portfolio"]["projects"]] == ["abc123"] and "Bus" in result["html"]


# Problems found with the real AI

@pytest.mark.parametrize("title,period,wrong", [
    ("One-Month Mentorship Program", "2026", True), ("Full Stack Course", "Jun 2026", False),
    ("Volunteer Teacher", "Sep 2020 - Aug 2021", False), ("Volunteer Teacher", "2026", True),
    ("Designer", "2019 - 2020", False), ("Not in the CV", "2026", False)])
def test_a_date_must_belong_to_its_item(title, period, wrong):
    cv = """Work
Volunteer Teacher Sep 2020 - Aug 2021
Hilltop School in the north
Designer
Small Studio in Penang 2019 - 2020
Training
\u2022 Full Stack Course, SkillPlace Jun 2026
\u2022 One-Month Mentorship Program, Bridge Group
\u2022 Paper Workshop, Paper Club Jun 2026"""
    assert date_is_elsewhere(cv, title, period) is wrong


def test_dates_in_their_own_column_are_accepted():
    cv = "Teacher\nHilltop School\nDesigner\nSmall Studio\n2020 - 2021\n2019 - 2020"
    assert not date_is_elsewhere(cv, "Designer", "2019 - 2020")


def test_wrong_dates_are_not_saved_but_the_person_can_give_them_later(ai):
    program = {"section": "certificates", "title": "One-Month Mentorship Program", "period": "2026"}
    cv = LONG_CV + "\nOne-Month Mentorship Program, Bridge Group"
    ai.answers = [[("save_item", program)], "Done", "Done"]
    assert talk(cv).get_json()["portfolio"]["certificates"] == []
    ai.answers = [[("save_item", program)], "Saved."]
    later = web.app.test_client().post("/api/chat", json={"messages": [
        {"role": "user", "content": cv}, {"role": "user", "content": "The mentorship was in 2026"}]}).get_json()
    assert later["portfolio"]["certificates"][0]["period"] == "2026"


def test_a_semester_is_not_a_date():
    box = toolbox("Dean's List, Year 1 Semester 1")
    box.run("save_item", {"section": "achievements", "title": "Dean's List", "period": "Year 1 Semester 1"})
    assert box.portfolio["achievements"][0]["period"] == ""


# Version 8

COLOURS = ["#1E40AF", "#3B82F6", "#FFFF00", "#000000", "#FFFFFF", "#B91C1C", "#22C55E", "#808080", "#757575", "#F97316",
           "#FBCFE8", "#0B1F5C", "#FF00FF", "#00FFFF"]


@pytest.mark.parametrize("background", COLOURS)
def test_text_is_easy_to_read_on_every_page_background(background):
    for accent in COLOURS:
        c = own_colours(background, accent)
        assert c["bg"] == c["block"] == background
        for place in ("bg", "panel"):
            for text in ("ink", "soft", "accent"):
                assert contrast(c[text], c[place]) >= 4.5, (text, place, accent)
        assert contrast(c["on-block"], c["block"]) >= 4.5 and c["panel"] != c["bg"]


@pytest.mark.parametrize("style", STYLES)
def test_background_colours_the_whole_page_in_every_style(style):
    html = render({"design": {"style": style, "background": "#1e40af"}})
    assert "--bg:#1E40AF" in html and "--block:#1E40AF" in html
    assert "--bg:#1E40AF" not in render({"design": {"style": style, "accent": "#1E40AF"}})
    assert normalise({"design": {"background": "red;}"}})["design"]["background"] == ""


def test_steps_say_exactly_which_colours_changed():
    box = toolbox("make it blue")
    said = lambda **design: (box.run("set_design", design), box.steps[-1]["text"])[1]
    assert said(style="bold", accent="#1e40af") == ("Changed the style to big and strong and the colour of the top part "
                                                    "and links to dark blue (#1E40AF)")
    assert box.only_parts == "the top part and links"
    assert said(background="#1e40af") == "Changed the background of the whole page to dark blue (#1E40AF)"
    assert box.only_parts == ""
    assert said(background="#1E40AF") == "The design already looks like this"
    assert "the normal one" in said(background="")
    with pytest.raises(ToolError):
        box.run("set_design", {"style": "night", "background": "blue"})
    assert box.portfolio["design"]["style"] == "bold"


def test_the_ai_learns_that_only_a_part_changed():
    box = toolbox("make the whole portfolio blue")
    assert "call set_design again with background" in box.run("set_design", {"accent": "#1E40AF"})["note"]
    assert "note" not in box.run("set_design", {"background": "#1E40AF"})
    assert "note" not in toolbox("dark blue").run("set_design", {"style": "night", "accent": "#1E40AF"})


def test_a_wrong_claim_about_the_whole_page_is_corrected(ai):
    claim = "I have set a deep blue colour for the entire portfolio."
    ai.answers = [[("set_design", {"style": "bold", "accent": "#1E40AF"})], claim]
    # Only a colour was asked, so the style stays light and calm, and only titles and links get the colour.
    assert ("To be exact: only the section titles and links changed"
            in talk("make the whole portfolio blue").get_json()["reply"])
    ai.answers = [[("set_design", {"background": "#1E40AF"})], claim]
    result = talk("make the whole portfolio blue").get_json()
    assert result["reply"] == claim and "--bg:#1E40AF" in result["html"]


PROJECT_CV = LONG_CV.replace("Moodle LMS (UML, SRS); Food Orders (UML)",
                             "Moodle LMS (SRS and system design); Food Orders (UML);\n100 Days of Python (exercises)")


def test_other_projects_is_not_a_project():
    box = toolbox(PROJECT_CV)
    for title in ("Other Projects", "other projects:", "Projects", "Additional Projects"):
        with pytest.raises(ToolError, match="heading"):
            box.run("save_item", {"section": "projects", "title": title, "description": "Moodle LMS; Food Orders"})
    for title in ("Moodle LMS", "Food Orders", "100 Days of Python"):
        box.run("save_item", {"section": "projects", "title": title})
    assert len(box.portfolio["projects"]) == 3 and all(s["ok"] for s in box.steps)


def test_projects_hidden_in_a_description_are_found():
    joined = normalise({"projects": [{"title": "Web work", "description": "Moodle LMS; Food Orders; 100 Days of Python"}]})
    assert ("Other projects: Moodle LMS (SRS and system design), Food Orders (UML), 100 Days of Python (exercises) "
            "(save each one as its own project)") in not_used_yet(separate(PROJECT_CV), joined)
    apart = normalise({"projects": [{"title": t} for t in ("Moodle LMS", "Food Orders", "100 Days of Python")]})
    assert "Moodle" not in "\n".join(not_used_yet(separate(PROJECT_CV), apart))


def test_agent_splits_other_projects(ai):
    """The AI first joins them, as it did with the real CV, and then reads the answer of the tool."""
    ai.answers = [[("save_item", {"section": "projects", "title": "Other Projects", "description": "Moodle LMS; Food Orders"})],
                  [("save_item", {"section": "projects", "title": t}) for t in ("Moodle LMS", "Food Orders")], "Done",
                  [("save_item", {"section": "projects", "title": "100 Days of Python"})], "Done"]
    result = talk(PROJECT_CV).get_json()
    assert [p["title"] for p in result["portfolio"]["projects"]] == ["Moodle LMS", "Food Orders", "100 Days of Python"]
    assert "100 Days of Python" in ai.requests[3]["messages"][-1]["content"]


def test_missing_things_are_named():
    box = toolbox("", normalise({"profile": {"name": "Sam", "headline": "Student", "about": "Hi", "email": "s@s.com"},
                                 "projects": [{"title": "Bus", "description": "Shows buses"}],
                                 "skills": [{"group": "A", "items": ["B"]}], "education": [{"title": "BSc"}]}))
    box.run("review_portfolio", {})
    assert box.steps[-1]["text"] == "Checked the portfolio. 1 thing missing: a link for Bus"
    box.portfolio["projects"][0]["link"] = "https://bus.com"
    box.run("review_portfolio", {})
    assert box.steps[-1]["text"] == "Checked the portfolio. Nothing is missing"


# Version 9

def test_a_missing_name_is_found_and_the_person_is_told(ai):
    cv = "Sam Lee\n" + LONG_CV.split("\n", 1)[1]
    assert not_used_yet(separate(cv), empty_portfolio())[0].startswith("the name of the person")
    assert "name of the person" not in "\n".join(not_used_yet(separate(cv), normalise({"profile": {"name": "Sam Lee"}})))
    ai.answers = [[("save_item", {"section": "education", "title": "Bachelor of Computer Science"})], "Done",
                  [("update_profile", {"name": "Sam Lee"})], "Done"]
    result = talk(cv).get_json()
    assert result["portfolio"]["profile"]["name"] == "Sam Lee" and "could not find your name" not in result["reply"]
    assert "the name of the person" in ai.requests[2]["messages"][-1]["content"]
    ai.answers = [[("save_item", {"section": "education", "title": "Bachelor of Computer Science"})], "Done", "Done"]
    reply = talk(cv).get_json()["reply"]
    assert "I could not find your name" in reply and "Step 2" in reply and "Step 3" in reply


@pytest.mark.parametrize("organisation,place,details", [
    ("Albukhary International University (AIU) – Dean's List, Year 1 Semester 1 and Semester 3",
     "Albukhary International University (AIU)", "Dean's List, Year 1 Semester 1 and Semester 3"),
    ("Al-Fatha High School - Top student of the school, 1596/1600 marks in Grade 12",
     "Al-Fatha High School", "Top student of the school, 1596/1600 marks in Grade 12"),
    ("Small Studio - Penang", "Small Studio - Penang", ""),
    ("Afghan Students Community, Albukhary International University", "Afghan Students Community, Albukhary International University", "")])
def test_details_leave_the_organisation_line(organisation, place, details):
    box = toolbox(organisation + "\nDegree, Major in Data Science")
    item = box.run("save_item", {"section": "education", "title": "Degree", "organisation": organisation,
                                 "description": "Major in Data Science"})["saved"]
    assert item["organisation"] == place
    assert item["description"] == ("Major in Data Science. " + details if details else "Major in Data Science")


@pytest.mark.parametrize("section,title,organisation,description,result", [
    ("certificates", "Machine Learning Using Python", "Simplilearn SkillUp", "Simplilearn SkillUp", ""),
    ("certificates", "From Reading 3 Papers to Building Your First Research Project", "3ZERO Club",
     "Workshop from Reading 3 Papers to Building Your First Research Project", "Workshop"),
    ("certificates", "One-Month Mentorship Program", "A's Bridge",
     "One-Month Mentorship Program focused on personal, academic and career development",
     "Focused on personal, academic and career development"),
    ("achievements", "Finalist, International Web Tech Competition (Gayatama 5)", "Surabaya State University",
     "Finalist in the International Web Tech Competition (Gayatama 5), Surabaya State University", ""),
    ("achievements", "Dean's List Award", "School of Computing and Informatics, AIU",
     "Year 1 Semester 1 and Year 1 Semester 3, School of Computing and Informatics, AIU",
     "Year 1 Semester 1 and Year 1 Semester 3"),
    ("experience", "Teacher", "DecodeLabs", "Taught Python to DecodeLabs students.", "Taught Python to DecodeLabs students."),
    ("experience", "Volunteer Teacher", "Al-Fatha High School", "Delivered lessons to students at Al-Fatha High School.",
     "Delivered lessons to students at Al-Fatha High School."),
    ("experience", "Bus Time", "", "Bus Time is an app for buses.", "Bus Time is an app for buses.")])
def test_descriptions_do_not_repeat_the_title_or_organisation(section, title, organisation, description, result):
    box = toolbox(f"{title}\n{organisation}\n{description}")
    saved = box.run("save_item", {"section": section, "title": title, "organisation": organisation,
                                  "description": description})["saved"]
    assert saved["description"] == result


def test_no_skill_is_shown_twice():
    page = normalise({"projects": [{"title": "Days", "tech": ["Python", "Python", "python", "SQL"]}],
                      "skills": [{"group": "Code", "items": ["Git", "Git", "SQL"]}]})
    assert page["projects"][0]["tech"] == ["Python", "SQL"] and page["skills"][0]["items"] == ["Git", "SQL"]
    assert "Built with Python, SQL<" in render(page)


@pytest.mark.parametrize("colour,name", [("#1F3A8A", "dark blue"), ("#2347C5", "blue"), ("#DC2626", "red"),
                                         ("#16A34A", "green"), ("#000000", "black"), ("#FFFFFF", "white"),
                                         ("#808080", "grey"), ("#7C3AED", "purple"), ("#FBCFE8", "light pink"),
                                         ("#78350F", "brown"), ("#0D9488", "teal"), ("#F97316", "orange")])
def test_colours_have_names(colour, name):
    assert colour_name(colour) == name


def test_the_agent_stays_on_portfolios_and_knows_the_app():
    from agent import INSTRUCTIONS
    for words in ("Do not answer any other question", "Add picture", "Move to top", "Style and colour", "Start over",
                  "Download website", "Undo"):
        assert words in INSTRUCTIONS


# Version 9.1

def test_a_cv_page_starts_with_cards(ai):
    ai.answers = [[("save_item", {"section": "education", "title": "Bachelor of Computer Science"})], "Done", "Done"]
    result = talk(LONG_CV).get_json()
    assert result["portfolio"]["design"]["style"] == "night" and 'class="night"' in result["html"]
    assert result["steps"][-1]["text"].startswith("Chose the cards style")
    chosen = normalise({"design": {"style": "bold"}})
    ai.answers = [[("save_item", {"section": "education", "title": "Bachelor of Computer Science"})], "Done", "Done"]
    again = web.app.test_client().post("/api/chat", json={"messages": [{"role": "user", "content": LONG_CV}],
                                                           "portfolio": chosen}).get_json()
    assert again["portfolio"]["design"]["style"] == "bold"  # a style the person chose stays
    ai.answers = [[("update_profile", {"name": "Sam"})], "Hi Sam"]
    assert talk("I am Sam").get_json()["portfolio"]["design"]["style"] == "paper"  # no CV, no change


@pytest.mark.parametrize("message,style", [("make the whole portfolio dark green", "paper"), ("make it blue", "paper"),
                                           ("use the cards style", "night"), ("I want a bold look", "night"),
                                           ("change the design to cards and make it green", "night")])
def test_the_style_changes_only_if_the_person_asks(message, style):
    box = toolbox(message)
    box.asked = message
    result = box.run("set_design", {"style": "night", "background": "#0B3B24"})
    assert box.portfolio["design"]["style"] == style and box.portfolio["design"]["background"] == "#0B3B24"
    assert ("style_kept" in result) == (style == "paper")
    assert ("cards" in box.steps[-1]["text"]) == (style == "night")


def test_the_phone_from_a_cv_is_allowed_and_the_style_has_a_clear_name():
    from agent import INSTRUCTIONS
    assert "Add the phone number if the person gave it in the CV" in INSTRUCTIONS
    assert "Change only what the person asks for" in INSTRUCTIONS
    assert "night: 'Cards'" in open("templates/index.html", encoding="utf-8").read()


# Version 9.2

def test_details_leave_an_education_title():
    title = "Bachelor of Computer Science (Hons.), Major in Data Science - Dean's List, Year 1 Semester 1 and Semester 3"
    box = toolbox(title + "\nAlbukhary International University (AIU)")
    item = box.run("save_item", {"section": "education", "title": title,
                                 "organisation": "Albukhary International University (AIU)"})["saved"]
    assert item["title"] == "Bachelor of Computer Science (Hons.), Major in Data Science"
    assert item["description"] == "Dean's List, Year 1 Semester 1 and Semester 3"
    assert box.steps[-1]["text"] == "Added Bachelor of Computer Science (Hons.), Major in Data Science in education"
    cert = "Python for Everybody - University of Michigan online course"
    box = toolbox(cert)
    assert box.run("save_item", {"section": "certificates", "title": cert})["saved"]["title"] == cert


def test_a_description_that_only_says_studies_is_removed():
    box = toolbox("Diploma in English Language, Noor Institute, English Language studies")
    item = box.run("save_item", {"section": "education", "title": "Diploma in English Language",
                                 "organisation": "Noor Institute", "description": "English Language studies"})["saved"]
    assert item["description"] == ""


def test_dark_green_is_called_green():
    assert colour_name("#064E3B") == "dark green" and colour_name("#0B3B24") == "dark green"


@pytest.mark.parametrize("style", STYLES)
@pytest.mark.parametrize("design", [{}, {"background": "#B5A642"}, {"background": "#0B3B24"}, {"accent": "#FACC15"}])
def test_projects_are_cards_in_every_style_and_easy_to_read(style, design):
    html = render({"design": {"style": style, **design}, "projects": [{"title": "Bus Time", "description": "Buses"}]})
    assert ".projects .item{background:var(--panel)" in html and 'class="projects"' in html
    colours = dict(part.split(":", 1) for part in html.split(":root{", 1)[1].split("}", 1)[0].split(";")
                   if part.startswith("--") and "#" in part)
    for text in ("--ink", "--soft", "--accent"):
        assert contrast(colours[text], colours["--panel"]) >= 4.5, (text, colours)
    assert colours["--panel"] != colours["--bg"]


# Version 9.3

def test_the_phone_number_can_be_tapped():
    html = render({"profile": {"name": "Sam", "phone": "+60 11-5965 9748"}})
    assert '<a href="tel:+601159659748">+60 11-5965 9748</a>' in html
    assert '<a href="tel:0123456789">012 345 6789</a>' in render({"profile": {"phone": "012 345 6789"}})
    odd = render({"profile": {"phone": "call me"}})
    assert "tel:" not in odd and "<span>call me</span>" in odd
    sneaky = render({"profile": {"phone": "javascript:alert(1) 12345678"}})
    assert 'href="tel:112345678"' in sneaky and 'href="javascript' not in sneaky  # only digits go into the link


# Version 9.4

BUILT_CV = """Sam Lee
sam@site.com
Projects
QRShield AI
• Detects phishing links with a trained model
Technologies: Python, scikit-learn, Flask, React
Bus Time
• Shows the next campus bus
Other projects: Moodle LMS (SRS); 100 Days of Python (exercises and mini-projects)
Technical Skills
Programming: Python, JavaScript, SQL
Experience
Intern at DecodeLabs, built a Student Management System with Node.js
"""


def cv_box(said="", repos=None):
    box = Toolbox(empty_portfolio(), FactCheck(BUILT_CV, said), cv=BUILT_CV, said=FactCheck(said) if said else None,
                  repos=repos)
    return box


def test_a_skill_must_be_in_the_part_of_the_cv_about_the_project():
    box = cv_box()
    result = box.run("save_item", {"section": "projects", "title": "100 Days of Python", "tech": ["Python", "JavaScript"]})
    assert result["saved"]["tech"] == ["Python"] and result["not_added_to_built_with"] == ["JavaScript"]
    assert box.steps[-1] == {"ok": True, "text": "Added 100 Days of Python in projects. Left out of Built with: JavaScript"}
    good = box.run("save_item", {"section": "projects", "title": "QRShield AI", "tech": ["Python", "Flask", "React"]})
    assert good["saved"]["tech"] == ["Python", "Flask", "React"] and "note" not in good
    # Bus Time comes after QRShield AI, so the QRShield skills are not in its part
    bus = box.run("save_item", {"section": "projects", "title": "Bus Time", "tech": ["Flask"]})
    assert bus["saved"]["tech"] == []


def test_skills_from_the_chat_github_or_an_unknown_name_stay():
    told = cv_box("100 Days of Python also uses JavaScript")
    assert told.run("save_item", {"section": "projects", "title": "100 Days of Python",
                                  "tech": ["JavaScript"]})["saved"]["tech"] == ["JavaScript"]
    repo = [{"name": "100-Days-of-Python", "language": "JavaScript"}]
    hub = cv_box(repos=repo)
    assert hub.run("save_item", {"section": "projects", "title": "100 Days of Python",
                                 "tech": ["JavaScript"]})["saved"]["tech"] == ["JavaScript"]
    renamed = cv_box()  # the AI used another name, so the part cannot be found: the old check is used
    assert renamed.run("save_item", {"section": "projects", "title": "Phishing Detector",
                                     "tech": ["JavaScript"]})["saved"]["tech"] == ["JavaScript"]
    # a project found twice (in Experience too) may use the skills of both parts
    twice = cv_box()
    assert twice.run("save_item", {"section": "projects", "title": "Student Management System",
                                   "tech": ["Node.js"]})["saved"]["tech"] == ["Node.js"]


def test_the_person_is_told_which_skills_were_left_out(ai):
    ai.answers = [[("save_item", {"section": "projects", "title": "100 Days of Python",
                                  "tech": ["Python", "JavaScript"]})], "Done", "Done", "Done"]
    reply = talk(BUILT_CV).get_json()["reply"]
    assert ('Not added to "Built with": JavaScript (100 Days of Python), because the CV does not connect them.'
            in reply)


def test_edit_by_hand_is_never_checked():
    page = {"projects": [{"title": "100 Days of Python", "tech": ["JavaScript"]}]}
    assert web.app.test_client().post("/api/render", json={"portfolio": page}).get_json()["portfolio"][
        "projects"][0]["tech"] == ["JavaScript"]


# Version 9.5

def test_the_example_has_no_links_to_real_accounts():
    import json
    import re
    from example import EXAMPLE
    links = re.findall(r"https?://[^\s\"']+", json.dumps(EXAMPLE))
    assert links and all(re.match(r"https://example\.com(/|$)", link) for link in links), links
    assert "github.com" not in render(EXAMPLE).split("<body", 1)[1]


def test_the_app_names_its_maker():
    page = open("templates/index.html", encoding="utf-8").read()
    assert ('Made by Sabahudin Shinwari · <a href="https://sabahudin-shinwari.vercel.app" target="_blank" rel="noopener">'
            'Portfolio</a> · <a href="https://github.com/SabahudinShinwari" target="_blank" rel="noopener">GitHub</a>'
            in page)
