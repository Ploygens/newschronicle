import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone

POLLINATIONS_API_KEY = os.environ.get("POLLINATIONS_API_KEY", "")
API_URL = "https://gen.pollinations.ai/v1/chat/completions"


def build_prompt(today_str: str) -> str:
    return (
        f"You are the editor-in-chief of NewsChronicle, a crisp daily digital newspaper. "
        f"Generate today's front-page edition for {today_str} as valid JSON only (no markdown fences) "
        f"with this exact structure:\n"
        f'{{"date": "{today_str}", "headline": "Main title", "subheadline": "Short deck", '
        f'"lead_story": {{"title": "...", "summary": "2-3 sentences", "category": "World"}}, '
        f'"briefs": [{{"title": "...", "summary": "1-2 sentences", "category": "Tech"}}, '
        f'{{"title": "...", "summary": "1-2 sentences", "category": "Business"}}, '
        f'{{"title": "...", "summary": "1-2 sentences", "category": "Science"}}]}}'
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


def fetch_ai_edition(today_str: str) -> dict:
    payload = {
        "model": "openai",
        "messages": [
            {"role": "system", "content": "Return only raw, valid JSON."},
            {"role": "user", "content": build_prompt(today_str)},
        ],
        "temperature": 0.7,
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


def save_edition(edition: dict, path: str = "data/latest.json") -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(edition, f, indent=2, ensure_ascii=False)
    print(f"Saved new edition to {path}")


def main() -> None:
    today_str = datetime.now(timezone.utc).strftime("%B %d, %Y")
    edition = fetch_ai_edition(today_str)
    save_edition(edition)


if __name__ == "__main__":
    main()
