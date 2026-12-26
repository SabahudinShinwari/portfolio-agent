# Portfolio Agent

Chat with an AI agent and get a portfolio website. You do not need to write code.

**Try it: https://portfolio-agent-5smf.vercel.app**

You tell the agent about yourself, upload your CV or give your GitHub name. It fills in a ready-made design, shows a live preview, and lets you download the finished page as one HTML file.

## What you can do

- Upload a CV (PDF). The agent fills in your projects, skills, experience, education, certificates and achievements.
- Import your public projects from GitHub, and choose which ones to add.
- Change the text, the style, the colours and the background of the whole page by chatting. Projects are shown as cards in every style.
- Edit everything by hand, and undo a change, also a removed certificate picture or profile photo.
- Ask how to use the app. The agent gives the steps.
- Add your photo, and a picture for each certificate. Visitors can click a certificate to see it bigger.
- Download the page. It has a menu that goes to each section, and it works on phones.

## How to use it

The first screen shows 3 steps:

1. **Upload your CV.** The agent fills in your page in the cards style, and says what was added and what was left out. No CV? Click **No CV? Tell me about yourself** and write who you are and what you do.
2. **Check your page.** Click **Edit** to correct something or to add certificate pictures, or ask the agent.
3. **Download your website.** You get one file, `index.html`, that opens in every browser.

## Why it is different from a normal chatbot

- **The AI does not write the web page.** It calls tools that change structured data, and normal Python code turns the data into HTML. The design cannot break.
- **A fact check runs before anything is saved.** New names, skills, dates, numbers and links are compared with what the person really said. If the AI invents a skill, the change is blocked, and the user can see it.
- **"Built with" is checked for each project.** A skill is saved for a project only if it stands in the part of the CV about that project, or the person wrote it in the chat, or GitHub shows it. Skills that were left out are named in the answer.
- **Dates are checked for each item.** A date from a CV is saved only if it stands beside that item, so the AI cannot move a date from one certificate to another.
- **A completeness check reads the CV again.** Python compares the CV with the page, also checks that the name was saved, and asks the AI once to add what it forgot.
- **Python cleans what the AI writes.** Details such as awards go into the description, not the organisation line, and a description that only repeats the title or the organisation is removed.
- **Text stays easy to read on every background.** The person can choose any colour for the whole page, and Python chooses text colours with enough contrast. Colours are named in words, for example "dark blue (#1F3A8A)".
- **The agent stays on topic.** It answers questions about portfolios, CVs, careers and the app, and politely says no to other questions.
- **It changes only what was asked.** If someone asks for a colour, Python keeps the style, even if the AI tries to change it.
- **The user sees every step**, for example "Added Bus Time in projects", "Blocked by the fact check" or which colours changed. Facts that were left out are named in the answer.
- **Everything can be changed by hand.** The Edit panel adds, changes, moves and deletes items, changes the colours, and adds, changes and removes certificate pictures. It works without the AI.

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
| `set_design` | Changes the style, the colour and the background of the whole page |
| `import_github` | Reads public GitHub projects |
| `add_github_projects` | Adds chosen GitHub projects with their real links |
| `review_portfolio` | Lists what is still missing |

## Files

| File | Job |
|---|---|
| `app.py` | Web server and message limit |
| `agent.py` | Instructions for the AI, and the agent loop |
| `tools.py` | The tools the AI can use |
| `guard.py` | Fact check |
| `cv.py` | Reads a CV and finds what was forgotten |
| `portfolio.py` | Shape and limits of the data |
| `render.py` | Makes the HTML page |
| `templates/index.html` | Chat, preview and Edit panel |
| `tests/` | Automatic tests |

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
- A phone number in the CV is shown on the page. Remove it in Edit, About you, if it should not be public.
- The photo and the certificate pictures are never sent to the server or the AI. They stay in the browser.
- The server has no database. The chat and the portfolio are saved only in the visitor's browser.

## Limits

- The fact check compares words. It stops invented skills, numbers, links and big claims, but it does not understand meaning. If someone writes "I do not know Java", it would still allow Java. People should read their page before they publish it.
- It cannot read a CV that is only a scanned picture. Paste the text in the chat instead.
- The chat, the page and the pictures stay in one browser. They do not move to another computer.
- The agent does not answer questions on other topics, such as news or homework.
- The free AI tier has a daily limit.
- The agent makes the page but does not publish it online.

## Version history

| Version | What changed |
|---|---|
| 9.5 | The invented example has no links to real GitHub accounts, and the app shows "Made by Sabahudin Shinwari" with links to his portfolio and GitHub |
| 9.4 | A "Built with" skill must stand in the part of the CV about that project, and the answer names skills that were left out |
| 9.3 | The phone number is a link: on a phone, a tap on it starts a call |
| 9.2 | Projects are cards in every style, details in an education title go into the description, colours such as dark green get the right name, descriptions such as "English Language studies" are removed |
| 9.1 | A page from a CV starts in the cards style, "Dark with cards" is now called "Cards", the style changes only when the person asks, a phone number in the CV is shown |
| 9 | A clear first screen with 3 steps, a check that the name was saved after a CV, details out of the organisation line, no repeated descriptions or skills, colours named in words, answers only about portfolios with full steps for the app, Undo for the profile photo |
| 8 | A background colour for the whole page with readable text, clearer Edit buttons, Move to top, Undo for certificate pictures, "Other projects" in a CV saved one by one, missing things are named |
| 7 | Dates must belong to their own item, a clear summary after reading a CV, pages from older versions open correctly |
| 6 | Menu, Edit panel, certificate pictures, and a check that finds forgotten parts of a CV |
| 5 | Better CV reading, certificates section, references removed for privacy |
| 4 | White preview fixed, and the agent asks before it adds GitHub projects |
| 2 and 3 | GitHub projects are remembered, better dark colours, honest message when nothing was saved |
| 1 | Chat, live preview, fact check, GitHub import, CV upload and download |

## Built with

Python, Flask, the Gemini API through the OpenAI library, pypdf, HTML, CSS and JavaScript.
