import os
import json
import html
import requests
import feedparser

# تنظیمات ربات
BOT_TOKEN = os.environ["BOT_TOKEN"]
CHANNEL_ID = os.environ["@jonobnewschannel"]

# منابع خبری
NEWS_SOURCES = {
    "BBC فارسی": "https://feeds.bbci.co.uk/persian/rss.xml",
    "دویچه‌وله فارسی": "https://rss.dw.com/rdf/rss-fa-all"
}

# فایل ذخیره اخبار منتشرشده
DB_FILE = "published.json"


def load_published():
    if os.path.exists(DB_FILE):
        with open(DB_FILE, "r", encoding="utf-8") as file:
            return json.load(file)
    return []


def save_published(data):
    with open(DB_FILE, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)


def send_to_telegram(message):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    response = requests.post(
        url,
        data={
            "chat_id": CHANNEL_ID,
            "text": message,
            "parse_mode": "HTML",
            "disable_web_page_preview": False
        },
        timeout=30
    )

    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(
            f"Telegram Error: {result.get('description')}"
        )

    print("پیام با موفقیت منتشر شد!")
    return result


def collect_news():
    published = load_published()
    new_published = list(published)

    for source_name, rss_url in NEWS_SOURCES.items():

        print(f"بررسی منبع: {source_name}")

        feed = feedparser.parse(rss_url)

        if feed.bozo and not feed.entries:
            print("خطا در دریافت منبع:", source_name)
            continue

        for item in reversed(feed.entries[:20]):

            news_id = item.get("id") or item.get("link")

            if not news_id or news_id in published:
                continue

            title = item.get("title", "بدون عنوان")
            link = item.get("link", "")
            summary = item.get("summary", "")

            title = html.escape(title)
            summary = html.escape(summary[:700])
            source = html.escape(source_name)

            message = (
                f"📰 <b>{title}</b>\n\n"
                f"{summary}\n\n"
                f"📡 منبع: {source}\n"
                f"🔗 <a href='{html.escape(link, quote=True)}'>مشاهده خبر اصلی</a>"
            )

            try:
                send_to_telegram(message)

                print("خبر منتشر شد:", title)

                new_published.append(news_id)

                if len(new_published) > 2000:
                    new_published = new_published[-2000:]

            except Exception as error:
                print("خطا در انتشار:", error)

            if len(new_published) - len(published) >= 3:
                break

    save_published(new_published)


if __name__ == "__main__":
    collect_news()
