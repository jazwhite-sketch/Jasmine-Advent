"""Generate a date-checked preview of the Leo horoscope for the calendar."""
from datetime import datetime, timedelta
import gzip
from html.parser import HTMLParser
from itertools import product
import json
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

SOURCE = "https://www.astrowoche.de/tageshoroskop/heute/loewe"
PARTS = ("Vormittag", "Nachmittag", "Abend")


class TextBlocks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.blocks = []
        self.tag = None
        self.fragments = []

    def handle_starttag(self, tag, attrs):
        if tag in {"h1", "h2", "h3", "p"}:
            self.tag = tag
            self.fragments = []

    def handle_data(self, data):
        if self.tag:
            self.fragments.append(data)

    def handle_endtag(self, tag):
        if tag == self.tag:
            self.blocks.append((tag, " ".join("".join(self.fragments).split())))
            self.tag = None


MAX_QUOTED_WORDS = 24
ABBREVIATION = re.compile(r"(?:\b(?:ca|bzw|usw|z|d|u|Dr|Nr|ggf|inkl|Mio|Std)\.|\d\.)$", re.IGNORECASE)
SENTENCE_END = re.compile(r'(?<=[.!?])\s+(?=[„"A-ZÄÖÜ0-9])')


def sentences(text):
    start = 0
    for boundary in SENTENCE_END.finditer(text):
        candidate = text[start:boundary.start()]
        if not ABBREVIATION.search(candidate) and not candidate.endswith("..."):
            yield candidate
            start = boundary.end()
    tail = text[start:]
    if tail.endswith((".", "!", "?")) and not tail.endswith("..."):
        yield tail


def select_excerpts(paragraphs, title):
    budget = MAX_QUOTED_WORDS - len(title.split())
    choices = []
    for part in PARTS:
        excerpts = [
            (index, sentence, len(sentence.split()))
            for index, sentence in enumerate(sentences(" ".join(paragraphs[part])))
            if 4 <= len(sentence.split()) <= budget
        ]
        choices.append(excerpts + [(0, "", 0)])

    best = {}
    best_rank = (0, 0, 0)
    for combination in product(*choices):
        total = sum(words for _, _, words in combination)
        if total > budget:
            continue
        selected = {
            part: sentence for part, (_, sentence, _) in zip(PARTS, combination)
            if sentence
        }
        rank = (len(selected), -sum(index for index, _, _ in combination), total)
        if rank > best_rank:
            best, best_rank = selected, rank
    return best


def parse_horoscope(html, day):
    parser = TextBlocks()
    parser.feed(html)
    blocks = parser.blocks
    heading = re.compile(r"Tageshoroskop\s*[-–]\s*Löwe für den " + re.escape(day.strftime("%d.%m.%Y")))
    for index, (tag, text) in enumerate(blocks):
        if tag == "h1" and heading.fullmatch(text):
            break
    else:
        raise ValueError("Datierte Löwe-Überschrift fehlt oder Datum stimmt nicht.")

    result = {"date": day.isoformat(), "title": "", "sections": {}}
    paragraphs = {part: [] for part in PARTS}
    part = None
    for tag, text in blocks[index + 1:]:
        if tag in {"h1", "h2"}:
            if tag == "h2" and not result["title"] and part is None and text:
                result["title"] = text if len(text.split()) <= 6 else "Löwe am heutigen Tag"
                continue
            break
        if tag == "h3":
            part = text if text in PARTS else None
            if part is None and all(paragraphs.values()):
                break
        if tag == "p" and part and text:
            paragraphs[part].append(text)
    if not result["title"] or not all(paragraphs.values()):
        raise ValueError("Die erwarteten Abschnitte fehlen.")
    result["sections"] = select_excerpts(paragraphs, result["title"])
    return result


def fetch_horoscope(url, day):
    request = Request(url, headers={
        "Accept": "text/html",
        "Accept-Encoding": "gzip",
        "Cache-Control": "no-cache",
    })
    with urlopen(request, timeout=20) as response:
        payload = response.read(3_000_000)
        if response.headers.get("Content-Encoding") == "gzip":
            payload = gzip.decompress(payload)
        html = payload.decode(response.headers.get_content_charset() or "utf-8")
    return parse_horoscope(html, day)


def publish_horoscopes(directory, today):
    sources = (
        (today, SOURCE),
        (today + timedelta(days=1), SOURCE.replace("/heute/", "/morgen/")),
    )
    for day, source in sources:
        if day.month != 12 or day.day > 24:
            continue
        try:
            result = fetch_horoscope(source, day)
            if not result["sections"]:
                raise ValueError("Kein vollständiger kurzer Auszug verfügbar.")
        except (OSError, ValueError, EOFError) as error:
            print(f"::warning::Astrowoche für {day.isoformat()}: {error}")
            continue

        directory.mkdir(parents=True, exist_ok=True)
        path = directory / (day.isoformat() + ".json")
        path.write_text(json.dumps(result, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Astrowoche für {day.isoformat()} vorbereitet ({len(result['sections'])} Abschnitte)")


if __name__ == "__main__":
    publish_horoscopes(Path(sys.argv[1]), datetime.now(ZoneInfo("Europe/Berlin")).date())
