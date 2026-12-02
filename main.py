import os
import json
import html
import re
import time
import requests
import feedparser

# ==============================
# تنظیمات ربات
# ==============================

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHANNEL_ID = os.environ["CHANNEL_ID"]

DB_FILE = "published.json"

MAX_NEWS_PER_RUN = 10

NEWS_SOURCES = {
    "NASA": "https://www.nasa.gov/rss/dyn/breaking_news.rss",
    "Nature": "https://www.nature.com/nature.rss",
    "arXiv AI": "https://export.arxiv.org/rss/cs.AI",
    "IEEE Spectrum": "https://spectrum.ieee.org/feeds/feed.rss",
}

TRANSLATION_URL = "https://api.mymemory.translated.net/get"


# ==============================
# مدیریت اخبار منتشرشده
# ==============================

def load_published():

    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)

    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_published(data):

    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(
            data,
            f,
            ensure_ascii=False,
            indent=2
        )


# ==============================
# پاک‌سازی متن
# ==============================

def clean_text(text):

    text = re.sub(r"<[^>]+>", " ", text or "")

    text = html.unescape(text)

    text = re.sub(r"\s+", " ", text).strip()

    return text


# ==============================
# ترجمه متن انگلیسی به فارسی
# ==============================

def translate_text(text):

    if not text:
        return ""

    chunks = [
        text[i:i + 400]
        for i in range(0, len(text), 400)
    ]

    translated_chunks = []

    for chunk in chunks:

        response = requests.get(
            TRANSLATION_URL,
            params={
                "q": chunk,
                "langpair": "en|fa"
            },
            timeout=30
        )

        response.raise_for_status()

        data = response.json()

        if data.get("responseStatus") != 200:
            raise Exception(
                data.get("responseDetails", "خطای ترجمه")
            )

        translated = data.get(
            "responseData", {}
        ).get("translatedText", "")

        if not translated:
            raise Exception("ترجمه خالی دریافت شد")

        translated_chunks.append(
            html.unescape(translated)
        )

        # فاصله بین درخواست‌ها
        time.sleep(1.2)

    return " ".join(translated_chunks)


# ==============================
# ترجمه عنوان و خلاصه خبر
# ==============================

def translate_news(title, summary):

    try:

        print("ترجمه عنوان خبر...")

        fa_title = translate_text(title)

        print("ترجمه خلاصه خبر...")

        fa_summary = translate_text(summary[:350])

        if not fa_title:
            return None, None

        return fa_title, fa_summary

    except Exception as error:

        print("خطای ترجمه:", error)

        return None, None


# ==============================
# انتشار خبر در تلگرام
# ==============================

def send_to_telegram(message):

    url = (
        f"https://api.telegram.org/"
        f"bot{BOT_TOKEN}/sendMessage"
    )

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

        raise RuntimeError(
            result.get("description")
        )

    print("خبر با موفقیت منتشر شد!")


# ==============================
# دریافت و بررسی اخبار
# ==============================

def collect_news():

    published = load_published()

    new_published = list(published)

    published_count = 0

    for source, rss_url in NEWS_SOURCES.items():

        if published_count >= MAX_NEWS_PER_RUN:
            break

        print("\n======================")

        print("بررسی منبع:", source)

        try:

            response = requests.get(
                rss_url,
                timeout=30,
                headers={
                    "User-Agent": "Mozilla/5.0"
                }
            )

            response.raise_for_status()

            feed = feedparser.parse(
                response.content
            )

        except Exception as error:

            print("خطا در دریافت منبع:", error)

            continue

        print(
            "تعداد اخبار دریافت‌شده:",
            len(feed.entries)
        )

        # بررسی اخبار جدید
        for item in feed.entries:

            if published_count >= MAX_NEWS_PER_RUN:
                break

            news_id = (
                item.get("id")
                or item.get("link")
            )

            if not news_id:
                continue

            if news_id in new_published:
                continue

            title = clean_text(
                item.get("title", "")
            )

            summary = clean_text(
                item.get(
                    "summary",
                    item.get("description", "")
                )
            )

            link = item.get("link", "")

            if not title or not link:
                continue

            print("\nخبر جدید:")
            print(title)

            # ترجمه خبر
            fa_title, fa_summary = translate_news(
                title,
                summary
            )

            # جلوگیری از انتشار خبر انگلیسی
            if not fa_title:

                print(
                    "خبر به دلیل خطای ترجمه منتشر نشد."
                )

                continue

            # ساخت پیام تلگرام
            message = (
                f"🔬 {fa_title}\n\n"
                f"{fa_summary}\n\n"
                f"📡 منبع: {source}\n"
                f"🔗 خبر اصلی:\n{link}\n\n"
                f"━━━━━━━━━━━━━━\n"
                f"🌐 @jonobnewschannel"
            )

            # انتشار خبر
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

                continue

    print("\n======================")

    print(
        "تعداد نهایی اخبار منتشرشده:",
        published_count
    )


# ==============================
# اجرای برنامه
# ==============================

if __name__ == "__main__":

    collect_news()
