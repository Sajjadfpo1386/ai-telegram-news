import os
import json
import html
import re
import time
import requests
import feedparser
from urllib.parse import urlparse

# =========================
# تنظیمات
# =========================

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHANNEL_ID = os.environ["CHANNEL_ID"]

DB_FILE = "published.json"

MAX_NEWS_PER_RUN = 10

TRANSLATION_URL = "https://api.mymemory.translated.net/get"

NEWS_SOURCES = {
    "NASA": "https://www.nasa.gov/rss/dyn/breaking_news.rss",
    "Nature": "https://www.nature.com/nature.rss",
    "arXiv AI": "https://export.arxiv.org/rss/cs.AI",
    "IEEE Spectrum": "https://spectrum.ieee.org/feeds/feed.rss",
}


# =========================
# مدیریت اخبار منتشرشده
# =========================

def load_published():
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)

    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_published(data):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# =========================
# پاک‌سازی متن
# =========================

def clean_text(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


# =========================
# ترجمه انگلیسی به فارسی
# =========================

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
            raise Exception(data.get("responseDetails"))

        translated = data.get(
            "responseData", {}
        ).get("translatedText", "")

        if not translated:
            raise Exception("ترجمه خالی است")

        translated_chunks.append(
            html.unescape(translated)
        )

        time.sleep(1.2)

    return " ".join(translated_chunks)


def translate_news(title, summary):

    try:
        fa_title = translate_text(title)
        fa_summary = translate_text(summary[:350])

        return fa_title, fa_summary

    except Exception as error:
        print("خطای ترجمه:", error)
        return None, None


# =========================
# پیدا کردن عکس و فیلم
# =========================

def get_media(item):

    video_extensions = (
        ".mp4", ".mov", ".webm", ".m4v"
    )

    image_extensions = (
        ".jpg", ".jpeg", ".png", ".webp", ".gif"
    )

    candidates = []

    # رسانه‌های استاندارد RSS
    for media in item.get("media_content", []):

        url = media.get("url", "")

        if url:
            candidates.append(url)

    # فایل‌های پیوست‌شده به RSS
    for enclosure in item.get("enclosures", []):

        url = enclosure.get("href") or enclosure.get("url")

        if url:
            candidates.append(url)

    # لینک‌های enclosure
    for link in item.get("links", []):

        if link.get("rel") == "enclosure":

            url = link.get("href")

            if url:
                candidates.append(url)

    # تصویر بندانگشتی
    for thumbnail in item.get("media_thumbnail", []):

        url = thumbnail.get("url")

        if url:
            candidates.append(url)

    # جستجوی تصویر در متن HTML خبر
    content = item.get("summary", "")

    image_match = re.search(
        r'<img[^>]+src=["\']([^"\']+)["\']',
        content,
        re.IGNORECASE
    )

    if image_match:
        candidates.append(image_match.group(1))

    # تشخیص نوع رسانه
    for url in candidates:

        path = urlparse(url).path.lower()

        if path.endswith(video_extensions):
            return "video", url

    for url in candidates:

        path = urlparse(url).path.lower()

        if path.endswith(image_extensions):
            return "photo", url

    return None, None


# =========================
# ارسال پیام تلگرام
# =========================

def send_message(message):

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
        raise Exception(result.get("description"))

    print("پیام منتشر شد!")


# =========================
# ارسال عکس
# =========================

def send_photo(photo_url, caption):

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"

    response = requests.post(
        url,
        data={
            "chat_id": CHANNEL_ID,
            "photo": photo_url,
            "caption": caption[:1024]
        },
        timeout=60
    )

    result = response.json()

    if not result.get("ok"):
        raise Exception(result.get("description"))

    print("عکس منتشر شد!")


# =========================
# ارسال ویدئو
# =========================

def send_video(video_url, caption):

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendVideo"

    response = requests.post(
        url,
        data={
            "chat_id": CHANNEL_ID,
            "video": video_url,
            "caption": caption[:1024]
        },
        timeout=120
    )

    result = response.json()

    if not result.get("ok"):
        raise Exception(result.get("description"))

    print("ویدئو منتشر شد!")


# =========================
# انتشار خبر
# =========================

def publish_news(title, summary, source, link, item):

    fa_title, fa_summary = translate_news(
        title,
        summary
    )

    if not fa_title:
        print("خبر به دلیل خطای ترجمه رد شد.")
        return False

    message = (
        f"🔬 {fa_title}\n\n"
        f"{fa_summary}\n\n"
        f"📡 منبع: {source}\n"
        f"🔗 خبر اصلی:\n{link}\n\n"
        f"━━━━━━━━━━━━━━\n"
        f"🌐 @jonobnewschannel"
    )

    media_type, media_url = get_media(item)

    try:

        if media_type == "photo":

            try:
                send_photo(media_url, message)

            except Exception as error:
                print("خطای ارسال عکس:", error)
                send_message(message)

        elif media_type == "video":

            try:
                send_video(media_url, message)

            except Exception as error:
                print("خطای ارسال ویدئو:", error)
                send_message(message)

        else:

            send_message(message)

        return True

    except Exception as error:

        print("خطای انتشار خبر:", error)
        return False


# =========================
# دریافت اخبار
# =========================

def collect_news():

    published = load_published()

    new_published = list(published)

    published_count = 0

    for source, rss_url in NEWS_SOURCES.items():

        if published_count >= MAX_NEWS_PER_RUN:
            break

        print("\nبررسی منبع:", source)

        try:

            response = requests.get(
                rss_url,
                timeout=30,
                headers={
                    "User-Agent": "Mozilla/5.0"
                }
            )

            response.raise_for_status()

            feed = feedparser.parse(response.content)

        except Exception as error:

            print("خطای دریافت خبر:", error)
            continue

        print(
            "تعداد اخبار:",
            len(feed.entries)
        )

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

            print("\nخبر جدید:", title)

            success = publish_news(
                title,
                summary,
                source,
                link,
                item
            )

            if success:

                new_published.append(news_id)

                save_published(new_published)

                published_count += 1

                print(
                    "تعداد اخبار منتشرشده:",
                    published_count
                )

            time.sleep(2)

    print("\nتعداد نهایی اخبار:", published_count)


# =========================
# اجرای ربات
# =========================

if __name__ == "__main__":

    collect_news()
