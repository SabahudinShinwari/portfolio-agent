"""The web server. Run it with: python app.py"""
import io
import os
import re
import time
from collections import defaultdict, deque

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from agent import AgentError, chat
from example import EXAMPLE
from portfolio import normalise
from render import render

load_dotenv()
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024

MAX_MESSAGE, MAX_CV, MAX_HISTORY = 3000, 15000, 40
MESSAGES_PER_HOUR = int(os.getenv("MESSAGES_PER_HOUR", "30"))
recent = defaultdict(deque)


def problem(text, code=400):
    return jsonify({"error": text}), code


def too_many_messages():
    """A simple limit, so one visitor cannot use all the free AI messages."""
    visitor = (request.headers.get("X-Forwarded-For") or request.remote_addr or "").split(",")[0].strip()
    now, times = time.time(), recent[visitor]
    while times and now - times[0] > 3600:
        times.popleft()
    if len(times) >= MESSAGES_PER_HOUR:
        return True
    times.append(now)
    return False


def read_history(raw):
    if not isinstance(raw, list):
        return []
    history = []
    for message in raw[-MAX_HISTORY:]:
        if isinstance(message, dict) and message.get("role") in ("user", "assistant"):
            text = message.get("content")
            if isinstance(text, str) and text.strip():
                limit = MAX_CV + 200 if message["role"] == "user" else MAX_MESSAGE
                history.append({"role": message["role"], "content": text.strip()[:limit]})
    return history


HEADINGS = ("education", "experience", "skills", "projects", "certificat", "objective", "summary", "employment",
            "volunteer", "languages", "curriculum vitae", "resume", "achievements", "awards")
REFERENCES = re.compile(r"^[ \t]*(?:references?|referees?)[ \t]*:?[ \t]*$.*", re.I | re.M | re.S)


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


@app.after_request
def safety_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.errorhandler(413)
def file_too_big(_error):
    return problem("The file is too big. Use a PDF smaller than 4 MB.", 413)


@app.get("/")
def home():
    return render_template("index.html")


@app.post("/api/chat")
def chat_route():
    data = request.get_json(silent=True) or {}
    history = read_history(data.get("messages"))
    if not history or history[-1]["role"] != "user":
        return problem("Write a message first.")
    if too_many_messages():
        return problem("You sent many messages. Please wait a while and try again.", 429)
    try:
        result = chat(history, normalise(data.get("portfolio")), data.get("github"))
    except AgentError as error:
        return problem(str(error), 503)
    result["html"] = render(result["portfolio"])
    return jsonify(result)


@app.post("/api/render")
def render_route():
    portfolio = normalise((request.get_json(silent=True) or {}).get("portfolio"))
    return jsonify({"portfolio": portfolio, "html": render(portfolio)})


@app.get("/api/example")
def example_route():
    portfolio = normalise(EXAMPLE)
    return jsonify({"portfolio": portfolio, "html": render(portfolio)})


@app.post("/api/cv")
def cv_route():
    file = request.files.get("file")
    if not file:
        return problem("Choose a PDF file first.")
    content = file.read()
    if not content.startswith(b"%PDF"):
        return problem("This is not a PDF file.")
    try:
        pages = PdfReader(io.BytesIO(content)).pages[:6]
        text = "\n".join(page.extract_text() or "" for page in pages)
        links = web_links(pages)
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError):
        return problem("This PDF could not be opened. Try another one, or paste the text in the chat.")
    text = re.sub(r"[ \t]+", " ", text).strip()
    if len(text) < 40:
        return problem("No text was found. The PDF may be a scanned picture. Paste the text in the chat.")
    is_cv = looks_like_cv(text)
    text = without_references(text)[:MAX_CV - 2500]
    if links:
        text += "\n\nLinks in this file:\n" + "\n".join(links)[:2400]
    return jsonify({"text": text, "is_cv": is_cv})


if __name__ == "__main__":
    app.run(port=5000, debug=False)
