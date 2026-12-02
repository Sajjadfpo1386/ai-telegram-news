import os
import re
import json
import time
import html
import mimetypes
import requests
import feedparser
import xml.etree.ElementTree as ET

from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin, urlparse


# =====================================================
# تنظیمات اصلی
# =====================================================

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHANNEL_ID = os.environ["CHANNEL_ID"]

DB_FILE = "published.json"

MAX_NEWS_PER_RUN = int(os.getenv("MAX_NEWS_PER_RUN", "10"))
DAYS_BACK = int(os.getenv("DAYS_BACK", "7"))

OPENALEX_API_KEY = os.getenv("OPENALEX_API_KEY", "")
SEMANTIC_SCHOLAR_API_KEY = os.getenv("SEMANTIC_SCHOLAR_API_KEY", "")
IEEE_API_KEY = os.getenv("IEEE_API_KEY", "")
SPRINGER_API_KEY = os.getenv("SPRINGER_API_KEY", "")
CORE_API_KEY = os.getenv("CORE_API_KEY", "")

CONTACT_EMAIL = os.getenv("CONTACT_EMAIL", "")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; JonobResearchBot/1.0)"
}

TRANSLATION_URL = "https://api.mymemory.translated.net/get"

MAX_IMAGE_SIZE = 10 * 1024 * 1024
MAX_VIDEO_SIZE = 45 * 1024 * 1024


# =====================================================
# دسته‌بندی
# =====================================================

CATEGORIES = {

    "⚡ مهندسی برق": [
        "electrical engineering",
        "power systems",
        "power electronics",
        "electronic circuits",
        "semiconductor",
        "microelectronics",
        "signal processing",
        "wireless communication",
        "antenna",
        "electromagnetics",
        "control systems",
        "VLSI",
        "FPGA",
        "electric machines",
        "smart grid",
        "photovoltaic"
    ],

    "💻 مهندسی کامپیوتر": [
        "computer engineering",
        "computer architecture",
        "computer networks",
        "operating systems",
        "embedded systems",
        "computer hardware",
        "cybersecurity",
        "distributed systems",
        "cloud computing",
        "software engineering",
        "database systems"
    ],

    "🧠 هوش مصنوعی": [
        "artificial intelligence",
        "machine learning",
        "deep learning",
        "neural networks",
        "natural language processing",
        "computer vision",
        "large language models",
        "reinforcement learning",
        "generative AI"
    ],

    "🤖 رباتیک": [
        "robotics",
        "robot",
        "autonomous robots",
        "robot manipulation",
        "robot control",
        "mobile robotics",
        "humanoid robot",
        "unmanned aerial vehicle",
        "UAV",
        "multi-agent robotics"
    ]
}


# =====================================================
# منابع RSS
# =====================================================

RSS_SOURCES = {

    "NASA":
        "https://www.nasa.gov/rss/dyn/breaking_news.rss",

    "Nature":
        "https://www.nature.com/nature.rss",

    "IEEE Spectrum":
        "https://spectrum.ieee.org/feeds/feed.rss",

    "arXiv AI":
        "https://export.arxiv.org/rss/cs.AI",

    "arXiv Robotics":
        "https://export.arxiv.org/rss/cs.RO",

    "arXiv Electrical Systems":
        "https://export.arxiv.org/rss/eess.SY",

    "arXiv Signal Processing":
        "https://export.arxiv.org/rss/eess.SP",

    "arXiv Computer Engineering":
        "https://export.arxiv.org/rss/cs.CE",

    "arXiv Computer Vision":
        "https://export.arxiv.org/rss/cs.CV"
}


# =====================================================
# مدیریت اخبار منتشرشده
# =====================================================

def load_published():

    try:
        with open(DB_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)

            return set(data if isinstance(data, list) else [])

    except (FileNotFoundError, json.JSONDecodeError):
        return set()


def save_published(items):

    with open(DB_FILE, "w", encoding="utf-8") as file:
        json.dump(
            sorted(items),
            file,
            ensure_ascii=False,
            indent=2
        )


# =====================================================
# پاک‌سازی متن
# =====================================================

def clean_text(value):

    value = re.sub(r"<[^>]+>", " ", value or "")
    value = html.unescape(value)

    return re.sub(r"\s+", " ", value).strip()


# =====================================================
# دسته‌بندی مقالات
# =====================================================

def classify(title, abstract=""):

    text = (title + " " + abstract).lower()

    scores = {}

    for category, terms in CATEGORIES.items():

        score = sum(
            1 for term in terms
            if term.lower() in text
        )

        if score:
            scores[category] = score

    if not scores:
        return None

    return max(scores, key=scores.get)


# =====================================================
# ترجمه
# =====================================================

def translate_text(text):

    text = (text or "").strip()

    if not text:
        return ""

    chunks = [
        text[i:i + 350]
        for i in range(0, min(len(text), 1200), 350)
    ]

    output = []

    for chunk in chunks:

        try:

            response = requests.get(
                TRANSLATION_URL,
                params={
                    "q": chunk,
                    "langpair": "en|fa"
                },
                timeout=25
            )

            response.raise_for_status()

            data = response.json()

            translated = (
                data.get("responseData", {})
                .get("translatedText", "")
            )

            if not translated:
                return text

            output.append(html.unescape(translated))

            time.sleep(1)

        except Exception as error:

            print("Translation error:", error)

            return text

    return " ".join(output)


def translate_pair(title, abstract):

    fa_title = translate_text(title)

    fa_abstract = translate_text(
        (abstract or "")[:1000]
    )

    return fa_title, fa_abstract


# =====================================================
# استخراج تصویر و ویدئو از صفحه مقاله
# =====================================================

def extract_page_media(page_url):

    result = {
        "image": "",
        "video": ""
    }

    if not page_url:
        return result

    try:

        response = requests.get(
            page_url,
            headers=HEADERS,
            timeout=20,
            allow_redirects=True
        )

        response.raise_for_status()

        content = response.text[:2_000_000]

        # تصویر Open Graph
        image_patterns = [
            r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)',
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image',
            r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)',
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']twitter:image'
        ]

        for pattern in image_patterns:

            match = re.search(
                pattern,
                content,
                re.IGNORECASE
            )

            if match:

                result["image"] = urljoin(
                    response.url,
                    html.unescape(match.group(1))
                )

                break

        # ویدئو Open Graph
        video_patterns = [
            r'<meta[^>]+property=["\']og:video:url["\'][^>]+content=["\']([^"\']+)',
            r'<meta[^>]+property=["\']og:video["\'][^>]+content=["\']([^"\']+)',
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:video'
        ]

        for pattern in video_patterns:

            match = re.search(
                pattern,
                content,
                re.IGNORECASE
            )

            if match:

                result["video"] = urljoin(
                    response.url,
                    html.unescape(match.group(1))
                )

                break

        # بررسی تگ video
        if not result["video"]:

            match = re.search(
                r'<video[^>]+src=["\']([^"\']+)',
                content,
                re.IGNORECASE
            )

            if match:

                result["video"] = urljoin(
                    response.url,
                    html.unescape(match.group(1))
                )

        # بررسی تصویر اصلی صفحه
        if not result["image"]:

            match = re.search(
                r'<img[^>]+src=["\']([^"\']+)',
                content,
                re.IGNORECASE
            )

            if match:

                candidate = urljoin(
                    response.url,
                    html.unescape(match.group(1))
                )

                if candidate.startswith("http"):
                    result["image"] = candidate

    except Exception as error:

        print("Page media extraction error:", error)

    return result


# =====================================================
# دریافت فایل رسانه از اینترنت
# =====================================================

def download_media(url, media_type):

    if not url:
        return None

    try:

        response = requests.get(
            url,
            headers=HEADERS,
            stream=True,
            timeout=35
        )

        response.raise_for_status()

        content_type = response.headers.get(
            "Content-Type",
            ""
        ).lower()

        if media_type == "photo":

            if not content_type.startswith("image/"):
                return None

            limit = MAX_IMAGE_SIZE

        else:

            if not (
                content_type.startswith("video/")
                or "application/octet-stream" in content_type
            ):
                return None

            limit = MAX_VIDEO_SIZE

        content_length = int(
            response.headers.get("Content-Length", 0)
        )

        if content_length > limit:
            print("Media file is too large.")
            return None

        data = bytearray()

        for chunk in response.iter_content(1024 * 64):

            if not chunk:
                continue

            data.extend(chunk)

            if len(data) > limit:
                print("Media download exceeded size limit.")
                return None

        if not data:
            return None

        extension = mimetypes.guess_extension(
            content_type.split(";")[0]
        )

        if not extension:
            extension = ".jpg" if media_type == "photo" else ".mp4"

        filename = (
            "jonob_image" + extension
            if media_type == "photo"
            else "jonob_video" + extension
        )

        return filename, bytes(data)

    except Exception as error:

        print("Media download error:", error)

        return None


# =====================================================
# ارسال متن به تلگرام
# =====================================================

def send_text(text):

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    # محدودیت پیام تلگرام حدود 4096 کاراکتر است.
    chunks = []

    while len(text) > 4000:

        split_at = text.rfind("\n", 0, 4000)

        if split_at < 1000:
            split_at = 4000

        chunks.append(text[:split_at])

        text = text[split_at:].strip()

    if text:
        chunks.append(text)

    for chunk in chunks:

        response = requests.post(
            url,
            data={
                "chat_id": CHANNEL_ID,
                "text": chunk,
                "disable_web_page_preview": True
            },
            timeout=35
        )

        response.raise_for_status()

        result = response.json()

        if not result.get("ok"):
            raise RuntimeError(result.get("description"))

        time.sleep(1)


# =====================================================
# ارسال عکس به تلگرام
# =====================================================

def send_photo(text, media):

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"

    filename, content = media

    response = requests.post(
        url,
        data={
            "chat_id": CHANNEL_ID,
            "caption": text[:1000]
        },
        files={
            "photo": (filename, content)
        },
        timeout=60
    )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(result.get("description"))

    # ارسال ادامه متن
    if len(text) > 1000:
        send_text(text[1000:])


# =====================================================
# ارسال ویدئو به تلگرام
# =====================================================

def send_video(text, media):

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendVideo"

    filename, content = media

    response = requests.post(
        url,
        data={
            "chat_id": CHANNEL_ID,
            "caption": text[:1000],
            "supports_streaming": True
        },
        files={
            "video": (filename, content)
        },
        timeout=120
    )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(result.get("description"))

    if len(text) > 1000:
        send_text(text[1000:])


# =====================================================
# ارسال هوشمند رسانه
# =====================================================

def send_telegram(text, image_url="", video_url=""):

    # اولویت با ویدئو
    if video_url:

        video = download_media(
            video_url,
            "video"
        )

        if video:

            try:

                send_video(text, video)

                print("Video published.")

                return

            except Exception as error:

                print("Video sending failed:", error)

    # در صورت نبود ویدئو یا خطا، عکس
    if image_url:

        photo = download_media(
            image_url,
            "photo"
        )

        if photo:

            try:

                send_photo(text, photo)

                print("Photo published.")

                return

            except Exception as error:

                print("Photo sending failed:", error)

    # در نهایت ارسال متن
    send_text(text)

    print("Text published.")


# =====================================================
# بازسازی چکیده OpenAlex
# =====================================================

def extract_abstract_openalex(inverted):

    if not isinstance(inverted, dict):
        return ""

    words = {}

    for word, positions in inverted.items():

        for position in positions:
            words[position] = word

    return " ".join(
        words[i] for i in sorted(words)
    )


# =====================================================
# افزودن خبر یا مقاله
# =====================================================

def add_result(
    results,
    source,
    title,
    abstract,
    url,
    authors="",
    date="",
    doi="",
    image="",
    video=""
):

    title = clean_text(title)
    abstract = clean_text(abstract)

    if not title or not url:
        return

    category = classify(title, abstract)

    if not category:
        return

    key = doi.lower().strip() if doi else url.strip()

    if not key:
        return

    results.append({

        "id": key,
        "source": source,
        "title": title,
        "abstract": abstract,
        "url": url,
        "authors": authors,
        "date": date,
        "doi": doi,
        "category": category,
        "image": image,
        "video": video

    })


# =====================================================
# دریافت RSS
# =====================================================

def fetch_rss(results):

    for source, feed_url in RSS_SOURCES.items():

        try:

            response = requests.get(
                feed_url,
                headers=HEADERS,
                timeout=30
            )

            response.raise_for_status()

            feed = feedparser.parse(response.content)

            for entry in feed.entries[:30]:

                title = entry.get("title", "")

                summary = entry.get(
                    "summary",
                    entry.get("description", "")
                )

                link = entry.get("link", "")

                image = ""
                video = ""

                # دریافت رسانه از Media RSS
                for media in entry.get("media_content", []):

                    media_url = media.get("url", "")
                    media_type = media.get("type", "")

                    if media_type.startswith("video/"):
                        video = media_url

                    elif media_type.startswith("image/"):
                        image = media_url

                # تصویر بندانگشتی
                if not image:

                    thumbnails = entry.get(
                        "media_thumbnail",
                        []
                    )

                    if thumbnails:
                        image = thumbnails[0].get("url", "")

                # فایل‌های پیوست
                for enclosure in entry.get("enclosures", []):

                    media_url = enclosure.get(
                        "href",
                        enclosure.get("url", "")
                    )

                    media_type = enclosure.get("type", "")

                    if media_type.startswith("video/"):
                        video = media_url

                    elif media_type.startswith("image/") and not image:
                        image = media_url

                # استخراج از صفحه اصلی
                if not image or not video:

                    page_media = extract_page_media(link)

                    image = image or page_media["image"]
                    video = video or page_media["video"]

                add_result(
                    results,
                    source,
                    title,
                    summary,
                    link,
                    image=image,
                    video=video
                )

        except Exception as error:

            print(f"[RSS] {source}:", error)


# =====================================================
# OpenAlex
# =====================================================

def fetch_openalex(results):

    base = "https://api.openalex.org/works"

    since = (
        datetime.now(timezone.utc)
        - timedelta(days=DAYS_BACK)
    ).date().isoformat()

    for category, terms in CATEGORIES.items():

        try:

            params = {

                "search": terms[0],

                "filter":
                    f"from_publication_date:{since},type:article",

                "sort": "publication_date:desc",

                "per_page": 15,

                "select":
                    "id,doi,title,publication_date,"
                    "authorships,abstract_inverted_index,"
                    "primary_location"

            }

            if OPENALEX_API_KEY:
                params["api_key"] = OPENALEX_API_KEY

            if CONTACT_EMAIL:
                params["mailto"] = CONTACT_EMAIL

            response = requests.get(
                base,
                params=params,
                headers=HEADERS,
                timeout=30
            )

            response.raise_for_status()

            for work in response.json().get("results", []):

                authors = ", ".join(
                    a.get("author", {}).get("display_name", "")
                    for a in work.get("authorships", [])[:5]
                )

                doi = work.get("doi") or ""

                url = doi or work.get("id", "")

                abstract = extract_abstract_openalex(
                    work.get("abstract_inverted_index")
                )

                add_result(
                    results,
                    "OpenAlex",
                    work.get("title", ""),
                    abstract,
                    url,
                    authors,
                    work.get("publication_date", ""),
                    doi
                )

            time.sleep(1)

        except Exception as error:

            print(f"[OpenAlex] {category}:", error)


# =====================================================
# Crossref
# =====================================================

def fetch_crossref(results):

    since = (
        datetime.now(timezone.utc)
        - timedelta(days=DAYS_BACK)
    ).strftime("%Y-%m-%d")

    for category, terms in CATEGORIES.items():

        try:

            params = {

                "query": terms[0],

                "filter":
                    f"from-pub-date:{since},type:journal-article",

                "sort": "published",

                "order": "desc",

                "rows": 12

            }

            if CONTACT_EMAIL:
                params["mailto"] = CONTACT_EMAIL

            response = requests.get(
                "https://api.crossref.org/works",
                params=params,
                headers=HEADERS,
                timeout=30
            )

            response.raise_for_status()

            works = response.json().get(
                "message", {}
            ).get("items", [])

            for work in works:

                title = (work.get("title") or [""])[0]

                abstract = clean_text(
                    work.get("abstract", "")
                )

                authors = ", ".join(

                    " ".join(
                        x for x in [
                            author.get("given"),
                            author.get("family")
                        ]
                        if x
                    )

                    for author in work.get("author", [])[:5]
                )

                doi = work.get("DOI", "")

                url = work.get("URL") or (
                    f"https://doi.org/{doi}"
                    if doi else ""
                )

                date_parts = (
                    work.get("published", {})
                    .get("date-parts", [[]])[0]
                )

                date = (
                    "-".join(map(str, date_parts))
                    if date_parts else ""
                )

                add_result(
                    results,
                    "Crossref",
                    title,
                    abstract,
                    url,
                    authors,
                    date,
                    doi
                )

            time.sleep(1)

        except Exception as error:

            print(f"[Crossref] {category}:", error)


# =====================================================
# PubMed
# =====================================================

def fetch_pubmed(results):

    queries = [

        '"biomedical engineering" OR "medical device" OR biosensor',

        '"medical imaging" AND (engineering OR algorithm)',

        '"neural engineering" OR "brain computer interface"'

    ]

    for query in queries:

        try:

            search = requests.get(
                "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
                params={
                    "db": "pubmed",
                    "term": query,
                    "retmax": 12,
                    "sort": "date",
                    "retmode": "json",
                    "datetype": "pdat",
                    "reldate": DAYS_BACK
                },
                headers=HEADERS,
                timeout=25
            )

            search.raise_for_status()

            ids = search.json().get(
                "esearchresult", {}
            ).get("idlist", [])

            if not ids:
                continue

            fetch = requests.get(
                "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi",
                params={
                    "db": "pubmed",
                    "id": ",".join(ids),
                    "retmode": "xml"
                },
                headers=HEADERS,
                timeout=35
            )

            fetch.raise_for_status()

            root = ET.fromstring(fetch.text)

            for article in root.findall(".//PubmedArticle"):

                title_node = article.find(".//ArticleTitle")

                title = (
                    "".join(title_node.itertext())
                    if title_node is not None else ""
                )

                abstract = " ".join(
                    "".join(x.itertext())
                    for x in article.findall(".//Abstract/AbstractText")
                )

                pmid = article.findtext(".//PMID", default="")

                date = article.findtext(
                    ".//PubDate/Year",
                    default=""
                )

                authors = []

                for author in article.findall(".//Author")[:5]:

                    name = " ".join(filter(None, [
                        author.findtext("ForeName"),
                        author.findtext("LastName")
                    ]))

                    if name:
                        authors.append(name)

                url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"

                add_result(
                    results,
                    "PubMed",
                    title,
                    abstract,
                    url,
                    ", ".join(authors),
                    date
                )

            time.sleep(0.5)

        except Exception as error:

            print("[PubMed]:", error)


# =====================================================
# Semantic Scholar
# =====================================================

def fetch_semantic_scholar(results):

    if not SEMANTIC_SCHOLAR_API_KEY:
        print("[Semantic Scholar] API Key تنظیم نشده.")
        return

    for category, terms in CATEGORIES.items():

        try:

            response = requests.get(
                "https://api.semanticscholar.org/graph/v1/paper/search",
                params={
                    "query": terms[0],
                    "limit": 10,
                    "fields": "title,abstract,authors,year,externalIds,url"
                },
                headers={
                    **HEADERS,
                    "x-api-key": SEMANTIC_SCHOLAR_API_KEY
                },
                timeout=30
            )

            response.raise_for_status()

            for paper in response.json().get("data", []):

                authors = ", ".join(
                    a.get("name", "")
                    for a in paper.get("authors", [])[:5]
                )

                doi = (
                    paper.get("externalIds") or {}
                ).get("DOI", "")

                add_result(
                    results,
                    "Semantic Scholar",
                    paper.get("title", ""),
                    paper.get("abstract", ""),
                    paper.get("url", ""),
                    authors,
                    str(paper.get("year", "")),
                    doi
                )

            time.sleep(1)

        except Exception as error:

            print(f"[Semantic Scholar] {category}:", error)


# =====================================================
# IEEE Xplore
# =====================================================

def fetch_ieee(results):

    if not IEEE_API_KEY:
        print("[IEEE Xplore] API Key تنظیم نشده.")
        return

    for category, terms in CATEGORIES.items():

        try:

            response = requests.get(
                "https://ieeexploreapi.ieee.org/api/v1/search/articles",
                params={
                    "apikey": IEEE_API_KEY,
                    "format": "json",
                    "max_records": 10,
                    "start_record": 1,
                    "sort_order": "desc",
                    "sort_field": "publication_year",
                    "querytext": terms[0]
                },
                headers=HEADERS,
                timeout=30
            )

            response.raise_for_status()

            for paper in response.json().get("articles", []):

                doi = paper.get("doi", "")

                url = paper.get("html_url") or (
                    f"https://doi.org/{doi}"
                    if doi else ""
                )

                authors = ", ".join(
                    a.get("full_name", "")
                    for a in paper.get(
                        "authors", {}
                    ).get("authors", [])[:5]
                )

                add_result(
                    results,
                    "IEEE Xplore",
                    paper.get("title", ""),
                    paper.get("abstract", ""),
                    url,
                    authors,
                    str(paper.get("publication_year", "")),
                    doi
                )

            time.sleep(1)

        except Exception as error:

            print(f"[IEEE Xplore] {category}:", error)


# =====================================================
# Springer Nature
# =====================================================

def fetch_springer(results):

    if not SPRINGER_API_KEY:
        print("[Springer] API Key تنظیم نشده.")
        return

    for category, terms in CATEGORIES.items():

        try:

            response = requests.get(
                "https://api.springernature.com/meta/v2/json",
                params={
                    "q": terms[0],
                    "api_key": SPRINGER_API_KEY,
                    "p": 10
                },
                headers=HEADERS,
                timeout=30
            )

            response.raise_for_status()

            for paper in response.json().get("records", []):

                doi = paper.get("doi", "")

                url = (
                    paper.get("url", [{}])[0].get("value", "")
                    if paper.get("url") else ""
                )

                authors = ", ".join(
                    paper.get("creators", [])[:5]
                )

                add_result(
                    results,
                    "Springer Nature",
                    paper.get("title", ""),
                    paper.get("abstract", ""),
                    url,
                    authors,
                    paper.get("publicationDate", ""),
                    doi
                )

            time.sleep(1)

        except Exception as error:

            print(f"[Springer] {category}:", error)


# =====================================================
# CORE
# =====================================================

def fetch_core(results):

    if not CORE_API_KEY:
        print("[CORE] API Key تنظیم نشده.")
        return

    for category, terms in CATEGORIES.items():

        try:

            response = requests.get(
                "https://api.core.ac.uk/v3/search/works",
                params={
                    "q": terms[0],
                    "limit": 10
                },
                headers={
                    **HEADERS,
                    "Authorization": f"Bearer {CORE_API_KEY}"
                },
                timeout=30
            )

            response.raise_for_status()

            for paper in response.json().get("results", []):

                authors = ", ".join(
                    a.get("name", "")
                    for a in paper.get("authors", [])[:5]
                )

                urls = paper.get("sourceFulltextUrls") or []

                url = paper.get("downloadUrl") or (
                    urls[0] if urls else ""
                )

                add_result(
                    results,
                    "CORE",
                    paper.get("title", ""),
                    paper.get("abstract", ""),
                    url,
                    authors,
                    str(paper.get("yearPublished", ""))
                )

            time.sleep(1)

        except Exception as error:

            print(f"[CORE] {category}:", error)


# =====================================================
# ساخت پیام مقاله
# =====================================================

def build_message(item):

    title, abstract = translate_pair(
        item["title"],
        item["abstract"]
    )

    if not title:
        title = item["title"]

    if not abstract:
        abstract = "چکیده در اطلاعات عمومی این مقاله موجود نیست."

    authors = (
        item.get("authors")
        or "در اطلاعات منبع درج نشده"
    )

    date = (
        item.get("date")
        or "درج نشده"
    )

    doi = (
        item.get("doi")
        or "ندارد"
    )

    message = (

        f"{item['category']}\n\n"

        f"📄 مقاله پژوهشی جدید\n\n"

        f"📌 عنوان:\n{title}\n\n"

        f"📝 چکیده:\n{abstract}\n\n"

        f"👨‍🔬 نویسندگان: {authors[:350]}\n\n"

        f"📅 تاریخ انتشار: {date}\n"

        f"🏛 پایگاه: {item['source']}\n"

        f"🔖 DOI: {doi}\n\n"

        f"🔗 مقاله اصلی:\n{item['url']}\n\n"

        f"━━━━━━━━━━━━━━\n"

        f"🌐 @jonobnewschannel"

    )

    return message


# =====================================================
# انتشار مقاله با رسانه
# =====================================================

def publish_item(item):

    print("بررسی رسانه:", item["title"])

    image_url = item.get("image", "")
    video_url = item.get("video", "")

    # اگر رسانه از RSS دریافت نشده باشد،
    # صفحه اصلی مقاله بررسی می‌شود.

    if not image_url or not video_url:

        media = extract_page_media(
            item.get("url", "")
        )

        image_url = image_url or media.get("image", "")
        video_url = video_url or media.get("video", "")

    message = build_message(item)

    send_telegram(
        message,
        image_url=image_url,
        video_url=video_url
    )


# =====================================================
# اجرای اصلی
# =====================================================

def main():

    published = load_published()

    results = []

    print("================================")
    print("شروع ربات خبری و پژوهشی جنوب")
    print("================================")

    print("دریافت RSS و arXiv...")
    fetch_rss(results)

    print("دریافت OpenAlex...")
    fetch_openalex(results)

    print("دریافت Crossref...")
    fetch_crossref(results)

    print("دریافت PubMed...")
    fetch_pubmed(results)

    print("دریافت Semantic Scholar...")
    fetch_semantic_scholar(results)

    print("دریافت IEEE Xplore...")
    fetch_ieee(results)

    print("دریافت Springer...")
    fetch_springer(results)

    print("دریافت CORE...")
    fetch_core(results)

    # حذف مقالات تکراری

    unique = {}

    for item in results:

        if item["id"] not in published:
            unique[item["id"]] = item

    candidates = list(unique.values())

    candidates.sort(
        key=lambda x: x.get("date", ""),
        reverse=True
    )

    print("تعداد موارد جدید:", len(candidates))

    count = 0

    for item in candidates:

        if count >= MAX_NEWS_PER_RUN:
            break

        try:

            print("انتشار:", item["title"])

            publish_item(item)

            published.add(item["id"])

            save_published(published)

            count += 1

            print("با موفقیت منتشر شد:", count)

            time.sleep(3)

        except Exception as error:

            print("خطای انتشار:", error)

            time.sleep(2)

    print("==============================")
    print("پایان اجرای ربات جنوب")
    print("تعداد منتشرشده:", count)
    print("==============================")


if __name__ == "__main__":

    main()
