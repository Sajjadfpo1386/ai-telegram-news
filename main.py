import os
import json
import html
import re
import time
import requests
import feedparser
from deep_translator import GoogleTranslator

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHANNEL_ID = os.environ["CHANNEL_ID"]

DB_FILE = "published.json"

# حداکثر تعداد خبر در هر اجرا
MAX_NEWS_PER_RUN = 10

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


def translate_news(title, summary):
    separator = "JONOOB_SPLIT_92741"

    original = title + "\n" + separator + "\n" + summary

    try:
        translated = translator.translate(original)

        if not translated or separator not in translated:
            raise ValueError("ساختار ترجمه نامعتبر است")

        fa_title, fa_summary = translated.split(separator, 1)

        fa_title = fa_title.strip()
        fa_summary = fa_summary.strip()

        if not fa_title:
            raise ValueError("عنوان ترجمه نشده است")

        return fa_title, fa_summary

    except Exception as error:
        print("خطای ترجمه:", error)
        return None, None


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

        if published_count >= MAX_NEWS_PER_RUN:
            break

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

        # خبرهای جدیدتر در اولویت
        for item in feed.entries:

            if published_count >= MAX_NEWS_PER_RUN:
                break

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

            print("در حال ترجمه:", title)

            fa_title, fa_summary = translate_news(
                title,
                summary[:1500]
            )

            # اگر ترجمه شکست خورد، خبر انگلیسی منتشر نشود
            if not fa_title:
                print("خبر به دلیل خطای ترجمه رد شد.")
                time.sleep(2)
                continue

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

                print(
                    "تعداد اخبار منتشرشده:",
                    published_count
                )

            except Exception as error:
                print("خطای انتشار:", error)

            # فاصله برای جلوگیری از محدودیت ترجمه
            time.sleep(1.2)

    print("تعداد نهایی اخبار منتشرشده:", published_count)


if __name__ == "__main__":
    collect_news()
