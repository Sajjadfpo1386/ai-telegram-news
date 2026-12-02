import os
import json
import html
import re
import requests
import feedparser
from deep_translator import GoogleTranslator

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHANNEL_ID = os.environ["CHANNEL_ID"]

DB_FILE = "published.json"

NEWS_SOURCES = {
    "NASA": "https://www.nasa.gov/rss/dyn/breaking_news.rss",
    "Nature": "https://www.nature.com/nature.rss",
    "arXiv AI": "https://export.arxiv.org/rss/cs.AI",
    "IEEE Spectrum": "https://spectrum.ieee.org/feeds/feed.rss",
}

translator = GoogleTranslator(source="auto", target="fa")


def load_published():
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_published(data):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def clean_text(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def translate(text):
    if not text:
        return ""
    try:
        return translator.translate(text[:4000])
    except Exception as error:
        print("خطای ترجمه:", error)
        return text


def send_to_telegram(message):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    response = requests.post(
        url,
        data={
            "chat_id": CHANNEL_ID,
            "text": message,
            "disable_web_page_preview": True
        },
        timeout=30
    )

    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(result.get("description"))

    print("خبر با موفقیت منتشر شد!")


def collect_news():
    published = load_published()
    new_published = list(published)
    published_count = 0

    for source, rss_url in NEWS_SOURCES.items():

        print("بررسی منبع:", source)

        try:
            response = requests.get(
                rss_url,
                timeout=30,
                headers={"User-Agent": "Mozilla/5.0"}
            )
            response.raise_for_status()

            feed = feedparser.parse(response.content)

        except Exception as error:
            print("خطا در دریافت منبع:", error)
            continue

        print("تعداد اخبار دریافت‌شده:", len(feed.entries))

        for item in reversed(feed.entries):

            news_id = item.get("id") or item.get("link")

            if not news_id or news_id in new_published:
                continue

            title = clean_text(item.get("title", ""))
            summary = clean_text(
                item.get("summary", item.get("description", ""))
            )
            link = item.get("link", "")

            if not title or not link:
                continue

            fa_title = translate(title)
            fa_summary = translate(summary[:1500])

            message = (
                f"🔬 {fa_title}\n\n"
                f"{fa_summary}\n\n"
                f"📡 منبع: {source}\n"
                f"🔗 خبر اصلی:\n{link}\n\n"
                f"━━━━━━━━━━━━━━\n"
                f"🌐 @jonobnewschannel"
            )

            try:
                send_to_telegram(message)

                new_published.append(news_id)
                save_published(new_published)

                published_count += 1

            except Exception as error:
                print("خطای انتشار:", error)
                continue

            if published_count >= 3:
                break

        if published_count >= 3:
            break

    print("تعداد اخبار منتشرشده:", published_count)


if __name__ == "__main__":
    collect_news()
