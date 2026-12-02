import os
import json
import html
import re
import time
import requests
import feedparser

from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

# =====================================
# تنظیمات اصلی
# =====================================

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHANNEL_ID = os.environ["CHANNEL_ID"]

DB_FILE = "published.json"

MAX_NEWS_PER_RUN = 10

TRANSLATION_URL = "https://api.mymemory.translated.net/get"

HEADERS = {
    "User-Agent": "Mozilla/5.0"
}

NEWS_SOURCES = {
    "NASA": "https://www.nasa.gov/rss/dyn/breaking_news.rss",
    "Nature": "https://www.nature.com/nature.rss",
    "arXiv AI": "https://export.arxiv.org/rss/cs.AI",
    "IEEE Spectrum": "https://spectrum.ieee.org/feeds/feed.rss",
}

# =====================================
# کلمات کلیدی مهندسی برق
# =====================================

KEYWORDS = [
    "electrical engineering",
    "electronics engineering",
    "electronic circuit",
    "circuit design",
    "integrated circuit",
    "analog circuit",
    "digital circuit",
    "power electronics",
    "power system",
    "electric power",
    "smart grid",
    "electrical grid",
    "electric motor",
    "electric machine",
    "power generation",
    "power transmission",
    "power distribution",
    "renewable energy",
    "solar cell",
    "photovoltaic",
    "semiconductor",
    "microelectronics",
    "transistor",
    "chip design",
    "signal processing",
    "digital signal processing",
    "image processing",
    "wireless communication",
    "telecommunication",
    "antenna",
    "radio frequency",
    "microwave engineering",
    "optical communication",
    "fiber optic",
    "electromagnetic",
    "electromagnetics",
    "electromagnetic wave",
    "control system",
    "control engineering",
    "industrial control",
    "embedded system",
    "robotics",
    "robot control",
    "sensor technology",
    "microcontroller",
    "fpga",
    "vlsi",
    "pcb design",
    "battery management system",
    "electric vehicle",
    "energy storage",
    "artificial intelligence in power",
    "machine learning in power",
    "hardware acceleration",
    "power semiconductor",
]

# =====================================
# مدیریت اخبار منتشرشده
# =====================================

def load_published():

    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)

    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_published(data):

    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# =====================================
# پاک‌سازی متن
# =====================================

def clean_text(text):

    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text)

    return text.strip()


# =====================================
# فیلتر اخبار مهندسی برق
# =====================================

def is_electrical_news(title, summary):

    text = (title + " " + summary).lower()

    for keyword in KEYWORDS:

        if keyword in text:
            return True

    return False


# =====================================
# ترجمه انگلیسی به فارسی
# =====================================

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
            raise Exception("ترجمه خالی است")

        translated_chunks.append(
            html.unescape(translated)
        )

        time.sleep(1.2)

    return " ".join(translated_chunks)


def translate_news(title, summary):

    try:

        print("ترجمه عنوان...")

        fa_title = translate_text(title)

        print("ترجمه خلاصه...")

        fa_summary = translate_text(summary[:350])

        if not fa_title:
            return None, None

        return fa_title, fa_summary

    except Exception as error:

        print("خطای ترجمه:", error)

        return None, None


# =====================================
# استخراج عکس و فیلم از صفحه مقاله
# =====================================

class MediaParser(HTMLParser):

    def __init__(self):

        super().__init__()

        self.images = []
        self.videos = []

    def handle_starttag(self, tag, attrs):

        attrs = dict(attrs)

        if tag == "meta":

            key = (
                attrs.get("property")
                or attrs.get("name")
                or ""
            ).lower()

            content = attrs.get("content", "")

            if not content:
                return

            if key in [
                "og:image",
                "og:image:url",
                "twitter:image"
            ]:

                self.images.append(content)

            if key in [
                "og:video",
                "og:video:url",
                "og:video:secure_url"
            ]:

                self.videos.append(content)

        if tag == "video":

            src = attrs.get("src")

            if src:
                self.videos.append(src)

            poster = attrs.get("poster")

            if poster:
                self.images.append(poster)

        if tag == "source":

            src = attrs.get("src")

            if src:
                self.videos.append(src)

        if tag == "img":

            src = (
                attrs.get("src")
                or attrs.get("data-src")
                or attrs.get("data-original")
            )

            if src:
                self.images.append(src)


# =====================================
# استخراج رسانه از RSS
# =====================================

def get_rss_media(item):

    videos = []
    images = []

    for media in item.get("media_content", []):

        url = media.get("url", "")

        if not url:
            continue

        media_type = media.get("type", "").lower()
        path = urlparse(url).path.lower()

        if "video" in media_type or path.endswith(
            (".mp4", ".webm", ".mov", ".m4v")
        ):

            videos.append(url)

        elif "image" in media_type or path.endswith(
            (".jpg", ".jpeg", ".png", ".webp")
        ):

            images.append(url)

    for enclosure in item.get("enclosures", []):

        url = (
            enclosure.get("href")
            or enclosure.get("url", "")
        )

        media_type = enclosure.get("type", "").lower()

        if not url:
            continue

        if "video" in media_type:
            videos.append(url)

        elif "image" in media_type:
            images.append(url)

    for thumbnail in item.get("media_thumbnail", []):

        url = thumbnail.get("url")

        if url:
            images.append(url)

    if videos:
        return "video", videos[0]

    if images:
        return "photo", images[0]

    return None, None


# =====================================
# استخراج رسانه از صفحه مقاله
# =====================================

def get_article_media(item, article_url):

    print("بررسی رسانه مقاله...")

    media_type, media_url = get_rss_media(item)

    if media_url:

        print("رسانه از RSS پیدا شد.")

        return media_type, urljoin(article_url, media_url)

    try:

        response = requests.get(
            article_url,
            headers=HEADERS,
            timeout=30
        )

        response.raise_for_status()

        parser = MediaParser()

        parser.feed(response.text)

        for url in parser.videos:

            url = urljoin(article_url, url)

            path = urlparse(url).path.lower()

            if path.endswith(
                (".mp4", ".webm", ".mov", ".m4v")
            ):

                print("ویدئو پیدا شد.")

                return "video", url

        for url in parser.images:

            url = urljoin(article_url, url)

            path = urlparse(url).path.lower()

            if path.endswith(
                (".jpg", ".jpeg", ".png", ".webp")
            ):

                print("تصویر پیدا شد.")

                return "photo", url

    except Exception as error:

        print("خطای استخراج رسانه:", error)

    print("رسانه پیدا نشد.")

    return None, None


# =====================================
# دانلود رسانه
# =====================================

def download_media(media_url, media_type):

    try:

        response = requests.get(
            media_url,
            headers=HEADERS,
            timeout=60,
            stream=True
        )

        response.raise_for_status()

        content_type = response.headers.get(
            "Content-Type", ""
        ).lower()

        if media_type == "photo":

            if not content_type.startswith("image/"):
                return None

            max_size = 9 * 1024 * 1024

        else:

            if not content_type.startswith("video/"):
                return None

            max_size = 49 * 1024 * 1024

        content = bytearray()

        for chunk in response.iter_content(65536):

            if not chunk:
                continue

            content.extend(chunk)

            if len(content) > max_size:

                print("حجم رسانه بیش از حد مجاز است.")

                return None

        return bytes(content)

    except Exception as error:

        print("خطای دانلود رسانه:", error)

        return None


# =====================================
# ارسال متن به تلگرام
# =====================================

def send_message(message):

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
        raise Exception(result.get("description"))

    print("پیام متنی منتشر شد.")


# =====================================
# ارسال عکس به تلگرام
# =====================================

def send_photo(photo_data, caption):

    url = (
        f"https://api.telegram.org/"
        f"bot{BOT_TOKEN}/sendPhoto"
    )

    response = requests.post(
        url,
        data={
            "chat_id": CHANNEL_ID,
            "caption": caption[:1024]
        },
        files={
            "photo": ("news.jpg", photo_data)
        },
        timeout=60
    )

    result = response.json()

    if not result.get("ok"):
        raise Exception(result.get("description"))

    print("عکس منتشر شد.")


# =====================================
# ارسال ویدئو به تلگرام
# =====================================

def send_video(video_data, caption):

    url = (
        f"https://api.telegram.org/"
        f"bot{BOT_TOKEN}/sendVideo"
    )

    response = requests.post(
        url,
        data={
            "chat_id": CHANNEL_ID,
            "caption": caption[:1024]
        },
        files={
            "video": ("news.mp4", video_data)
        },
        timeout=120
    )

    result = response.json()

    if not result.get("ok"):
        raise Exception(result.get("description"))

    print("ویدئو منتشر شد.")


# =====================================
# ساخت متن خبر
# =====================================

def create_message(title, summary, source, link):

    return (
        f"⚡ {title}\n\n"
        f"{summary}\n\n"
        f"📚 حوزه: مهندسی برق\n"
        f"📡 منبع: {source}\n"
        f"🔗 مقاله اصلی:\n{link}\n\n"
        f"━━━━━━━━━━━━━━\n"
        f"🌐 @jonobnewschannel"
    )


# =====================================
# انتشار خبر
# =====================================

def publish_news(item, title, summary, source, link):

    fa_title, fa_summary = translate_news(
        title,
        summary
    )

    if not fa_title:

        print("خبر به دلیل خطای ترجمه رد شد.")

        return False

    message = create_message(
        fa_title,
        fa_summary,
        source,
        link
    )

    media_type, media_url = get_article_media(
        item,
        link
    )

    if media_type and media_url:

        media_data = download_media(
            media_url,
            media_type
        )

        if media_data:

            try:

                if media_type == "photo":

                    send_photo(media_data, message)

                elif media_type == "video":

                    send_video(media_data, message)

                return True

            except Exception as error:

                print("خطای ارسال رسانه:", error)

    try:

        send_message(message)

        return True

    except Exception as error:

        print("خطای انتشار:", error)

        return False


# =====================================
# دریافت و بررسی اخبار
# =====================================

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
                headers=HEADERS,
                timeout=30
            )

            response.raise_for_status()

            feed = feedparser.parse(response.content)

        except Exception as error:

            print("خطای دریافت خبر:", error)

            continue

        print("تعداد اخبار:", len(feed.entries))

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

            print("\nبررسی خبر:", title)

            if not is_electrical_news(title, summary):

                print("خبر مرتبط با مهندسی برق نیست.")

                continue

            print("خبر مرتبط با مهندسی برق است.")

            success = publish_news(
                item,
                title,
                summary,
                source,
                link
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

    print("\n======================")

    print(
        "تعداد نهایی اخبار منتشرشده:",
        published_count
    )


# =====================================
# اجرای ربات
# =====================================

if __name__ == "__main__":
    collect_news()
