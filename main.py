import os
import re
import json
import time
import html
import requests
import feedparser
import xml.etree.ElementTree as ET

from io import BytesIO
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from PIL import Image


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

MAX_IMAGE_SIZE = 10 * 1024 * 1024
MAX_VIDEO_SIZE = 45 * 1024 * 1024

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; JonobResearchBot/2.0)"
}

TRANSLATION_URL = "https://api.mymemory.translated.net/get"


# =====================================================
# دسته‌بندی موضوعات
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


def shorten(text, limit):

    text = clean_text(text)

    if len(text) <= limit:
        return text

    shortened = text[:limit].rsplit(" ", 1)[0]

    return shortened.rstrip(" ,.;:-") + "..."


# =====================================================
# تشخیص دسته مقاله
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
# ترجمه انگلیسی به فارسی
# =====================================================

def translate_text(text):

    text = (text or "").strip()

    if not text:
        return ""

    chunks = [
        text[i:i + 350]
        for i in range(0, min(len(text), 1000), 350)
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
        (abstract or "")[:650]
    )

    return fa_title, fa_abstract


# =====================================================
# بررسی اعتبار آدرس تصویر
# =====================================================

def valid_image_url(url):

    if not url:
        return False

    url = url.lower()

    blocked_words = [
        "logo",
        "icon",
        "avatar",
        "favicon",
        "banner",
        "advertisement",
        "advert",
        "sprite",
        "tracking",
        "pixel",
        "placeholder",
        "loading"
    ]

    if any(word in url for word in blocked_words):
        return False

    if not url.startswith(("http://", "https://")):
        return False

    return True


# =====================================================
# استخراج عکس و فیلم از صفحه مقاله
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

        soup = BeautifulSoup(
            response.text[:2_000_000],
            "html.parser"
        )

        # اولویت تصاویر اصلی مقاله

        selectors = [
            'meta[property="og:image"]',
            'meta[property="og:image:url"]',
            'meta[name="twitter:image"]'
        ]

        for selector in selectors:

            tag = soup.select_one(selector)

            if tag and tag.get("content"):

                image_url = urljoin(
                    response.url,
                    tag["content"]
                )

                if valid_image_url(image_url):

                    result["image"] = image_url

                    break

        # استخراج ویدئو

        video_tag = soup.find("video")

        if video_tag:

            source = video_tag.find("source")

            if source and source.get("src"):

                result["video"] = urljoin(
                    response.url,
                    source["src"]
                )

            elif video_tag.get("src"):

                result["video"] = urljoin(
                    response.url,
                    video_tag["src"]
                )

        # استخراج ویدئوی Open Graph

        if not result["video"]:

            video_tag = soup.find(
                "meta",
                property=re.compile(r"og:video")
            )

            if video_tag and video_tag.get("content"):

                result["video"] = urljoin(
                    response.url,
                    video_tag["content"]
                )

        return result

    except Exception as error:

        print("Page media error:", error)

        return result


# =====================================================
# دانلود و اعتبارسنجی عکس
# =====================================================

def download_image(url):

    if not valid_image_url(url):
        return None

    try:

        response = requests.get(
            url,
            headers=HEADERS,
            timeout=30,
            stream=True
        )

        response.raise_for_status()

        content_type = response.headers.get(
            "Content-Type", ""
        ).lower()

        if not content_type.startswith("image/"):
            return None

        content_length = int(
            response.headers.get("Content-Length", 0)
        )

        if content_length > MAX_IMAGE_SIZE:
            return None

        data = bytearray()

        for chunk in response.iter_content(65536):

            if chunk:

                data.extend(chunk)

                if len(data) > MAX_IMAGE_SIZE:
                    return None

        if not data:
            return None

        # بررسی ابعاد و نسبت تصویر

        image = Image.open(BytesIO(data))

        width, height = image.size

        if width < 300 or height < 180:
            return None

        ratio = width / height

        if ratio < 0.5 or ratio > 2.5:
            return None

        image.verify()

        # تبدیل به JPEG برای سازگاری بهتر تلگرام

        image = Image.open(BytesIO(data)).convert("RGB")

        output = BytesIO()

        image.save(
            output,
            format="JPEG",
            quality=88
        )

        output.seek(0)

        return output

    except Exception as error:

        print("Image rejected:", error)

        return None


# =====================================================
# دانلود ویدئو
# =====================================================

def download_video(url):

    if not url:
        return None

    try:

        response = requests.get(
            url,
            headers=HEADERS,
            timeout=45,
            stream=True
        )

        response.raise_for_status()

        content_type = response.headers.get(
            "Content-Type", ""
        ).lower()

        if not content_type.startswith("video/"):
            return None

        content_length = int(
            response.headers.get("Content-Length", 0)
        )

        if content_length > MAX_VIDEO_SIZE:
            return None

        data = bytearray()

        for chunk in response.iter_content(65536):

            if chunk:

                data.extend(chunk)

                if len(data) > MAX_VIDEO_SIZE:
                    return None

        if not data:
            return None

        return BytesIO(data)

    except Exception as error:

        print("Video download error:", error)

        return None


# =====================================================
# ارسال متن به تلگرام
# =====================================================

def send_text(text):

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    response = requests.post(
        url,
        data={
            "chat_id": CHANNEL_ID,
            "text": text[:4000],
            "disable_web_page_preview": True
        },
        timeout=35
    )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):

        raise RuntimeError(
            result.get("description")
        )


# =====================================================
# ارسال عکس
# =====================================================

def send_photo(text, image):

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"

    response = requests.post(
        url,
        data={
            "chat_id": CHANNEL_ID,
            "caption": text[:1000]
        },
        files={
            "photo": ("jonob.jpg", image, "image/jpeg")
        },
        timeout=60
    )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):

        raise RuntimeError(
            result.get("description")
        )


# =====================================================
# ارسال ویدئو
# =====================================================

def send_video(text, video):

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendVideo"

    response = requests.post(
        url,
        data={
            "chat_id": CHANNEL_ID,
            "caption": text[:1000],
            "supports_streaming": True
        },
        files={
            "video": ("jonob.mp4", video, "video/mp4")
        },
        timeout=120
    )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):

        raise RuntimeError(
            result.get("description")
        )


# =====================================================
# ارسال هوشمند رسانه
# =====================================================

def send_telegram(text, image_url="", video_url=""):

    # ابتدا ویدئو

    if video_url:

        video = download_video(video_url)

        if video:

            try:

                send_video(text, video)

                print("Video sent successfully")

                return

            except Exception as error:

                print("Video sending failed:", error)

    # سپس تصویر

    if image_url:

        image = download_image(image_url)

        if image:

            try:

                send_photo(text, image)

                print("Photo sent successfully")

                return

            except Exception as error:

                print("Photo sending failed:", error)

    # در صورت نبود رسانه، فقط متن

    send_text(text)

    print("Text sent successfully")


# =====================================================
# استخراج چکیده OpenAlex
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
# افزودن نتیجه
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

                # رسانه‌های RSS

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

                # پیوست‌های RSS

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

                # بررسی صفحه مقاله در صورت نبود رسانه

                if not image or not video:

                    media = extract_page_media(link)

                    image = image or media["image"]

                    video = video or media["video"]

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
                    "authorships,abstract_inverted_index"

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

                    for x in article.findall(
                        ".//Abstract/AbstractText"
                    )

                )

                pmid = article.findtext(
                    ".//PMID",
                    default=""
                )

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
# ساخت پیام کوتاه
# =====================================================

def build_message(item):

    title, abstract = translate_pair(
        item["title"],
        item["abstract"]
    )

    if not title:
        title = item["title"]

    if not abstract:
        abstract = "چکیده در منبع موجود نیست."

    # محدودیت چکیده
    abstract = shorten(abstract, 300)

    # محدودیت عنوان
    title = shorten(title, 180)

    authors = shorten(
        item.get("authors") or "ذکر نشده",
        80
    )

    date = shorten(
        item.get("date") or "ذکر نشده",
        25
    )

    source = shorten(
        item.get("source") or "نامشخص",
        45
    )

    message = (

        f"{item['category']}\n\n"

        f"📄 مقاله پژوهشی جدید\n\n"

        f"📌 {title}\n\n"

        f"📝 چکیده:\n{abstract}\n\n"

        f"👨‍🔬 نویسندگان: {authors}\n"

        f"📅 تاریخ: {date}\n"

        f"🏛 منبع: {source}\n\n"

        f"🔗 مطالعه مقاله:\n{item['url']}\n\n"

        f"🌐 @jonobnewschannel"

    )

    return message


# =====================================================
# انتشار مقاله
# =====================================================

def publish_item(item):

    image_url = item.get("image", "")

    video_url = item.get("video", "")

    # بررسی صفحه مقاله برای رسانه بهتر

    if not image_url or not video_url:

        media = extract_page_media(
            item.get("url", "")
        )

        image_url = image_url or media["image"]

        video_url = video_url or media["video"]

    message = build_message(item)

    # اولویت عکس است؛ ویدئو فقط در صورت وجود
    # ویدئوی مستقیم و قابل‌دریافت ارسال می‌شود.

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

    # حذف موارد تکراری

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

            print("در حال انتشار:", item["title"])

            publish_item(item)

            published.add(item["id"])

            save_published(published)

            count += 1

            print("منتشر شد:", count)

            time.sleep(3)

        except Exception as error:

            print("خطای انتشار:", error)

            time.sleep(2)

    print("================================")
    print("پایان اجرای ربات جنوب")
    print("تعداد منتشرشده:", count)
    print("================================")


if __name__ == "__main__":

    main()
