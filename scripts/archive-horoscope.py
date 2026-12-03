"""Save the current German Leo horoscope under its verified calendar date."""
from datetime import datetime
import json
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

API = "https://sigastra.com/api/v1/daily?lang=de&sign=leo&full=1"
CALENDAR = "https://jazwhite-sketch.github.io/Jasmine-Advent/"


def extract_horoscope(data, date):
    items = data.get("items") or []
    item = items[0] if isinstance(items, list) and items else None
    if not isinstance(item, dict):
        raise ValueError("Die Antwort enthält kein Horoskop.")
    sign, title, text = (item.get(key) for key in ("sign", "title", "text"))
    if (data.get("date") != date or data.get("kind") != "daily"
            or data.get("lang") != "de" or data.get("full") is not True
            or not isinstance(sign, str) or sign.lower() not in ("leo", "löwe")
            or not isinstance(text, str) or not text.strip()):
        raise ValueError("Datum, Sprache, Sternzeichen oder Volltext stimmen nicht.")
    return {
        "date": date, "kind": "daily", "lang": "de", "full": True,
        "items": [{
            "sign": "Leo",
            "title": title if isinstance(title, str) and title.strip() else "Löwe-Tageshoroskop",
            "text": text,
        }],
    }


def main():
    today = datetime.now(ZoneInfo("Europe/Berlin")).date()
    if today.month != 12 or not 1 <= today.day <= 24:
        return
    date = today.isoformat()
    directory = Path("horoscopes")
    target = directory / f"{date}.json"
    if target.is_file():
        try:
            extract_horoscope(json.loads(target.read_text(encoding="utf-8")), date)
            return
        except (ValueError, AttributeError):
            pass

    request = Request(API, headers={
        "Accept": "application/json",
        "Referer": CALENDAR,
        "User-Agent": "Jasmine-Advent/1.0",
    })
    try:
        with urlopen(request, timeout=15) as response:
            horoscope = extract_horoscope(json.load(response), date)
    except (OSError, ValueError, AttributeError) as error:
        print(f"::warning::Horoskop für {date} konnte nicht archiviert werden: {error}")
        return
    directory.mkdir(exist_ok=True)
    target.write_text(json.dumps(horoscope, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Deutsches Löwe-Tageshoroskop für {date} gespeichert.")


if __name__ == "__main__":
    main()
