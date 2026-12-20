# Portfolio Agent

Chat with an AI agent and get a portfolio website. You do not need to write code.

You tell the agent about yourself, upload your CV or give your GitHub name. It fills in a ready-made design, shows a live preview, and lets you download the finished page as one HTML file.

## Why it is different from a normal chatbot

- **The AI does not write the web page.** It calls tools that change structured data, and normal Python code turns the data into HTML. The design cannot break.
- **A fact check runs before anything is saved.** New names, skills, dates, numbers and links are compared with what the person really said. If the AI invents a skill, the change is blocked, and the user can see it.
- **A completeness check reads the CV again.** Python compares the CV with the page, and asks the AI once to add what it forgot.
- **The user sees every step**, for example "Added Bus Time in projects" or "Blocked by the fact check". Facts that were left out are named in the answer.
- **Everything can be changed by hand.** The Edit panel adds, changes, moves and deletes items, and adds certificate pictures. It works without the AI.

## How it works

```
Browser: chat and live preview
        |
Flask server (app.py)
        |
Agent loop (agent.py)  <-->  Gemini API
        |
Tools (tools.py)  -->  Fact check (guard.py)
        |
Portfolio data (portfolio.py)  <--  Edit panel
        |
HTML page with a menu (render.py)
```

1. The server sends the chat, the current portfolio and the list of tools to the AI.
2. The AI chooses one or more tools.
3. Python checks and runs them, and sends the results back to the AI.
4. This repeats, up to 8 times, until the AI answers the user.

| Tool | What it does |
|---|---|
| `update_profile` | Saves name, headline, about text and contact links |
| `save_item` | Adds or changes a project, job, degree, certificate or achievement |
| `remove_item` | Deletes an item |
| `set_skills` | Saves the skills list |
| `set_design` | Changes the style and colour |
| `import_github` | Reads public GitHub projects |
| `add_github_projects` | Adds chosen GitHub projects with their real links |
| `review_portfolio` | Lists what is still missing |

## Run it on your computer

You need Python 3.10 or newer and a free [Gemini API key](https://aistudio.google.com/apikey).

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
```

Open `.env`, put your key after `GEMINI_API_KEY=` and save. Then:

```
.venv\Scripts\python app.py
```

Open http://127.0.0.1:5000. On Mac or Linux, use `.venv/bin/python` and `cp`.

## Tests

The tests use a pretend AI server, so they need no key.

```
.venv\Scripts\python -m pip install pytest
.venv\Scripts\python -m pytest
```

## Privacy

- Chat messages and CV text are sent to the Gemini API. On the free tier, Google may use them to improve its products.
- The References part of a CV is removed before the text is sent, because it holds other people's contact details.
- The photo and the certificate pictures are never sent to the server or the AI. They stay in the browser.
- The server has no database. The chat and the portfolio are saved only in the visitor's browser.

## Limits

- The fact check compares words. It stops invented skills, numbers, links and big claims, but it does not understand meaning. If someone writes "I do not know Java", it would still allow Java. People should read their page before they publish it.
- The free AI tier has a daily limit.
- The agent makes the page but does not publish it online.

## Built with

Python, Flask, the Gemini API through the OpenAI library, pypdf, HTML, CSS and JavaScript.

Developed with AI assistance (Claude).
