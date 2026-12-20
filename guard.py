"""The fact check. It stops the AI from inventing things about a person.

Before anything is saved, the new facts are compared with what the person really said
(their messages, their CV, their GitHub projects and what is already in the portfolio).
"""
import difflib
import re

SAME_AS = {
    "js": "javascript", "ts": "typescript", "ml": "machine learning", "ai": "artificial intelligence",
    "dl": "deep learning", "nlp": "natural language processing", "sklearn": "scikit-learn",
    "postgres": "postgresql", "node": "node.js", "k8s": "kubernetes", "uni": "university",
}
# Strong words that make somebody sound better than they said they are.
STRONG_WORDS = ("expert", "award", "awards", "awarded", "certified", "senior", "led", "leader", "managed",
                "published", "winner", "won", "professional", "experienced")
MONTH = r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
SMALL_WORDS = {"the", "and", "of", "for", "in", "at", "a", "an", "to", "with", "on", "my", "by", "from", "or"}


MONTH_NAME = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"


def separate(text):
    """Some PDF files lose the space before a date: "TeacherSep 2020" and "Carnival 202425 - 28 Oct 2024"."""
    text = re.sub(rf"([a-z)])(?={MONTH_NAME}\.?,? \d)", r"\1 ", text)
    text = re.sub(rf"\b((?:19|20)\d\d)(?=\d{{1,2}}(?: ?[-–—] ?\d{{1,2}})? {MONTH_NAME})", r"\1 ", text)
    return re.sub(rf"([a-z)])(?=\d{{1,2}}(?: ?[-–—] ?\d{{1,2}})? {MONTH_NAME} \d)", r"\1 ", text)


def words(text):
    found = re.findall(r"[a-z0-9][a-z0-9+#.\-]*", text.lower())
    return [w.rstrip(".-") for w in found]


def squeeze(text):
    """weather-bot, Weather Bot and weatherbot all become the same text."""
    return re.sub(r"[^a-z0-9+#]", "", text.lower())


def plain_link(text):
    return re.sub(r"^(https?://)?(www\.)?", "", text.strip().lower()).rstrip("/")


class FactCheck:
    def __init__(self, *sources):
        self.text = ""
        self.add(*sources)

    def add(self, *sources):
        """Add more things we know to be true, for example the result of a GitHub search."""
        self.text += "\n" + separate("\n".join(sources)).lower()
        self.squeezed = squeeze(self.text)
        self.words = set(words(self.text))
        self.words.update(part for word in set(self.words) for part in re.split(r"[.\-]", word) if len(part) > 2)
        for short, long in SAME_AS.items():
            if short in self.words:
                self.words.update(words(long))
            if all(w in self.words for w in words(long)):
                self.words.add(short)
        self.numbers = set(re.findall(r"\d+", self.text))

    def knows_word(self, word):
        if word in self.words or word in SMALL_WORDS:
            return True
        # Allow small spelling mistakes, but only in longer words.
        return len(word) >= 5 and bool(difflib.get_close_matches(word, self.words, n=1, cutoff=0.78))

    def check_numbers(self, text):
        return [f'the number "{n}"' for n in re.findall(r"\d+", text) if n not in self.numbers]

    def check_name(self, text):
        """Names, job titles, places and skills: most of the words must come from the person."""
        if len(squeeze(text)) >= 6 and squeeze(text) in self.squeezed:
            return []
        parts = [w for w in words(text) if w not in SMALL_WORDS]
        unknown = [w for w in parts if not self.knows_word(w)]
        if parts and len(unknown) > len(parts) * 0.34:
            return [f'"{text}"']
        return self.check_numbers(text)

    def check_link(self, link):
        return [] if not link or plain_link(link) in self.text else [f'the link or email "{link}"']

    def check_period(self, text):
        """Dates must stand close together in the source. Two years from different places are not a period."""
        months = [m[:3] for m in re.findall(MONTH, text.lower())]
        dates = re.findall(r"\d+", text) + months
        if not dates:
            return []
        for start in re.finditer(r"\d+|" + MONTH, self.text):
            part = self.text[start.start():start.start() + 60].split("\n\n")[0]
            near = re.findall(r"\d+", part) + [m[:3] for m in re.findall(MONTH, part)]
            if all(d in near for d in dates):
                return []
        return [f'the date "{text}"']

    @staticmethod
    def is_date(text):
        """'Year 1 Semester 1' is not a date. "2024", "Mar 2025" and "Present" are."""
        return not re.search(r"\d", text) or bool(re.search(r"\b(?:19|20)\d\d\b|" + MONTH, text.lower()))

    def check_sentence(self, text):
        """Free text may be reworded, but new numbers, links and big claims are not allowed."""
        problems = self.check_numbers(text)
        problems += [f'the claim "{w}"' for w in words(text) if w in STRONG_WORDS and not self.knows_word(w)]
        for link in re.findall(r"https?://\S+|\S+@\S+\.\S+", text):
            problems += self.check_link(link.rstrip(".,)"))
        return problems
