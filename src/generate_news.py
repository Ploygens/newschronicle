import html as html_lib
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

CATEGORY_SCENES = {
    "World": "architectural exterior of a parliament building at dusk, wide shot, overcast sky, documentary photography, no people's faces, no text",
    "Tech": "macro studio photograph of illuminated fiber optic cables and silicon circuit board, shallow depth of field, no text",
    "Business": "aerial photograph of container ships at a modern port terminal at sunrise, crisp documentary style, no text",
    "Science": "research laboratory glassware and coastal monitoring buoys in calm ocean water, natural daylight, no text",
}


def fetch_live_headlines(limit_per_category: int = 5) -> list[dict]:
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
        f"You are the Editor-in-Chief and Senior Analyst of NewsChronicle (blog.ploygen.com), "
        f"an authoritative digital newspaper focused on delivering deep, original journalism. "
        f"Using ONLY the real-time headlines provided below as your factual grounding, compile today's "
        f"front-page edition for {today_str} as valid JSON only (no markdown fences) with this exact structure:\n"
        f'{{"date": "{today_str}", '
        f'"headline": "Compelling main headline summarizing the top story", '
        f'"subheadline": "Analytical one-sentence deck explaining the broader significance", '
        f'"lead_story": {{'
        f'"title": "...", '
        f'"category": "World", '
        f'"author": "NewsChronicle Editorial Desk", '
        f'"read_time": "4 min read", '
        f'"summary": "2-sentence executive summary for previews", '
        f'"image_prompt": "15-25 word concrete visual scene depicting the story setting and objects without names, logos, or text", '
        f'"key_takeaways": ["Point 1", "Point 2", "Point 3"], '
        f'"body_paragraphs": ["Paragraph 1 (context & what happened)", "Paragraph 2 (deeper background)", "Paragraph 3 (implications for citizens/markets/policy)", "Paragraph 4 (what to watch next)"], '
        f'"why_it_matters": "3-4 sentences of original analytical perspective on the broader impact", '
        f'"editorial_note": "2 sentences offering a balanced takeaway for readers", '
        f'"url": "source url"}}, '
       f'"briefs": ['
        f'{{"title": "...", "summary": "3-4 informative sentences adding context", "category": "World", "url": "source url"}}, '
        f'{{"title": "...", "summary": "3-4 informative sentences adding context", "category": "Tech", "url": "source url"}}, '
        f'{{"title": "...", "summary": "3-4 informative sentences adding context", "category": "Business", "url": "source url"}}, '
        f'{{"title": "...", "summary": "3-4 informative sentences adding context", "category": "Science", "url": "source url"}}, '
        f'{{"title": "...", "summary": "3-4 informative sentences adding context", "category": "Tech", "url": "source url"}}, '
        f'{{"title": "...", "summary": "3-4 informative sentences adding context", "category": "Business", "url": "source url"}}'
        f']}}\n\n'
        f"Ensure you return EXACTLY 6 distinct briefings in addition to the lead_story (7 articles total). "
        f"Ensure the lead story body paragraphs are rich, well-written, original analysis (roughly 500-700 words total) "
        f"that strictly avoids inventing fake facts beyond the headlines below.\n\n"
        f"Real-time headlines:\n{headlines_text}"
    )


def build_lead_image_url(lead_story: dict) -> str:
    category = lead_story.get("category", "World")
    custom_scene = (lead_story.get("image_prompt") or "").strip()
    scene = custom_scene or CATEGORY_SCENES.get(category, CATEGORY_SCENES["World"])
    prompt = f"{scene}, photorealistic editorial photography, no watermark, no logo, no text"
    encoded = urllib.parse.quote(prompt)
    return f"https://image.pollinations.ai/prompt/{encoded}?width=1200&height=630&nologo=true&nofeed=true"


def verify_and_localize_image(image_url: str, date_slug: str) -> str:
    """Download image during GitHub Actions; return local repo path only if valid."""
    if not image_url.startswith("https://"):
        return ""
    try:
        req = urllib.request.Request(image_url, headers={"User-Agent": "NewsChronicleBot/1.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            data = resp.read()
        if not ctype.startswith("image/") or len(data) < 15_000:
            return ""
        os.makedirs("assets", exist_ok=True)
        ext = "png" if "png" in ctype else "jpg"
        out_path = f"assets/lead-{date_slug}.{ext}"
        with open(out_path, "wb") as f:
            f.write(data)
        return out_path
    except Exception as err:
        print(f"Warning: Image verification failed: {err}")
        return ""


def fetch_ai_edition(today_str: str, date_slug: str, live_headlines: list[dict]) -> dict:
    payload = {
        "model": "openai",
        "messages": [
            {
                "role": "system",
                "content": "Return only raw, valid JSON. Write thorough, AdSense-quality original editorial analysis without inventing fake facts.",
            },
            {"role": "user", "content": build_prompt(today_str, live_headlines)},
        ],
        "temperature": 0.5,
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

    with urllib.request.urlopen(req, timeout=90) as response:
        result = json.loads(response.read().decode("utf-8"))

    content = result["choices"][0]["message"]["content"].strip()
    if content.startswith("```"):
        content = content.strip("`").replace("json", "", 1).strip()

    edition = json.loads(content)
    edition["date_slug"] = date_slug
    if "lead_story" in edition and isinstance(edition["lead_story"], dict):
        remote_url = build_lead_image_url(edition["lead_story"])
        local_path = verify_and_localize_image(remote_url, date_slug)
        edition["lead_story"]["image_url"] = local_path

    return edition


def render_archive_html(edition: dict, date_slug: str) -> str:
    esc = html_lib.escape
    lead = edition.get("lead_story") or {}
    title = esc(edition.get("headline") or lead.get("title") or f"NewsChronicle {date_slug}")
    subheadline = esc(edition.get("subheadline") or "")
    date_label = esc(edition.get("date") or date_slug)
    category = esc(lead.get("category") or "Lead Analysis")
    lead_title = esc(lead.get("title") or title)
    author = esc(lead.get("author") or "NewsChronicle Editorial Desk")
    read_time = esc(lead.get("read_time") or "4 min read")
    meta_desc = esc((lead.get("summary") or subheadline or title)[:160])
    canonical = f"[https://blog.ploygen.com/archive/](https://blog.ploygen.com/archive/){date_slug}.html"

    img_url = lead.get("image_url") or ""
    if img_url.startswith("assets/"):
        img_src = f"../{img_url}"
    elif img_url.startswith("https://"):
        img_src = img_url
    else:
        img_src = ""

    img_html = (
        f'<img src="{esc(img_src)}" alt="{lead_title}" '
        f'style="width:100%;max-height:440px;object-fit:cover;margin:16px 0;" '
        f'onerror="this.style.display=\'none\'" />'
        if img_src
        else ""
    )

    takeaways = lead.get("key_takeaways") or []
    takeaways_html = (
        "<h2>Key Takeaways</h2><ul>"
        + "".join(f"<li>{esc(str(t))}</li>" for t in takeaways)
        + "</ul>"
        if takeaways
        else ""
    )

    paragraphs = lead.get("body_paragraphs") or ([lead.get("summary")] if lead.get("summary") else [])
    body_html = "".join(f"<p>{esc(str(p))}</p>" for p in paragraphs if p)

    why_html = (
        f"<h2>Why It Matters</h2><p>{esc(lead['why_it_matters'])}</p>"
        if lead.get("why_it_matters")
        else ""
    )
    note_html = (
        f"<p><em>Editorial Note: {esc(lead['editorial_note'])}</em></p>"
        if lead.get("editorial_note")
        else ""
    )
    source_url = lead.get("url") or ""
    source_html = (
        f'<p><a href="{esc(source_url)}" rel="noopener noreferrer">Verify original source &rarr;</a></p>'
        if source_url.startswith("https://")
        else ""
    )

    briefs_items = []
    for b in edition.get("briefs") or []:
        b_cat = esc(b.get("category") or "News")
        b_title = esc(b.get("title") or "")
        b_sum = esc(b.get("summary") or "")
        b_url = b.get("url") or ""
        b_link = (
            f' <a href="{esc(b_url)}" rel="noopener noreferrer">Source &rarr;</a>'
            if b_url.startswith("https://")
            else ""
        )
        briefs_items.append(f"<li><strong>[{b_cat}] {b_title}:</strong> {b_sum}{b_link}</li>")
    briefs_html = "<h2>Global Briefings</h2><ul>" + "".join(briefs_items) + "</ul>" if briefs_items else ""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title} — NewsChronicle</title>
  <meta name="description" content="{meta_desc}" />
  <link rel="canonical" href="{canonical}" />
  <style>
    body {{ font-family: Georgia, serif; max-width: 860px; margin: 32px auto; padding: 0 20px; line-height: 1.75; color: #1a1a1a; background: #f8f7f4; }}
    article {{ background: #fff; border: 1px solid #d8d4cc; padding: 32px; }}
    nav {{ font-family: Arial, sans-serif; font-size: 0.9rem; margin-bottom: 20px; }}
    a {{ color: #8b0000; }}
    .meta {{ font-family: Arial, sans-serif; font-size: 0.85rem; color: #555; margin-bottom: 16px; }}
    h1 {{ font-size: 2rem; line-height: 1.25; margin-bottom: 8px; }}
    h2 {{ font-size: 1.2rem; margin-top: 24px; margin-bottom: 8px; }}
    p, li {{ margin-bottom: 12px; }}
    footer {{ margin-top: 28px; padding-top: 14px; border-top: 1px solid #d8d4cc; font-family: Arial, sans-serif; font-size: 0.82rem; }}
  </style>
</head>
<body>
  <article>
    <nav><a href="../index.html">&larr; Latest Edition</a> | <a href="../about.html">About</a> | <a href="../editorial-policy.html">Editorial Policy</a> | <a href="../privacy.html">Privacy</a> | <a href="../contact.html">Contact</a></nav>
    <div class="meta">{category} &bull; {date_label} &bull; {author} &bull; {read_time}</div>
    <h1>{title}</h1>
    <p><em>{subheadline}</em></p>
    <h2>{lead_title}</h2>
    {img_html}
    {takeaways_html}
    {body_html}
    {why_html}
    {note_html}
    {source_html}
    {briefs_html}
    <footer>
      <a href="../about.html">About Us</a> &middot;
      <a href="../editorial-policy.html">Editorial Policy</a> &middot;
      <a href="../privacy.html">Privacy Policy</a> &middot;
      <a href="../contact.html">Contact</a>
    </footer>
  </article>
</body>
</html>
"""


def update_sitemap(archive_index: list[dict], path: str = "sitemap.xml") -> None:
    urls = [
        ("[https://blog.ploygen.com/](https://blog.ploygen.com/)", "daily", "1.0"),
        ("[https://blog.ploygen.com/about.html](https://blog.ploygen.com/about.html)", "monthly", "0.5"),
        ("[https://blog.ploygen.com/editorial-policy.html](https://blog.ploygen.com/editorial-policy.html)", "monthly", "0.5"),
        ("[https://blog.ploygen.com/privacy.html](https://blog.ploygen.com/privacy.html)", "monthly", "0.5"),
        ("[https://blog.ploygen.com/contact.html](https://blog.ploygen.com/contact.html)", "monthly", "0.5"),
    ]
    seen = {u[0] for u in urls}
    for item in archive_index:
        slug = item.get("date")
        if not slug:
            continue
        loc = f"[https://blog.ploygen.com/archive/](https://blog.ploygen.com/archive/){slug}.html"
        if loc not in seen:
            seen.add(loc)
            urls.append((loc, "never", "0.8"))

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="[http://www.sitemaps.org/schemas/sitemap/0.9](http://www.sitemaps.org/schemas/sitemap/0.9)">',
    ]
    for loc, freq, prio in urls:
        lines.append("  <url>")
        lines.append(f"    <loc>{html_lib.escape(loc)}</loc>")
        lines.append(f"    <changefreq>{freq}</changefreq>")
        lines.append(f"    <priority>{prio}</priority>")
        lines.append("  </url>")
    lines.append("</urlset>")

    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def save_edition(edition: dict, date_slug: str) -> None:
    os.makedirs("data/archive", exist_ok=True)
    os.makedirs("archive", exist_ok=True)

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
        "html_file": f"archive/{date_slug}.html",
    }
    archive_index = [item for item in archive_index if item.get("date") != date_slug]
    archive_index.insert(0, entry)

    with open(index_path, "w", encoding="utf-8") as f:
        json.dump(archive_index, f, indent=2, ensure_ascii=False)

    # 4. Render crawlable static archive HTML and refresh sitemap.xml
    html_path = f"archive/{date_slug}.html"
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(render_archive_html(edition, date_slug))

    update_sitemap(archive_index)
    print(f"Saved latest, {archive_file}, {html_path}, and updated sitemap.xml")


def main() -> None:
    now_utc = datetime.now(timezone.utc)
    today_str = now_utc.strftime("%B %d, %Y")
    date_slug = now_utc.strftime("%Y-%m-%d")
    live_headlines = fetch_live_headlines()
    print(f"Fetched {len(live_headlines)} live headlines.")
    edition = fetch_ai_edition(today_str, date_slug, live_headlines)
    save_edition(edition, date_slug)


if __name__ == "__main__":
    main()
