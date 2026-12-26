"""An invented person, so visitors can see the result without using the AI.
Its links use example.com, a name kept for examples, so they never lead to a real person's account."""

EXAMPLE = {
    "profile": {
        "name": "Maya Example",
        "headline": "Computer science student who likes building useful web apps",
        "about": "This is an invented example person. I study computer science and spend my free time on small "
                 "projects that solve everyday problems for students.",
        "location": "Alor Setar, Malaysia", "email": "maya@example.com",
    },
    "skills": [{"group": "Programming", "items": ["Python", "JavaScript", "SQL"]},
               {"group": "Tools", "items": ["Git", "Flask", "PostgreSQL"]}],
    "projects": [
        {"title": "Bus Time", "description": "A web app that shows the next campus bus and warns students when it is "
         "late.", "tech": ["Python", "Flask", "JavaScript"], "link": "https://example.com/bus"},
        {"title": "Shared Notes", "description": "Students upload lecture notes and find them again by subject.",
         "tech": ["PostgreSQL", "Flask"]}],
    "experience": [{"title": "Library Assistant", "organisation": "Example University", "period": "2025 to 2026",
                    "description": "Helped students find books and kept the catalogue up to date."}],
    "education": [{"title": "Bachelor of Computer Science", "organisation": "Example University",
                   "period": "2024 to 2028"}],
    "achievements": [],
    "design": {"style": "paper", "accent": "#0F6B5C"},
}
