import os
import re
import json
import time
import html
import hashlib
import logging
from datetime import datetime, timezone
from urllib.parse import urlparse
from io import BytesIO

import requests
import feedparser
from bs4 import BeautifulSoup
from PIL import Image


# =====================================================
# تنظیمات اصلی
# =====================================================

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHANNEL_ID = os.getenv("CHANNEL_ID")

OPENALEX_API_KEY = os.getenv("OPENALEX_API_KEY")
SEMANTIC_SCHOLAR_API_KEY = os.getenv("SEMANTIC_SCHOLAR_API_KEY")
CONTACT_EMAIL = os.getenv("CONTACT_EMAIL", "jonob@example.com")

PUBLISHED_FILE = "published.json"

MAX_POSTS_PER_RUN = 8
MAX_NEWS_PER_CATEGORY = 2
MAX_PAPERS_PER_CATEGORY = 2

REQUEST_TIMEOUT = 20
MAX_IMAGE_SIZE = 8 * 1024 * 1024
MAX_VIDEO_SIZE = 45 * 1024 * 1024

HEADERS = {
    "User-Agent": "JonobResearchBot/1.0 (academic news aggregator)"
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)


# =====================================================
# دسته‌بندی‌ها
# =====================================================

CATEGORIES = {
    "برق": [
        "electrical engineering",
        "electronics",
        "power systems",
        "renewable energy",
        "semiconductor",
        "circuit",
        "telecommunications",
        "signal processing"
    ],

    "مهندسی کامپیوتر": [
        "computer engineering",
        "computer science",
        "software engineering",
        "computer architecture",
        "cybersecurity",
        "computer networks",
        "operating systems"
    ],

    "هوش مصنوعی": [
        "artificial intelligence",
        "machine learning",
        "deep learning",
        "neural network",
        "large language model",
        "generative ai",
        "computer vision"
    ],

    "رباتیک": [
        "robotics",
        "robot",
        "autonomous systems",
        "drone",
        "unmanned aerial vehicle",
        "humanoid robot",
        "robotic systems"
    ]
}


# =====================================================
# منابع اخبار
# این منابع فقط در بخش اخبار استفاده می‌شوند.
# =====================================================

NEWS_FEEDS = {
    "برق": [
        ("IEEE Spectrum", "https://spectrum.ieee.org/feeds/feed.rss"),
        ("ScienceDaily", "https://www.sciencedaily.com/rss/matter_energy/electronics.xml"),
        ("TechXplore", "https://techxplore.com/rss-feed/energy-green-tech/")
    ],

    "مهندسی کامپیوتر": [
        ("IEEE Spectrum", "https://spectrum.ieee.org/feeds/feed.rss"),
        ("MIT News", "https://news.mit.edu/rss/topic/computers"),
        ("TechXplore", "https://techxplore.com/rss-feed/computer-sciences/")
    ],

    "هوش مصنوعی": [
        ("MIT News", "https://news.mit.edu/rss/topic/artificial-intelligence2"),
        ("ScienceDaily", "https://www.sciencedaily.com/rss/computers_math/artificial_intelligence.xml"),
        ("TechXplore", "https://techxplore.com/rss-feed/artificial-intelligence/")
    ],

    "رباتیک": [
        ("ScienceDaily", "https://www.sciencedaily.com/rss/computers_math/robotics.xml"),
        ("TechXplore", "https://techxplore.com/rss-feed/robotics-news/"),
        ("NASA", "https://www.nasa.gov/news-release/feed/")
    ]
}


# =====================================================
# ابزارهای عمومی
# =====================================================

def get_session():
    session = requests.Session()
    session.headers.update(HEADERS)
    return session


SESSION = get_session()


def clean_text(text):
    if not text:
        return ""

    soup = BeautifulSoup(str(text), "html.parser")
    text = soup.get_text(" ", strip=True)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text)

    return text.strip()


def shorten(text, limit=250):
    text = clean_text(text)

    if len(text) <= limit:
        return text

    return text[:limit].rsplit(" ", 1)[0].strip() + "..."


def translate_to_persian(text):

    if not text:
        return ""

    text = clean_text(text)

    # اگر متن از قبل فارسی است، ترجمه نکن
    if re.search(r"[\u0600-\u06FF]", text):
        return text

    text = text[:450]

    # سرویس اول: Google Translate
    try:
        response = SESSION.get(
            "https://translate.googleapis.com/translate_a/single",
            params={
                "client": "gtx",
                "sl": "en",
                "tl": "fa",
                "dt": "t",
                "q": text
            },
            timeout=20
        )

        response.raise_for_status()
        data = response.json()

        translated = "".join(
            part[0]
            for part in data[0]
            if part and part[0]
        )

        if translated and translated.strip():
            return translated.strip()

    except Exception as error:
        logging.warning("Google translation failed: %s", error)

    # سرویس دوم: MyMemory
    try:
        response = SESSION.get(
            "https://api.mymemory.translated.net/get",
            params={
                "q": text,
                "langpair": "en|fa"
            },
            timeout=20
        )

        response.raise_for_status()
        data = response.json()

        translated = data.get(
            "responseData", {}
        ).get("translatedText", "")

        translated = html.unescape(translated)

        if (
            translated
            and "MYMEMORY WARNING" not in translated
            and translated.strip()
        ):
            return translated.strip()

    except Exception as error:
        logging.warning("MyMemory translation failed: %s", error)

    logging.error("All translation services failed.")

    return text

def get_date(item):
    try:
        if item.get("published_parsed"):
            dt = datetime(*item.published_parsed[:6])
            return dt.strftime("%Y-%m-%d")

        if item.get("updated_parsed"):
            dt = datetime(*item.updated_parsed[:6])
            return dt.strftime("%Y-%m-%d")

    except Exception:
        pass

    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def make_id(url, title):
    value = url or title
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def load_published():
    if not os.path.exists(PUBLISHED_FILE):
        return set()

    try:
        with open(PUBLISHED_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)

        return set(data)

    except Exception:
        return set()


def save_published(published):
    try:
        with open(PUBLISHED_FILE, "w", encoding="utf-8") as file:
            json.dump(
                list(published)[-5000:],
                file,
                ensure_ascii=False,
                indent=2
            )

    except Exception as error:
        logging.error("Could not save published items: %s", error)


def is_relevant(title, description, category):
    """
    بررسی ارتباط مطلب با دسته‌بندی.
    """

    text = (title + " " + description).lower()

    keywords = CATEGORIES.get(category, [])

    return any(keyword.lower() in text for keyword in keywords)


# =====================================================
# دریافت اخبار از RSS
# =====================================================

def fetch_news():
    results = []

    for category, feeds in NEWS_FEEDS.items():

        for source_name, feed_url in feeds:

            try:
                logging.info(
                    "Fetching news: %s - %s",
                    category,
                    source_name
                )

                response = SESSION.get(
                    feed_url,
                    timeout=REQUEST_TIMEOUT
                )

                response.raise_for_status()

                feed = feedparser.parse(response.content)

                for entry in feed.entries[:15]:

                    title = clean_text(entry.get("title", ""))
                    link = entry.get("link", "")

                    description = clean_text(
                        entry.get("summary", "")
                    )

                    if not title or not link:
                        continue

                    if not is_relevant(
                        title,
                        description,
                        category
                    ):
                        continue

                    results.append({
                        "type": "news",
                        "category": category,
                        "title": title,
                        "description": description,
                        "url": link,
                        "source": source_name,
                        "date": get_date(entry),
                        "image": get_rss_image(entry),
                        "video": "",
                        "id": make_id(link, title)
                    })

            except Exception as error:
                logging.warning(
                    "News source failed (%s): %s",
                    source_name,
                    error
                )

    return results


# =====================================================
# استخراج تصویر از RSS
# =====================================================

def get_rss_image(entry):

    try:
        for item in entry.get("media_content", []):
            url = item.get("url", "")

            if url and valid_media_url(url):
                return url

        for item in entry.get("media_thumbnail", []):
            url = item.get("url", "")

            if url and valid_media_url(url):
                return url

        for item in entry.get("links", []):
            if item.get("type", "").startswith("image/"):
                return item.get("href", "")

        summary = entry.get("summary", "")
        soup = BeautifulSoup(summary, "html.parser")

        image = soup.find("img")

        if image:
            return image.get("src", "")

    except Exception:
        pass

    return ""


def valid_media_url(url):

    if not url:
        return False

    url = url.lower()

    blocked = [
        "logo",
        "favicon",
        "avatar",
        "icon",
        "banner",
        "advertisement",
        "tracking",
        "pixel",
        "placeholder"
    ]

    if any(word in url for word in blocked):
        return False

    return url.startswith("http://") or url.startswith("https://")


# =====================================================
# دریافت مقالات از arXiv
# =====================================================

ARXIV_QUERIES = {
    "برق": [
        'cat:eess.SY',
        'cat:eess.SP',
        'cat:eess.IV'
    ],

    "مهندسی کامپیوتر": [
        'cat:cs.CE',
        'cat:cs.DC',
        'cat:cs.NI'
    ],

    "هوش مصنوعی": [
        'cat:cs.AI',
        'cat:cs.LG',
        'cat:cs.CV'
    ],

    "رباتیک": [
        'cat:cs.RO'
    ]
}


def fetch_arxiv():

    results = []

    for category, queries in ARXIV_QUERIES.items():

        for query in queries:

            try:
                response = SESSION.get(
                    "https://export.arxiv.org/api/query",
                    params={
                        "search_query": query,
                        "start": 0,
                        "max_results": 5,
                        "sortBy": "submittedDate",
                        "sortOrder": "descending"
                    },
                    timeout=REQUEST_TIMEOUT
                )

                response.raise_for_status()

                feed = feedparser.parse(response.content)

                for entry in feed.entries:

                    title = clean_text(entry.get("title", ""))
                    description = clean_text(
                        entry.get("summary", "")
                    )

                    link = entry.get("link", "")

                    if not title or not link:
                        continue

                    results.append({
                        "type": "paper",
                        "category": category,
                        "title": title,
                        "description": description,
                        "url": link,
                        "source": "arXiv",
                        "date": get_date(entry),
                        "image": "",
                        "video": "",
                        "authors": ", ".join(
                            author.get("name", "")
                            for author in entry.get("authors", [])[:5]
                        ),
                        "journal": "arXiv",
                        "id": make_id(link, title)
                    })

            except Exception as error:
                logging.warning("arXiv error: %s", error)

    return results


# =====================================================
# دریافت مقالات از OpenAlex
# =====================================================

def fetch_openalex():

    results = []

    for category, keywords in CATEGORIES.items():

        query = keywords[0]

        try:
            params = {
                "search": query,
                "per-page": 5,
                "sort": "publication_date:desc",
                "select": (
                    "id,doi,title,publication_date,"
                    "authorships,primary_location,abstract_inverted_index"
                )
            }

            if OPENALEX_API_KEY:
                params["api_key"] = OPENALEX_API_KEY

            response = SESSION.get(
                "https://api.openalex.org/works",
                params=params,
                timeout=REQUEST_TIMEOUT
            )

            response.raise_for_status()

            works = response.json().get("results", [])

            for work in works:

                title = clean_text(work.get("title", ""))

                if not title:
                    continue

                abstract = reconstruct_abstract(
                    work.get("abstract_inverted_index")
                )

                location = work.get("primary_location") or {}
                source = location.get("source") or {}

                journal = source.get("display_name", "OpenAlex")

                doi = work.get("doi", "")

                url = (
                    doi
                    if doi
                    else work.get("id", "")
                )

                authors = []

                for author in work.get("authorships", [])[:5]:
                    author_info = author.get("author", {})
                    authors.append(
                        author_info.get("display_name", "")
                    )

                if not is_relevant(title, abstract, category):
                    continue

                results.append({
                    "type": "paper",
                    "category": category,
                    "title": title,
                    "description": abstract,
                    "url": url,
                    "source": "OpenAlex",
                    "date": work.get("publication_date", ""),
                    "image": "",
                    "video": "",
                    "authors": ", ".join(
                        name for name in authors if name
                    ),
                    "journal": journal,
                    "id": make_id(url, title)
                })

        except Exception as error:
            logging.warning("OpenAlex error: %s", error)

    return results


def reconstruct_abstract(index):

    if not index:
        return ""

    try:
        words = {}

        for word, positions in index.items():
            for position in positions:
                words[position] = word

        return " ".join(
            words[position]
            for position in sorted(words)
        )

    except Exception:
        return ""


# =====================================================
# دریافت مقالات از Crossref
# =====================================================

def fetch_crossref():

    results = []

    for category, keywords in CATEGORIES.items():

        query = keywords[0]

        try:
            response = SESSION.get(
                "https://api.crossref.org/works",
                params={
                    "query": query,
                    "rows": 5,
                    "sort": "published",
                    "order": "desc",
                    "select": (
                        "title,author,DOI,published,"
                        "container-title,URL,abstract"
                    )
                },
                headers={
                    "User-Agent": (
                        f"JonobBot/1.0 (mailto:{CONTACT_EMAIL})"
                    )
                },
                timeout=REQUEST_TIMEOUT
            )

            response.raise_for_status()

            items = response.json().get(
                "message", {}
            ).get("items", [])

            for item in items:

                title_list = item.get("title", [])

                if not title_list:
                    continue

                title = clean_text(title_list[0])
                abstract = clean_text(item.get("abstract", ""))

                if not is_relevant(title, abstract, category):
                    continue

                doi = item.get("DOI", "")

                url = (
                    "https://doi.org/" + doi
                    if doi
                    else item.get("URL", "")
                )

                authors = []

                for author in item.get("author", [])[:5]:
                    name = (
                        author.get("given", "") + " " +
                        author.get("family", "")
                    ).strip()

                    if name:
                        authors.append(name)

                published = item.get("published", {}).get(
                    "date-parts", [[]]
                )

                date = ""

                if published and published[0]:
                    date = "-".join(
                        str(value) for value in published[0]
                    )

                journal_list = item.get("container-title", [])
                journal = (
                    journal_list[0]
                    if journal_list
                    else "Crossref"
                )

                results.append({
                    "type": "paper",
                    "category": category,
                    "title": title,
                    "description": abstract,
                    "url": url,
                    "source": "Crossref",
                    "date": date,
                    "image": "",
                    "video": "",
                    "authors": ", ".join(authors),
                    "journal": journal,
                    "id": make_id(url, title)
                })

        except Exception as error:
            logging.warning("Crossref error: %s", error)

    return results


# =====================================================
# دریافت مقالات PubMed
# مناسب‌تر برای پژوهش‌های زیست‌پزشکی و پزشکی
# =====================================================

def fetch_pubmed():

    results = []

    queries = {
        "هوش مصنوعی": "artificial intelligence",
        "مهندسی کامپیوتر": "computer science",
        "برق": "electrical engineering",
        "رباتیک": "robotics"
    }

    for category, query in queries.items():

        try:
            search_response = SESSION.get(
                "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
                params={
                    "db": "pubmed",
                    "term": query,
                    "retmax": 5,
                    "sort": "date",
                    "retmode": "json"
                },
                timeout=REQUEST_TIMEOUT
            )

            search_response.raise_for_status()

            ids = search_response.json().get(
                "esearchresult", {}
            ).get("idlist", [])

            if not ids:
                continue

            summary_response = SESSION.get(
                "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
                params={
                    "db": "pubmed",
                    "id": ",".join(ids),
                    "retmode": "json"
                },
                timeout=REQUEST_TIMEOUT
            )

            summary_response.raise_for_status()

            data = summary_response.json().get("result", {})

            for article_id in ids:

                item = data.get(article_id, {})

                title = clean_text(item.get("title", ""))

                if not title:
                    continue

                url = (
                    "https://pubmed.ncbi.nlm.nih.gov/"
                    + article_id
                    + "/"
                )

                authors = [
                    author.get("name", "")
                    for author in item.get("authors", [])[:5]
                ]

                results.append({
                    "type": "paper",
                    "category": category,
                    "title": title,
                    "description": "",
                    "url": url,
                    "source": "PubMed",
                    "date": item.get("pubdate", ""),
                    "image": "",
                    "video": "",
                    "authors": ", ".join(authors),
                    "journal": item.get("fulljournalname", "PubMed"),
                    "id": make_id(url, title)
                })

        except Exception as error:
            logging.warning("PubMed error: %s", error)

    return results


# =====================================================
# دریافت مقالات Semantic Scholar
# در صورت داشتن API Key
# =====================================================

def fetch_semantic_scholar():

    results = []

    if not SEMANTIC_SCHOLAR_API_KEY:
        logging.info(
            "Semantic Scholar skipped: API key not configured."
        )
        return results

    for category, keywords in CATEGORIES.items():

        try:
            response = SESSION.get(
                "https://api.semanticscholar.org/graph/v1/paper/search",
                params={
                    "query": keywords[0],
                    "limit": 5,
                    "fields": (
                        "title,abstract,year,authors,"
                        "url,venue,publicationDate"
                    )
                },
                headers={
                    "x-api-key": SEMANTIC_SCHOLAR_API_KEY
                },
                timeout=REQUEST_TIMEOUT
            )

            response.raise_for_status()

            for item in response.json().get("data", []):

                title = clean_text(item.get("title", ""))
                abstract = clean_text(item.get("abstract", ""))

                if not title:
                    continue

                if not is_relevant(title, abstract, category):
                    continue

                authors = [
                    author.get("name", "")
                    for author in item.get("authors", [])[:5]
                ]

                url = item.get("url", "")

                results.append({
                    "type": "paper",
                    "category": category,
                    "title": title,
                    "description": abstract,
                    "url": url,
                    "source": "Semantic Scholar",
                    "date": item.get("publicationDate", "")
                            or str(item.get("year", "")),
                    "image": "",
                    "video": "",
                    "authors": ", ".join(authors),
                    "journal": item.get("venue", "Semantic Scholar"),
                    "id": make_id(url, title)
                })

        except Exception as error:
            logging.warning(
                "Semantic Scholar error: %s",
                error
            )

    return results


# =====================================================
# استخراج تصویر و ویدئو از صفحه مطلب
# =====================================================

def extract_page_media(url):

    if not url:
        return "", ""

    try:
        response = SESSION.get(
            url,
            timeout=REQUEST_TIMEOUT
        )

        response.raise_for_status()

        soup = BeautifulSoup(
            response.text,
            "html.parser"
        )

        image_url = ""
        video_url = ""

        image_meta_names = [
            "og:image",
            "og:image:url",
            "twitter:image"
        ]

        for name in image_meta_names:

            tag = soup.find(
                "meta",
                attrs={"property": name}
            )

            if not tag:
                tag = soup.find(
                    "meta",
                    attrs={"name": name}
                )

            if tag and tag.get("content"):
                candidate = tag["content"]

                if valid_media_url(candidate):
                    image_url = candidate
                    break

        if not image_url:

            image = soup.find("article")

            if image:
                image = image.find("img")

            if not image:
                image = soup.find("img")

            if image:
                candidate = (
                    image.get("src")
                    or image.get("data-src")
                    or ""
                )

                if valid_media_url(candidate):
                    image_url = candidate

        video_tag = soup.find("video")

        if video_tag:

            source = video_tag.find("source")

            if source:
                video_url = source.get("src", "")

            if not video_url:
                video_url = video_tag.get("src", "")

        if video_url:
            video_url = urljoin(url, video_url)

        return image_url, video_url

    except Exception as error:
        logging.warning("Page media extraction failed: %s", error)

    return "", ""


# =====================================================
# دانلود و بررسی تصویر
# =====================================================

def download_image(url):

    if not valid_media_url(url):
        return None

    try:
        response = SESSION.get(
            url,
            timeout=REQUEST_TIMEOUT,
            stream=True
        )

        response.raise_for_status()

        content_type = response.headers.get(
            "Content-Type", ""
        ).lower()

        if not content_type.startswith("image/"):
            return None

        data = bytearray()

        for chunk in response.iter_content(8192):

            if not chunk:
                continue

            data.extend(chunk)

            if len(data) > MAX_IMAGE_SIZE:
                return None

        image = Image.open(BytesIO(data))
        image.verify()

        image = Image.open(BytesIO(data)).convert("RGB")

        width, height = image.size

        if width < 300 or height < 180:
            return None

        ratio = width / height

        if ratio < 0.5 or ratio > 2.5:
            return None

        output = BytesIO()

        image.save(
            output,
            format="JPEG",
            quality=85
        )

        output.seek(0)

        return output

    except Exception as error:
        logging.warning("Image download failed: %s", error)

    return None


# =====================================================
# دانلود ویدئوی مستقیم
# =====================================================

def download_video(url):

    if not url or not valid_media_url(url):
        return None

    try:
        response = SESSION.get(
            url,
            timeout=REQUEST_TIMEOUT,
            stream=True
        )

        response.raise_for_status()

        content_type = response.headers.get(
            "Content-Type", ""
        ).lower()

        if not content_type.startswith("video/"):
            return None

        data = BytesIO()

        for chunk in response.iter_content(1024 * 64):

            if not chunk:
                continue

            data.write(chunk)

            if data.tell() > MAX_VIDEO_SIZE:
                return None

        data.seek(0)

        return data

    except Exception as error:
        logging.warning("Video download failed: %s", error)

    return None


# =====================================================
# ساخت پیام خبر
# =====================================================

def build_news_message(item):

    title = shorten(
        translate_to_persian(item["title"]),
        150
    )

    description = shorten(
        translate_to_persian(item.get("description", "")),
        230
    )

    category = html.escape(item["category"])
    source = html.escape(item["source"])
    date = html.escape(item.get("date", ""))

    message = (
        "📰 <b>خبر فناوری و مهندسی</b>\n"
        "━━━━━━━━━━━━━━\n"
        f"📌 <b>{html.escape(title)}</b>\n\n"
    )

    if description:
        message += (
            f"📝 {html.escape(description)}\n\n"
        )

    message += (
        f"🏷 <b>حوزه:</b> {category}\n"
        f"📰 <b>منبع:</b> {source}\n"
        f"📅 <b>تاریخ:</b> {date}\n\n"
        f"🔗 <a href=\"{html.escape(item['url'], quote=True)}\">"
        "مشاهده خبر اصلی</a>\n"
        "━━━━━━━━━━━━━━\n"
        "🌐 <b>جنوب | اخبار علم و فناوری</b>"
    )

    return message


# =====================================================
# ساخت پیام مقاله
# =====================================================

def build_paper_message(item):

    title = shorten(
        translate_to_persian(item["title"]),
        150
    )

    description = shorten(
        translate_to_persian(item.get("description", "")),
        230
    )

    category = html.escape(item["category"])
    source = html.escape(item["source"])
    date = html.escape(item.get("date", ""))

    authors = shorten(
        item.get("authors", ""),
        100
    )

    journal = shorten(
        item.get("journal", ""),
        70
    )

    message = (
        "📚 <b>مقاله علمی و پژوهشی</b>\n"
        "━━━━━━━━━━━━━━\n"
        f"📌 <b>{html.escape(title)}</b>\n\n"
    )

    if description:
        message += (
            f"📝 <b>چکیده:</b>\n"
            f"{html.escape(description)}\n\n"
        )

    if authors:
        message += (
            f"👥 <b>نویسندگان:</b> "
            f"{html.escape(authors)}\n"
        )

    message += (
        f"🏛 <b>نشریه/پایگاه:</b> "
        f"{html.escape(journal)}\n"
        f"🏷 <b>حوزه:</b> {category}\n"
        f"🔎 <b>نمایه/منبع:</b> {source}\n"
        f"📅 <b>تاریخ:</b> {date}\n\n"
        f"🔗 <a href=\"{html.escape(item['url'], quote=True)}\">"
        "مشاهده مقاله</a>\n"
        "━━━━━━━━━━━━━━\n"
        "🌐 <b>جنوب | پژوهش و فناوری</b>"
    )

    return message


# =====================================================
# ارسال به تلگرام
# =====================================================

def telegram_request(method, data=None, files=None):

    url = (
        f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    )

    response = requests.post(
        url,
        data=data,
        files=files,
        timeout=60
    )

    try:
        result = response.json()
    except Exception:
        result = {}

    if not response.ok or not result.get("ok"):
        raise RuntimeError(
            f"Telegram API error: {result}"
        )

    return result


def send_text(message):

    telegram_request(
        "sendMessage",
        data={
            "chat_id": CHANNEL_ID,
            "text": message[:4000],
            "parse_mode": "HTML",
            "disable_web_page_preview": True
        }
    )


def send_photo(photo, caption):

    telegram_request(
        "sendPhoto",
        data={
            "chat_id": CHANNEL_ID,
            "caption": caption[:1000],
            "parse_mode": "HTML"
        },
        files={
            "photo": ("jonob.jpg", photo, "image/jpeg")
        }
    )


def send_video(video, caption):

    telegram_request(
        "sendVideo",
        data={
            "chat_id": CHANNEL_ID,
            "caption": caption[:1000],
            "parse_mode": "HTML",
            "supports_streaming": True
        },
        files={
            "video": ("jonob.mp4", video, "video/mp4")
        }
    )


# =====================================================
# انتشار یک مطلب
# =====================================================

def publish_item(item):

    if item["type"] == "news":
        message = build_news_message(item)
    else:
        message = build_paper_message(item)

    image_url = item.get("image", "")
    video_url = item.get("video", "")

    # اگر RSS تصویر نداشت، صفحه اصلی مطلب بررسی می‌شود.
    if not image_url and not video_url:
        page_image, page_video = extract_page_media(
            item.get("url", "")
        )

        image_url = page_image
        video_url = page_video

    # اولویت با تصویر مرتبط است.
    if image_url:

        photo = download_image(image_url)

        if photo:

            try:
                send_photo(photo, message)
                logging.info("Photo post published: %s", item["title"])
                return True

            except Exception as error:
                logging.warning("Photo sending failed: %s", error)

    # اگر تصویر نبود، ویدئوی مستقیم بررسی می‌شود.
    if video_url:

        video = download_video(video_url)

        if video:

            try:
                send_video(video, message)
                logging.info("Video post published: %s", item["title"])
                return True

            except Exception as error:
                logging.warning("Video sending failed: %s", error)

    # اگر رسانه قابل استفاده نبود، فقط متن ارسال می‌شود.
    try:
        send_text(message)
        logging.info("Text post published: %s", item["title"])
        return True

    except Exception as error:
        logging.error("Text sending failed: %s", error)
        return False


# =====================================================
# حذف مطالب تکراری
# =====================================================

def remove_duplicates(items, published):

    unique = []
    seen = set()

    for item in items:

        item_id = item.get("id")

        if not item_id:
            item_id = make_id(
                item.get("url", ""),
                item.get("title", "")
            )

        if item_id in published or item_id in seen:
            continue

        seen.add(item_id)
        item["id"] = item_id

        unique.append(item)

    return unique


# =====================================================
# محدود کردن تعداد مطالب
# =====================================================

def limit_items(items):

    selected = []

    news_count = {
        category: 0 for category in CATEGORIES
    }

    paper_count = {
        category: 0 for category in CATEGORIES
    }

    # ابتدا اخبار و مقالات را جدا می‌کنیم.
    news = [
        item for item in items
        if item.get("type") == "news"
    ]

    papers = [
        item for item in items
        if item.get("type") == "paper"
    ]

    # انتخاب اخبار
    for item in news:

        category = item["category"]

        if news_count.get(category, 0) >= MAX_NEWS_PER_CATEGORY:
            continue

        selected.append(item)
        news_count[category] += 1

    # انتخاب مقالات
    for item in papers:

        category = item["category"]

        if paper_count.get(category, 0) >= MAX_PAPERS_PER_CATEGORY:
            continue

        selected.append(item)
        paper_count[category] += 1

    return selected[:MAX_POSTS_PER_RUN]


# =====================================================
# اجرای اصلی ربات
# =====================================================

def main():

    if not BOT_TOKEN or not CHANNEL_ID:
        raise RuntimeError(
            "BOT_TOKEN or CHANNEL_ID is missing."
        )

    logging.info("Jonob bot started.")

    published = load_published()

    # مرحله اول: دریافت اخبار
    logging.info("Collecting news...")
    news_items = fetch_news()

    # مرحله دوم: دریافت مقالات
    logging.info("Collecting scientific papers...")

    paper_items = []

    paper_items.extend(fetch_arxiv())
    paper_items.extend(fetch_openalex())
    paper_items.extend(fetch_crossref())
    paper_items.extend(fetch_pubmed())
    paper_items.extend(fetch_semantic_scholar())

    # تفکیک قطعی نوع محتوا
    for item in news_items:
        item["type"] = "news"

    for item in paper_items:
        item["type"] = "paper"

    all_items = news_items + paper_items

    logging.info(
        "Collected %s news and %s papers.",
        len(news_items),
        len(paper_items)
    )

    # حذف تکراری‌ها
    all_items = remove_duplicates(
        all_items,
        published
    )

    # جدیدترین مطالب در اولویت
    all_items.sort(
        key=lambda item: item.get("date", ""),
        reverse=True
    )

    # محدودیت انتشار
    selected = limit_items(all_items)

    logging.info(
        "Selected %s posts for publishing.",
        len(selected)
    )

    successful = 0

    for item in selected:

        try:
            success = publish_item(item)

            if success:
                published.add(item["id"])
                successful += 1

            # فاصله بین ارسال‌ها
            time.sleep(3)

        except Exception as error:
            logging.error(
                "Publishing error: %s",
                error
            )

    save_published(published)

    logging.info(
        "Jonob finished. Published %s posts.",
        successful
    )


if __name__ == "__main__":
    main()
