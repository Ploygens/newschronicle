import json
import os
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

POLLINATIONS_API_KEY = os.environ.get("POLLINATIONS_API_KEY", "")
API_URL = "https://gen.pollinations.ai/v1/chat/completions"

RSS_FEEDS = {
    "World": "https://feeds.bbci.co.uk/news/world/rss.xml",
    "Tech": "https://feeds.bbci.co.uk/news/technology/rss.xml",
    "Business": "https://feeds.bbci.co.uk/news/business/rss.xml",
    "Science": "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml",
}


def fetch_live_headlines(limit_per_category: int = 3) -> list[dict]:
    headlines = []
    headers = {"User-Agent": "NewsChronicleBot/1.0"}

    for category, url in RSS_FEEDS.items():
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=15) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)
            for item in root.findall(".//item")[:limit_per_category]:
                title = (item.findtext("title") or "").strip()
                desc = (item.findtext("description") or "").strip()
                link = (item.findtext("link") or "").strip()
                if title:
                    headlines.append(
                        {
                            "category": category,
                            "title": title,
                            "description": desc,
                            "url": link,
                        }
                    )
        except Exception as err:
            print(f"Warning: Could not fetch {category} feed: {err}")

    return headlines


def build_prompt(today_str: str, live_headlines: list[dict]) -> str:
    headlines_text = json.dumps(live_headlines, ensure_ascii=False)
    return (
        f"You are the editor-in-chief of NewsChronicle, a crisp daily digital newspaper. "
        f"Using ONLY the real-time headlines provided below, compile today's front-page edition for {today_str} "
        f"as valid JSON only (no markdown fences) with this exact structure:\n"
        f'{{"date": "{today_str}", "headline": "Main title summarizing the top story", '
        f'"subheadline": "Short deck", '
        f'"lead_story": {{"title": "...", "summary": "2-3 sentences", "category": "World", "url": "source url"}}, '
        f'"briefs": [{{"title": "...", "summary": "1-2 sentences", "category": "Tech", "url": "source url"}}, '
        f'{{"title": "...", "summary": "1-2 sentences", "category": "Business", "url": "source url"}}, '
        f'{{"title": "...", "summary": "1-2 sentences", "category": "Science", "url": "source url"}}]}}\n\n'
        f"Real-time headlines:\n{headlines_text}"
    )


def build_lead_image_url(lead_story: dict) -> str:
    title = lead_story.get("title", "global news editorial")
    category = lead_story.get("category", "World")
    image_prompt = (
        f"Editorial newspaper photojournalism illustration for {category} news story: "
        f"{title}, clean composition, dramatic natural lighting, high contrast, no text"
    )
    encoded_prompt = urllib.parse.quote(image_prompt)
    return f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=1200&height=630&nologo=true"


def fetch_ai_edition(today_str: str, live_headlines: list[dict]) -> dict:
    payload = {
        "model": "openai",
        "messages": [
            {"role": "system", "content": "Return only raw, valid JSON. Do not invent news facts."},
            {"role": "user", "content": build_prompt(today_str, live_headlines)},
        ],
        "temperature": 0.4,
    }

    headers = {"Content-Type": "application/json"}
    if POLLINATIONS_API_KEY:
        headers["Authorization"] = f"Bearer {POLLINATIONS_API_KEY}"

    req = urllib.request.Request(
        API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    with urllib.request.urlopen(req, timeout=60) as response:
        result = json.loads(response.read().decode("utf-8"))

    content = result["choices"][0]["message"]["content"].strip()
    if content.startswith("```"):
        content = content.strip("`").replace("json", "", 1).strip()

    edition = json.loads(content)
    if "lead_story" in edition and isinstance(edition["lead_story"], dict):
        edition["lead_story"]["image_url"] = build_lead_image_url(edition["lead_story"])

    return edition


def save_edition(edition: dict, date_slug: str) -> None:
    os.makedirs("data/archive", exist_ok=True)

    # 1. Save latest edition for the front page
    latest_path = "data/latest.json"
    with open(latest_path, "w", encoding="utf-8") as f:
        json.dump(edition, f, indent=2, ensure_ascii=False)

    # 2. Save permanent dated snapshot
    archive_file = f"data/archive/{date_slug}.json"
    with open(archive_file, "w", encoding="utf-8") as f:
        json.dump(edition, f, indent=2, ensure_ascii=False)

    # 3. Update archive index (newest first)
    index_path = "data/archive.json"
    archive_index = []
    if os.path.exists(index_path):
        try:
            with open(index_path, "r", encoding="utf-8") as f:
                archive_index = json.load(f)
        except Exception:
            archive_index = []

    entry = {
        "date": date_slug,
        "label": edition.get("date", date_slug),
        "headline": edition.get("headline", "Daily Edition"),
        "file": archive_file,
    }
    archive_index = [item for item in archive_index if item.get("date") != date_slug]
    archive_index.insert(0, entry)

    with open(index_path, "w", encoding="utf-8") as f:
        json.dump(archive_index, f, indent=2, ensure_ascii=False)

    print(f"Saved latest edition, snapshot {archive_file}, and updated {index_path}")


def main() -> None:
    now_utc = datetime.now(timezone.utc)
    today_str = now_utc.strftime("%B %d, %Y")
    date_slug = now_utc.strftime("%Y-%m-%d")
    live_headlines = fetch_live_headlines()
    print(f"Fetched {len(live_headlines)} live headlines.")
    edition = fetch_ai_edition(today_str, live_headlines)
    save_edition(edition, date_slug)


if __name__ == "__main__":
    main()
