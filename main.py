import os
import base64
import re
import json
import time
import html
import hashlib
import logging

from urllib.parse import urlparse, urljoin
from datetime import datetime, timezone
from io import BytesIO

import requests
import feedparser

from bs4 import BeautifulSoup
from PIL import Image


# =====================================================
# SOUTH SCIENCE TELEGRAM BOT
# VERSION 7.0 - FULL TEXT
# =====================================================

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHANNEL_ID = os.getenv("CHANNEL_ID")

OPENALEX_API_KEY = os.getenv("OPENALEX_API_KEY")
SEMANTIC_SCHOLAR_API_KEY = os.getenv("SEMANTIC_SCHOLAR_API_KEY")
CORE_API_KEY = os.getenv("CORE_API_KEY")
IEEE_API_KEY = os.getenv("IEEE_API_KEY")
SPRINGER_API_KEY = os.getenv("SPRINGER_API_KEY")
ELSEVIER_API_KEY = os.getenv("ELSEVIER_API_KEY")
WOS_API_KEY = os.getenv("WOS_API_KEY")

CONTACT_EMAIL = os.getenv(
    "CONTACT_EMAIL",
    "jonob@example.com"
)

PUBLISHED_FILE = "published.json"

MAX_POSTS_PER_RUN = 7
MAX_UNIVERSITY_PER_RUN = 5
MAX_NEWS_PER_RUN = 0
MAX_PAPERS_PER_RUN = 2

UNIVERSITY_MAX_AGE_DAYS = 60
UNIVERSITY_CATEGORY = "دانشگاه و پژوهش"

MAX_NEWS_PER_CATEGORY = 2
MAX_PAPERS_PER_CATEGORY = 2

REQUEST_TIMEOUT = 30

MAX_IMAGE_SIZE = 8 * 1024 * 1024
MAX_PDF_SIZE = 45 * 1024 * 1024

# Full text processing
MAX_TRANSLATE_CHARS = 100000
MAX_TELEGRAM_MESSAGE = 3900
MAX_ARTICLE_IMAGES = 8

FULL_TEXT_MODE = True
PRESERVE_IMAGES = True
PRESERVE_TABLES = True
PRESERVE_CAPTIONS = True

# Only domains with explicit republication permission.
PERMITTED_DOMAINS = [
    "news.mit.edu",
    "ox.ac.uk",
    "news.harvard.edu",
    "news.stanford.edu",
    "cam.ac.uk",
    "caltech.edu",
    "imperial.ac.uk",
    "ethz.ch",
    "princeton.edu",
    "news.berkeley.edu",
    "tsinghua.edu.cn",
    "news.nus.edu.sg",
    "spectrum.ieee.org",
    "sciencedaily.com",
    "techxplore.com",
    "nasa.gov",
    "arxiv.org",
    "openalex.org",
    "crossref.org",
    "pubmed.ncbi.nlm.nih.gov",
    "europepmc.org",
    "doaj.org",
    "semanticscholar.org",
    "core.ac.uk",
    "ieeexplore.ieee.org",
    "springer.com"
]

REDISTRIBUTABLE_LICENSES = {
    "cc-by",
    "cc-by-sa",
    "cc0",
    "public-domain"
}

HEADERS = {
    "User-Agent": (
        "SouthScienceBot/7.0 "
        "(science and university news aggregator)"
    )
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

SESSION = requests.Session()
SESSION.headers.update(HEADERS)


# =====================================================
# CATEGORIES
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
        "signal processing",
        "microelectronics",
        "electrical power",
        "smart grid",
        "electric vehicle"
    ],

    "مهندسی کامپیوتر": [
        "computer engineering",
        "computer science",
        "software engineering",
        "computer architecture",
        "cybersecurity",
        "computer networks",
        "operating systems",
        "distributed systems",
        "database",
        "cloud computing",
        "quantum computing"
    ],

    "هوش مصنوعی": [
        "artificial intelligence",
        "machine learning",
        "deep learning",
        "neural network",
        "large language model",
        "generative ai",
        "computer vision",
        "natural language processing",
        "reinforcement learning",
        "foundation model"
    ],

    "رباتیک": [
        "robotics",
        "robot",
        "autonomous systems",
        "drone",
        "unmanned aerial vehicle",
        "humanoid robot",
        "robotic systems",
        "motion planning",
        "robot manipulation",
        "autonomous vehicle"
    ]
}


# =====================================================
# NEWS SOURCES
# =====================================================

NEWS_FEEDS = [
    (
        "IEEE Spectrum",
        "https://spectrum.ieee.org/feeds/feed.rss"
    ),
    (
        "ScienceDaily Electronics",
        "https://www.sciencedaily.com/rss/matter_energy/electronics.xml"
    ),
    (
        "TechXplore Energy",
        "https://techxplore.com/rss-feed/energy-green-tech/"
    ),
    (
        "TechXplore Computer Science",
        "https://techxplore.com/rss-feed/computer-sciences/"
    ),
    (
        "TechXplore AI",
        "https://techxplore.com/rss-feed/artificial-intelligence/"
    ),
    (
        "TechXplore Robotics",
        "https://techxplore.com/rss-feed/robotics-news/"
    ),
    (
        "NASA News",
        "https://www.nasa.gov/news-release/feed/"
    ),
    (
        "ScienceDaily AI",
        "https://www.sciencedaily.com/rss/computers_math/artificial_intelligence.xml"
    ),
    (
        "ScienceDaily Robotics",
        "https://www.sciencedaily.com/rss/computers_math/robotics.xml"
    )
]


# =====================================================
# TOP UNIVERSITIES
# =====================================================

UNIVERSITIES = [
    (
        "MIT",
        "news.mit.edu",
        [
            "https://news.mit.edu/rss/topic/mit",
            "https://news.mit.edu/rss/topic/artificial-intelligence2",
            "https://news.mit.edu/rss/topic/computers"
        ]
    ),
    (
        "University of Oxford",
        "ox.ac.uk",
        [
            "https://www.ox.ac.uk/news/rss.xml"
        ]
    ),
    (
        "Harvard",
        "news.harvard.edu",
        [
            "https://news.harvard.edu/gazette/feed/"
        ]
    ),
    (
        "Stanford",
        "news.stanford.edu",
        [
            "https://news.stanford.edu/feed/"
        ]
    ),
    (
        "University of Cambridge",
        "cam.ac.uk",
        [
            "https://www.cam.ac.uk/news/rss.xml"
        ]
    ),
    (
        "Caltech",
        "caltech.edu",
        [
            "https://www.caltech.edu/about/news/rss"
        ]
    ),
    (
        "Imperial College London",
        "imperial.ac.uk",
        []
    ),
    (
        "ETH Zurich",
        "ethz.ch",
        [
            "https://ethz.ch/en/news-and-events/eth-news/news.rss.xml"
        ]
    ),
    (
        "Princeton",
        "princeton.edu",
        []
    ),
    (
        "UC Berkeley",
        "news.berkeley.edu",
        [
            "https://news.berkeley.edu/feed/"
        ]
    ),
    (
        "Tsinghua University",
        "tsinghua.edu.cn",
        []
    ),
    (
        "National University of Singapore",
        "news.nus.edu.sg",
        []
    )
]


# =====================================================
# ARXIV CATEGORIES
# =====================================================

ARXIV_QUERIES = {
    "برق": [
        "cat:eess.SY",
        "cat:eess.SP",
        "cat:eess.IV",
        "cat:eess.PS",
        "cat:eess.AS"
    ],

    "مهندسی کامپیوتر": [
        "cat:cs.CE",
        "cat:cs.DC",
        "cat:cs.NI",
        "cat:cs.OS",
        "cat:cs.CR"
    ],

    "هوش مصنوعی": [
        "cat:cs.AI",
        "cat:cs.LG",
        "cat:cs.CV",
        "cat:cs.CL",
        "cat:cs.NE"
    ],

    "رباتیک": [
        "cat:cs.RO"
    ]
}


# =====================================================
# GENERAL HELPERS
# =====================================================

def clean_text(value):
    if not value:
        return ""

    soup = BeautifulSoup(str(value), "html.parser")

    text = soup.get_text(" ", strip=True)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text)

    return text.strip()


def shorten(value, limit=230):
    value = clean_text(value)

    if len(value) <= limit:
        return value

    return value[:limit].rsplit(" ", 1)[0] + "..."


def make_id(url, title):
    value = url or title

    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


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


def is_relevant(title, description, category):
    text = (
        clean_text(title) + " " +
        clean_text(description)
    ).lower()

    return any(
        keyword.lower() in text
        for keyword in CATEGORIES.get(category, [])
    )


def detect_category(title, description):
    text = (
        clean_text(title) + " " +
        clean_text(description)
    ).lower()

    scores = {}

    for category, keywords in CATEGORIES.items():
        scores[category] = sum(
            1 for keyword in keywords
            if keyword.lower() in text
        )

    best = max(scores, key=scores.get)

    if scores[best] == 0:
        return None

    return best


def safe_get(url, params=None, headers=None, timeout=None):
    try:
        response = SESSION.get(
            url,
            params=params,
            headers=headers,
            timeout=timeout or REQUEST_TIMEOUT
        )

        response.raise_for_status()

        return response

    except Exception as error:
        logging.warning(
            "GET failed %s: %s",
            url,
            error
        )

        return None


def load_published():
    if not os.path.exists(PUBLISHED_FILE):
        return {}

    try:
        with open(
            PUBLISHED_FILE,
            "r",
            encoding="utf-8"
        ) as file:
            return dict.fromkeys(json.load(file))

    except Exception:
        return {}


def save_published(published):
    try:
        with open(
            PUBLISHED_FILE,
            "w",
            encoding="utf-8"
        ) as file:
            json.dump(
                list(published)[-10000:],
                file,
                ensure_ascii=False,
                indent=2
            )

    except Exception as error:
        logging.error(
            "Saving published file failed: %s",
            error
        )


# =====================================================
# TRANSLATION
# =====================================================

def translate_to_persian(text):
    if not text:
        return ""

    original = clean_text(text)

    if re.search(r"[\u0600-\u06FF]", original):
        return original

    result = try_translation(original)

    if result and result != original:
        return result

    raise RuntimeError(
        "Translation to Persian failed."
    )


def try_translation(text):
    if not text:
        return ""

    text = clean_text(text)

    if re.search(r"[\u0600-\u06FF]", text):
        return text

    # Google Translate has request-length limitations.
    text = text[:450]

    try:
        response = SESSION.get(
            "https://translate.googleapis.com/translate_a/single",
            params={
                "client": "gtx",
                "sl": "auto",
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

        if translated.strip():
            return translated.strip()

    except Exception as error:
        logging.warning(
            "Google translation failed: %s",
            error
        )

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
        ):
            return translated.strip()

    except Exception as error:
        logging.warning(
            "MyMemory translation failed: %s",
            error
        )

    return ""
    # =====================================================
# MEDIA EXTRACTION
# =====================================================

def valid_media_url(url):
    if not url:
        return False

    lowered = url.lower()

    blocked = [
        "logo", "favicon", "avatar", "icon",
        "banner", "tracking", "pixel",
        "placeholder", "advertisement"
    ]

    if any(word in lowered for word in blocked):
        return False

    return lowered.startswith(("http://", "https://"))


def get_rss_image(entry):
    try:
        for key in ("media_content", "media_thumbnail"):
            for item in entry.get(key, []):
                candidate = item.get("url", "")

                if valid_media_url(candidate):
                    return candidate

        for item in entry.get("links", []):
            if item.get("type", "").startswith("image/"):
                candidate = item.get("href", "")

                if valid_media_url(candidate):
                    return candidate

        soup = BeautifulSoup(
            entry.get("summary", ""),
            "html.parser"
        )

        image = soup.find("img")

        if image:
            candidate = image.get("src", "")

            if valid_media_url(candidate):
                return candidate

    except Exception:
        pass

    return ""


def extract_page_image(url):
    if not url:
        return ""

    response = safe_get(url)

    if not response:
        return ""

    try:
        soup = BeautifulSoup(response.text, "html.parser")

        for name in ("og:image", "twitter:image"):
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
                candidate = urljoin(url, tag["content"])

                if valid_media_url(candidate):
                    return candidate

        article = soup.find("article")
        image = article.find("img") if article else None

        if not image:
            image = soup.find("img")

        if image:
            candidate = (
                image.get("src")
                or image.get("data-src")
                or ""
            )

            candidate = urljoin(url, candidate)

            if valid_media_url(candidate):
                return candidate

    except Exception as error:
        logging.warning(
            "Image extraction failed: %s",
            error
        )

    return ""


def extract_article_images(url, limit=MAX_ARTICLE_IMAGES):
    response = safe_get(url)

    if not response:
        return []

    images = []

    try:
        soup = BeautifulSoup(response.text, "html.parser")

        article = (
            soup.find("article")
            or soup.find("main")
            or soup.body
        )

        if not article:
            return []

        for image in article.find_all("img"):
            src = (
                image.get("data-src")
                or image.get("data-original")
                or image.get("src")
                or ""
            )

            src = urljoin(response.url, src)

            if not valid_media_url(src):
                continue

            if src in [item["url"] for item in images]:
                continue

            caption = ""

            parent = image.find_parent("figure")

            if parent:
                caption_tag = parent.find("figcaption")

                if caption_tag:
                    caption = clean_text(
                        caption_tag.get_text(" ", strip=True)
                    )

            alt = clean_text(image.get("alt", ""))

            images.append({
                "url": src,
                "caption": caption or alt
            })

            if len(images) >= limit:
                break

    except Exception as error:
        logging.warning(
            "Article image extraction failed: %s",
            error
        )

    return images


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

        image = Image.open(
            BytesIO(data)
        ).convert("RGB")

        width, height = image.size

        if width < 300 or height < 180:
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
        logging.warning(
            "Image download failed: %s",
            error
        )

    return None


# =====================================================
# NEWS FROM RSS SOURCES
# =====================================================

def fetch_news():
    results = []

    for source_name, feed_url in NEWS_FEEDS:
        logging.info(
            "Reading news source: %s",
            source_name
        )

        response = safe_get(feed_url)

        if not response:
            continue

        try:
            feed = feedparser.parse(response.content)

            for entry in feed.entries[:20]:
                title = clean_text(
                    entry.get("title", "")
                )

                description = clean_text(
                    entry.get("summary", "")
                )

                link = entry.get("link", "")

                if not title or not link:
                    continue

                category = detect_category(
                    title,
                    description
                )

                if not category:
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
                    "id": make_id(link, title)
                })

        except Exception as error:
            logging.warning(
                "RSS source error %s: %s",
                source_name,
                error
            )

    return results


# =====================================================
# UNIVERSITY NEWS
# =====================================================

def is_recent(entry):
    parsed = (
        entry.get("published_parsed")
        or entry.get("updated_parsed")
    )

    if not parsed:
        return False

    published_at = datetime(
        *parsed[:6],
        tzinfo=timezone.utc
    )

    age = datetime.now(timezone.utc) - published_at

    return age.days <= UNIVERSITY_MAX_AGE_DAYS


def read_entries(url, params=None):
    response = safe_get(
        url,
        params=params
    )

    if not response:
        return []

    return feedparser.parse(
        response.content
    ).entries[:50]


def fetch_university_news():
    results = []

    for name, domain, feeds in UNIVERSITIES:
        entries = []

        for feed_url in feeds:
            entries.extend(
                read_entries(feed_url)
            )

        from_google = not entries

        if from_google:
            entries = read_entries(
                "https://news.google.com/rss/search",
                params={
                    "q": (
                        f"site:{domain} "
                        f"when:{UNIVERSITY_MAX_AGE_DAYS}d"
                    ),
                    "hl": "en-US",
                    "gl": "US",
                    "ceid": "US:en"
                }
            )

        count = 0

        for entry in entries:
            title = clean_text(
                entry.get("title", "")
            )

            link = entry.get("link", "")

            description = clean_text(
                entry.get("summary", "")
            )

            if from_google:
                title = title.rsplit(" - ", 1)[0]
                description = ""

            if not title or not link or not is_recent(entry):
                continue

            results.append({
                "type": "university",
                "category": (
                    detect_category(title, description)
                    or UNIVERSITY_CATEGORY
                ),
                "title": title,
                "description": description,
                "url": link,
                "source": name,
                "date": get_date(entry),
                "image": (
                    ""
                    if from_google
                    else get_rss_image(entry)
                ),
                "skip_page_image": from_google,
                "id": make_id(link, title)
            })

            count += 1

        logging.info(
            "%s: %s recent items (%s)",
            name,
            count,
            "Google News" if from_google else "direct feed"
        )

    return results


# =====================================================
# ARXIV
# =====================================================

def fetch_arxiv():
    results = []

    for category, queries in ARXIV_QUERIES.items():
        for query in queries:
            response = safe_get(
                "https://export.arxiv.org/api/query",
                params={
                    "search_query": query,
                    "start": 0,
                    "max_results": 100,
                    "sortBy": "submittedDate",
                    "sortOrder": "descending"
                }
            )

            if not response:
                continue

            feed = feedparser.parse(response.content)

            time.sleep(3)

            for entry in feed.entries:
                title = clean_text(
                    entry.get("title", "")
                )

                abstract = clean_text(
                    entry.get("summary", "")
                )

                link = entry.get("link", "")

                if not title or not link:
                    continue

                results.append({
                    "type": "paper",
                    "category": category,
                    "title": title,
                    "description": abstract,
                    "url": link,
                    "source": "arXiv",
                    "date": get_date(entry),
                    "authors": ", ".join(
                        author.get("name", "")
                        for author in entry.get("authors", [])[:5]
                    ),
                    "journal": "arXiv",
                    "image": "",
                    "id": make_id(link, title)
                })

    return results
    # =====================================================
# OPENALEX
# =====================================================

def reconstruct_abstract(index):
    if not index:
        return ""

    words = []

    for word, positions in index.items():
        for position in positions:
            words.append((position, word))

    words.sort(key=lambda x: x[0])

    return " ".join(
        word for _, word in words
    )


def fetch_openalex():
    results = []

    for category, keywords in CATEGORIES.items():
        for keyword in keywords[:4]:
            response = safe_get(
                "https://api.openalex.org/works",
                params={
                    "search": keyword,
                    "filter": "is_oa:true",
                    "per-page": 20,
                    "sort": "publication_date:desc",
                    "mailto": CONTACT_EMAIL,
                    "api_key": OPENALEX_API_KEY or ""
                }
            )

            if not response:
                continue

            try:
                data = response.json()

                for work in data.get("results", []):
                    title = clean_text(
                        work.get("title", "")
                    )

                    if not title:
                        continue

                    authors = []

                    for author in work.get(
                        "authorships", []
                    )[:10]:
                        name = (
                            author.get("author", {})
                            .get("display_name", "")
                        )

                        if name:
                            authors.append(name)

                    abstract = reconstruct_abstract(
                        work.get("abstract_inverted_index")
                    )

                    location = (
                        work.get("best_oa_location")
                        or {}
                    )

                    pdf_url = location.get("pdf_url") or ""

                    primary = (
                        work.get("primary_location")
                        or {}
                    )

                    source = (
                        primary.get("source")
                        or {}
                    )

                    journal = source.get(
                        "display_name",
                        "OpenAlex"
                    )

                    url = (
                        work.get("doi")
                        or work.get("id")
                        or ""
                    )

                    if url.startswith("https://doi.org/"):
                        pass
                    elif url.startswith("http"):
                        pass
                    else:
                        continue

                    results.append({
                        "type": "paper",
                        "category": category,
                        "title": title,
                        "description": abstract,
                        "url": url,
                        "pdf_url": pdf_url,
                        "source": "OpenAlex",
                        "date": (
                            work.get("publication_date")
                            or ""
                        ),
                        "authors": ", ".join(authors),
                        "journal": journal,
                        "license": "",
                        "image": "",
                        "id": make_id(url, title)
                    })

            except Exception as error:
                logging.warning(
                    "OpenAlex parsing failed: %s",
                    error
                )

            time.sleep(1)

    return results


# =====================================================
# CROSSREF
# =====================================================

def fetch_crossref():
    results = []

    for category, keywords in CATEGORIES.items():
        for keyword in keywords[:3]:
            response = safe_get(
                "https://api.crossref.org/works",
                params={
                    "query": keyword,
                    "rows": 15,
                    "sort": "published",
                    "order": "desc",
                    "mailto": CONTACT_EMAIL
                }
            )

            if not response:
                continue

            try:
                items = response.json().get(
                    "message", {}
                ).get("items", [])

                for work in items:
                    title_list = work.get("title", [])

                    if not title_list:
                        continue

                    title = clean_text(title_list[0])

                    doi = work.get("DOI", "")

                    if not doi:
                        continue

                    url = (
                        "https://doi.org/"
                        + doi
                    )

                    authors = []

                    for author in work.get(
                        "author", []
                    )[:10]:
                        full_name = " ".join(
                            part for part in [
                                author.get("given", ""),
                                author.get("family", "")
                            ] if part
                        )

                        if full_name:
                            authors.append(full_name)

                    date_parts = (
                        work.get("published", {})
                        .get("date-parts", [[]])[0]
                    )

                    date = (
                        "-".join(
                            str(x) for x in date_parts
                        )
                        if date_parts else ""
                    )

                    journal = ""

                    container = work.get(
                        "container-title", []
                    )

                    if container:
                        journal = container[0]

                    results.append({
                        "type": "paper",
                        "category": category,
                        "title": title,
                        "description": clean_text(
                            work.get("abstract", "")
                        ),
                        "url": url,
                        "source": "Crossref",
                        "date": date,
                        "authors": ", ".join(authors),
                        "journal": journal,
                        "license": "",
                        "image": "",
                        "id": make_id(url, title)
                    })

            except Exception as error:
                logging.warning(
                    "Crossref failed: %s",
                    error
                )

            time.sleep(1)

    return results


# =====================================================
# PUBMED
# =====================================================

def fetch_pubmed():
    results = []

    for category, keywords in CATEGORIES.items():
        for keyword in keywords[:3]:
            search = safe_get(
                "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
                params={
                    "db": "pubmed",
                    "term": keyword,
                    "retmax": 15,
                    "sort": "date",
                    "retmode": "json"
                }
            )

            if not search:
                continue

            try:
                ids = search.json().get(
                    "esearchresult", {}
                ).get("idlist", [])

                if not ids:
                    continue

                details = safe_get(
                    "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
                    params={
                        "db": "pubmed",
                        "id": ",".join(ids),
                        "retmode": "json"
                    }
                )

                if not details:
                    continue

                data = details.json().get(
                    "result", {}
                )

                for paper_id in ids:
                    paper = data.get(paper_id, {})

                    title = clean_text(
                        paper.get("title", "")
                    )

                    if not title:
                        continue

                    authors = ", ".join(
                        author.get("name", "")
                        for author in paper.get(
                            "authors", []
                        )[:10]
                    )

                    journal = paper.get(
                        "fulljournalname", ""
                    )

                    date = paper.get(
                        "pubdate", ""
                    )

                    url = (
                        "https://pubmed.ncbi.nlm.nih.gov/"
                        + paper_id
                        + "/"
                    )

                    results.append({
                        "type": "paper",
                        "category": category,
                        "title": title,
                        "description": "",
                        "url": url,
                        "source": "PubMed",
                        "date": date,
                        "authors": authors,
                        "journal": journal,
                        "license": "",
                        "image": "",
                        "id": make_id(url, title)
                    })

            except Exception as error:
                logging.warning(
                    "PubMed failed: %s",
                    error
                )

            time.sleep(1)

    return results


# =====================================================
# EUROPE PMC
# =====================================================

def fetch_europe_pmc():
    results = []

    for category, keywords in CATEGORIES.items():
        for keyword in keywords[:3]:
            response = safe_get(
                "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
                params={
                    "query": keyword + " OPEN_ACCESS:Y",
                    "format": "json",
                    "pageSize": 20,
                    "sort": "FIRST_PDATE_D desc"
                }
            )

            if not response:
                continue

            try:
                papers = response.json().get(
                    "resultList", {}
                ).get("result", [])

                for paper in papers:
                    title = clean_text(
                        paper.get("title", "")
                    )

                    if not title:
                        continue

                    pmcid = paper.get("pmcid", "")
                    pmid = paper.get("pmid", "")

                    if pmcid:
                        url = (
                            "https://europepmc.org/articles/"
                            + pmcid
                        )
                    elif pmid:
                        url = (
                            "https://pubmed.ncbi.nlm.nih.gov/"
                            + pmid
                        )
                    else:
                        continue

                    authors = paper.get(
                        "authorString", ""
                    )

                    journal = paper.get(
                        "journalTitle", ""
                    )

                    results.append({
                        "type": "paper",
                        "category": category,
                        "title": title,
                        "description": clean_text(
                            paper.get("abstractText", "")
                        ),
                        "url": url,
                        "source": "Europe PMC",
                        "date": paper.get(
                            "firstPublicationDate", ""
                        ),
                        "authors": authors,
                        "journal": journal,
                        "license": (
                            "cc-by"
                            if paper.get("isOpenAccess") == "Y"
                            else ""
                        ),
                        "image": "",
                        "id": make_id(url, title)
                    })

            except Exception as error:
                logging.warning(
                    "Europe PMC failed: %s",
                    error
                )

            time.sleep(1)

    return results


# =====================================================
# DOAJ
# =====================================================

def fetch_doaj():
    results = []

    for category, keywords in CATEGORIES.items():
        for keyword in keywords[:3]:
            response = safe_get(
                "https://doaj.org/api/search/articles/" + keyword,
                params={
                    "pageSize": 15,
                    "page": 1
                }
            )

            if not response:
                continue

            try:
                records = response.json().get(
                    "results", []
                )

                for record in records:
                    bib = (
                        record.get("bibjson")
                        or {}
                    )

                    title = clean_text(
                        bib.get("title", "")
                    )

                    if not title:
                        continue

                    identifiers = bib.get(
                        "identifier", []
                    )

                    doi = next(
                        (
                            x.get("id")
                            for x in identifiers
                            if x.get("type") == "doi"
                        ),
                        ""
                    )

                    link = next(
                        (
                            x.get("url")
                            for x in bib.get("link", [])
                            if x.get("type") == "fulltext"
                        ),
                        ""
                    )

                    url = (
                        "https://doi.org/" + doi
                        if doi else link
                    )

                    if not url:
                        continue

                    authors = ", ".join(
                        author.get("name", "")
                        for author in bib.get(
                            "author", []
                        )
                    )

                    journal = (
                        bib.get("journal", {})
                        .get("title", "")
                    )

                    license_info = (
                        bib.get("license", {})
                        .get("type", "")
                    )

                    license_name = ""

                    if "cc-by-sa" in license_info.lower():
                        license_name = "cc-by-sa"
                    elif "cc-by" in license_info.lower():
                        license_name = "cc-by"
                    elif "cc0" in license_info.lower():
                        license_name = "cc0"

                    results.append({
                        "type": "paper",
                        "category": category,
                        "title": title,
                        "description": clean_text(
                            bib.get("abstract", "")
                        ),
                        "url": url,
                        "source": "DOAJ",
                        "date": bib.get("year", ""),
                        "authors": authors,
                        "journal": journal,
                        "license": license_name,
                        "image": "",
                        "id": make_id(url, title)
                    })

            except Exception as error:
                logging.warning(
                    "DOAJ failed: %s",
                    error
                )

            time.sleep(1)

    return results
# =====================================================
# SEMANTIC SCHOLAR
# =====================================================

def fetch_semantic_scholar():
    results = []

    if not SEMANTIC_SCHOLAR_API_KEY:
        logging.info("Semantic Scholar skipped: no API key.")
        return results

    for category, keywords in CATEGORIES.items():
        response = safe_get(
            "https://api.semanticscholar.org/graph/v1/paper/search",
            params={
                "query": keywords[0],
                "limit": 10,
                "fields": (
                    "title,abstract,year,authors,url,"
                    "venue,publicationDate"
                )
            },
            headers={
                "x-api-key": SEMANTIC_SCHOLAR_API_KEY
            }
        )

        if not response:
            continue

        for item in response.json().get("data", []):
            title = clean_text(item.get("title", ""))
            abstract = clean_text(item.get("abstract", ""))

            if not title:
                continue

            url = item.get("url", "")

            authors = ", ".join(
                author.get("name", "")
                for author in item.get("authors", [])[:5]
            )

            results.append({
                "type": "paper",
                "category": category,
                "title": title,
                "description": abstract,
                "url": url,
                "source": "Semantic Scholar",
                "date": (
                    item.get("publicationDate")
                    or str(item.get("year", ""))
                ),
                "authors": authors,
                "journal": item.get("venue", "Semantic Scholar"),
                "image": "",
                "id": make_id(url, title)
            })

    return results


# =====================================================
# CORE
# =====================================================

def fetch_core():
    results = []

    if not CORE_API_KEY:
        logging.info("CORE skipped: no API key.")
        return results

    for category, keywords in CATEGORIES.items():
        response = safe_get(
            "https://api.core.ac.uk/v3/search/works",
            params={
                "q": keywords[0],
                "limit": 10
            },
            headers={
                "Authorization": f"Bearer {CORE_API_KEY}"
            }
        )

        if not response:
            continue

        for item in response.json().get("results", []):
            title = clean_text(item.get("title", ""))
            abstract = clean_text(item.get("abstract", ""))

            if not title:
                continue

            url = (
                item.get("downloadUrl")
                or item.get("sourceFulltextUrls", [""])[0]
                or item.get("doi", "")
            )

            if not url:
                continue

            authors = ", ".join(
                author.get("name", "")
                for author in item.get("authors", [])[:5]
            )

            results.append({
                "type": "paper",
                "category": category,
                "title": title,
                "description": abstract,
                "url": url,
                "source": "CORE",
                "date": item.get("publishedDate", ""),
                "authors": authors,
                "journal": "CORE",
                "image": "",
                "id": make_id(url, title)
            })

    return results


# =====================================================
# IEEE XPLORE
# =====================================================

def fetch_ieee():
    results = []

    if not IEEE_API_KEY:
        logging.info("IEEE Xplore skipped: no API key.")
        return results

    for category, keywords in CATEGORIES.items():
        response = safe_get(
            "https://ieeexploreapi.ieee.org/api/v1/search/articles",
            params={
                "apikey": IEEE_API_KEY,
                "format": "json",
                "max_records": 10,
                "start_record": 1,
                "sort_order": "desc",
                "sort_field": "publication_year",
                "querytext": keywords[0]
            }
        )

        if not response:
            continue

        for item in response.json().get("articles", []):
            title = clean_text(item.get("title", ""))
            abstract = clean_text(item.get("abstract", ""))

            if not title:
                continue

            url = (
                item.get("html_url")
                or item.get("pdf_url")
                or ""
            )

            if not url:
                continue

            authors = ", ".join(
                author.get("full_name", "")
                for author in item.get("authors", [])[:5]
            )

            results.append({
                "type": "paper",
                "category": category,
                "title": title,
                "description": abstract,
                "url": url,
                "source": "IEEE Xplore",
                "date": str(item.get("publication_year", "")),
                "authors": authors,
                "journal": item.get("publication_title", "IEEE"),
                "image": "",
                "id": make_id(url, title)
            })

    return results


# =====================================================
# SPRINGER NATURE
# =====================================================

def fetch_springer():
    results = []

    if not SPRINGER_API_KEY:
        logging.info("Springer skipped: no API key.")
        return results

    for category, keywords in CATEGORIES.items():
        response = safe_get(
            "https://api.springernature.com/meta/v2/json",
            params={
                "q": keywords[0],
                "p": 10,
                "api_key": SPRINGER_API_KEY
            }
        )

        if not response:
            continue

        for item in response.json().get("records", []):
            title = clean_text(item.get("title", ""))
            abstract = clean_text(item.get("abstract", ""))

            if not title:
                continue

            url = item.get("url", [{}])[0].get("value", "")

            if not url:
                continue

            authors = ", ".join(
                author.get("creator", "")
                for author in item.get("creators", [])[:5]
            )

            results.append({
                "type": "paper",
                "category": category,
                "title": title,
                "description": abstract,
                "url": url,
                "source": "Springer Nature",
                "date": item.get("publicationDate", ""),
                "authors": authors,
                "journal": item.get("publicationName", "Springer"),
                "image": "",
                "id": make_id(url, title)
            })

    return results


# =====================================================
# SCOPUS
# =====================================================

def fetch_scopus():
    results = []

    if not ELSEVIER_API_KEY:
        logging.info("Scopus skipped: no API key.")
        return results

    for category, keywords in CATEGORIES.items():
        response = safe_get(
            "https://api.elsevier.com/content/search/scopus",
            params={
                "query": f'TITLE-ABS-KEY("{keywords[0]}")',
                "count": 10,
                "sort": "coverDate",
                "view": "STANDARD"
            },
            headers={
                "X-ELS-APIKey": ELSEVIER_API_KEY,
                "Accept": "application/json"
            }
        )

        if not response:
            continue

        entries = response.json().get(
            "search-results", {}
        ).get("entry", [])

        for item in entries:
            title = clean_text(item.get("dc:title", ""))
            abstract = clean_text(item.get("dc:description", ""))

            if not title:
                continue

            url = item.get("link", [{}])[0].get("@href", "")

            if not url:
                doi = item.get("prism:doi", "")

                if doi:
                    url = "https://doi.org/" + doi

            if not url:
                continue

            results.append({
                "type": "paper",
                "category": category,
                "title": title,
                "description": abstract,
                "url": url,
                "source": "Scopus",
                "date": item.get("prism:coverDate", ""),
                "authors": item.get("dc:creator", ""),
                "journal": item.get("prism:publicationName", "Scopus"),
                "image": "",
                "id": make_id(url, title)
            })

    return results


# =====================================================
# DUPLICATE REMOVAL
# =====================================================

def title_id(title):
    normalized = re.sub(
        r"\W+",
        "",
        clean_text(title).lower()
    )

    return make_id(
        "",
        "title:" + normalized
    )


def remove_duplicates(items, published):
    unique = []
    seen = set()

    for item in items:
        item_id = item.get("id") or make_id(
            item.get("url", ""),
            item.get("title", "")
        )

        key = title_id(
            item.get("title", "")
        )

        if {item_id, key} & (
            seen | set(published)
        ):
            continue

        if not item.get("url") or not item.get("title"):
            continue

        item["id"] = item_id

        seen.update((item_id, key))

        unique.append(item)

    return unique


# =====================================================
# SELECT POSTS
# =====================================================

IMPORTANT_WORDS = [
    "breakthrough",
    "first",
    "researchers",
    "study",
    "engineer",
    "chip",
    "semiconductor",
    "quantum",
    "robot",
    "artificial intelligence",
    "battery",
    "antenna",
    "circuit",
    "algorithm",
    "scholarship"
]

FLUFF_WORDS = [
    "appointed",
    "appoints",
    "award",
    "honor",
    "ceremony",
    "obituary",
    "remembering",
    "donation",
    "gift",
    "alumni",
    "athletics",
    "dean"
]


def importance(item):
    text = (
        f"{item.get('title', '')} "
        f"{item.get('description', '')}"
    ).lower()

    def has(word):
        return re.search(
            rf"\b{re.escape(word)}",
            text
        ) is not None

    return (
        sum(has(word) for word in IMPORTANT_WORDS)
        - 3 * sum(has(word) for word in FLUFF_WORDS)
    )


def limit_items(items):
    selected = []
    selected_ids = set()
    used_universities = set()

    category_counts = {
        "news": {
            category: 0 for category in CATEGORIES
        },
        "paper": {
            category: 0 for category in CATEGORIES
        }
    }

    def take_universities(target):
        taken = 0

        for allow_repeat in (False, True):
            for item in items:
                if taken >= target:
                    return

                if item.get("type") != "university":
                    continue

                if item["id"] in selected_ids:
                    continue

                if (
                    not allow_repeat
                    and item["source"] in used_universities
                ):
                    continue

                selected.append(item)
                selected_ids.add(item["id"])
                used_universities.add(item["source"])

                taken += 1

    def take(item_type, target):
        taken = 0

        for item in items:
            if taken >= target:
                break

            if item.get("type") != item_type:
                continue

            item_id = item["id"]
            category = item.get("category")

            if item_id in selected_ids:
                continue

            if category not in CATEGORIES:
                continue

            cap = (
                MAX_NEWS_PER_CATEGORY
                if item_type == "news"
                else MAX_PAPERS_PER_CATEGORY
            )

            if category_counts[item_type][category] >= cap:
                continue

            selected.append(item)
            selected_ids.add(item_id)

            category_counts[item_type][category] += 1
            taken += 1

    items = sorted(
        items,
        key=importance,
        reverse=True
    )

    take_universities(MAX_UNIVERSITY_PER_RUN)
    take("news", MAX_NEWS_PER_RUN)
    take("paper", MAX_PAPERS_PER_RUN)

    for item_type in ("news", "paper"):
        remaining = MAX_POSTS_PER_RUN - len(selected)

        if remaining > 0:
            take(item_type, remaining)

    selected = selected[:MAX_POSTS_PER_RUN]

    chosen = {
        item["id"] for item in selected
    }

    backups = [
        item for item in items
        if item["id"] not in chosen
    ]

    return selected + backups[:20]
    PERMITTED_DOMAINS = [
    domain.strip().lower()
    for domain in os.getenv(
        "SOUTH_REPUBLISH_DOMAINS",
        ""
    ).split(",")
    if domain.strip()
]
    # =====================================================
# FULL ARTICLE EXTRACTION
# =====================================================

def is_permitted(url):
    host = (
        urlparse(url).hostname or ""
    ).lower()

    return any(
        host == domain or host.endswith("." + domain)
        for domain in PERMITTED_DOMAINS
    )


def detect_article_license(soup):
    candidates = []

    for name in (
        "citation_license",
        "license",
        "dc.rights",
        "dcterms.rights"
    ):
        tag = soup.find(
            "meta",
            attrs={"name": name}
        )

        if tag and tag.get("content"):
            candidates.append(tag["content"])

    for link in soup.find_all(
        "a",
        rel=lambda value: value and "license" in value
    ):
        candidates.append(
            link.get("href", "")
        )

    for value in candidates:
        value = value.lower()

        if "creativecommons.org/licenses/by-sa/" in value:
            return "cc-by-sa"

        if "creativecommons.org/licenses/by/" in value:
            return "cc-by"

        if "creativecommons.org/publicdomain/zero/" in value:
            return "cc0"

        if "public domain" in value:
            return "public-domain"

    return ""


def article_is_republishable(item, soup=None):
    if is_permitted(item.get("url", "")):
        return True

    if item.get("license") in REDISTRIBUTABLE_LICENSES:
        return True

    if soup:
        license_name = detect_article_license(soup)

        if license_name in REDISTRIBUTABLE_LICENSES:
            item["license"] = license_name
            return True

    return False


def extract_full_article(item):
    """
    Extract full article text and media.
    Does not publish the article unless republication is permitted.
    """

    try:
        from readability import Document

        response = safe_get(item["url"])

        if not response:
            return None

        soup = BeautifulSoup(
            response.text,
            "html.parser"
        )

        if not article_is_republishable(item, soup):
            logging.info(
                "Full text republication not permitted: %s",
                item["url"]
            )
            return None

        article_html = Document(
            response.text
        ).summary(html_partial=True)

        article = BeautifulSoup(
            article_html,
            "html.parser"
        )

        for tag in article.find_all([
            "script",
            "style",
            "noscript",
            "iframe",
            "form",
            "nav",
            "footer",
            "header",
            "button"
        ]):
            tag.decompose()

        blocks = []

        allowed = [
            "h1",
            "h2",
            "h3",
            "h4",
            "p",
            "li",
            "blockquote",
            "figcaption",
            "th",
            "td"
        ]

        for element in article.find_all(allowed):
            if element.find(allowed):
                continue

            text = clean_text(
                element.get_text(" ", strip=True)
            )

            if len(text) < 20:
                continue

            if text not in blocks:
                blocks.append(text)

        images = []

        for image in article.find_all("img"):
            src = (
                image.get("data-src")
                or image.get("data-original")
                or image.get("src")
                or ""
            )

            src = urljoin(response.url, src)

            if not valid_media_url(src):
                continue

            if src in [
                image_item["url"]
                for image_item in images
            ]:
                continue

            figure = image.find_parent("figure")

            caption = ""

            if figure:
                caption_tag = figure.find("figcaption")

                if caption_tag:
                    caption = clean_text(
                        caption_tag.get_text(" ", strip=True)
                    )

            if not caption:
                caption = clean_text(
                    image.get("alt", "")
                )

            images.append({
                "url": src,
                "caption": caption
            })

        if not blocks:
            logging.warning(
                "No full article text found: %s",
                item["url"]
            )
            return None

        full_text = "\n\n".join(blocks)

        if len(full_text) > MAX_TRANSLATE_CHARS:
            logging.warning(
                "Article exceeds translation limit: %s",
                item["url"]
            )
            return None

        return {
            "text": full_text,
            "blocks": blocks,
            "images": images,
            "license": item.get("license", ""),
            "final_url": response.url
        }

    except Exception as error:
        logging.exception(
            "Full article extraction failed: %s",
            error
        )

        return None


# =====================================================
# ARXIV FULL TEXT
# =====================================================

def get_arxiv_html_url(url):
    if "/abs/" in url:
        return url.replace("/abs/", "/html/")

    return url


def extract_arxiv_full_text(item):
    try:
        from readability import Document

        url = get_arxiv_html_url(item["url"])

        response = safe_get(url)

        if not response:
            return None

        soup = BeautifulSoup(
            response.text,
            "html.parser"
        )

        if not article_is_republishable(item, soup):
            logging.info(
                "arXiv license does not permit republication: %s",
                url
            )
            return None

        article = (
            soup.find("article")
            or soup.find("main")
        )

        if not article:
            article_html = Document(
                response.text
            ).summary(html_partial=True)

            article = BeautifulSoup(
                article_html,
                "html.parser"
            )

        blocks = []

        for element in article.find_all([
            "h1",
            "h2",
            "h3",
            "p",
            "li",
            "figcaption"
        ]):
            text = clean_text(
                element.get_text(" ", strip=True)
            )

            if len(text) >= 20:
                blocks.append(text)

        images = []

        for image in article.find_all("img"):
            src = (
                image.get("src")
                or image.get("data-src")
                or ""
            )

            src = urljoin(response.url, src)

            if not valid_media_url(src):
                continue

            images.append({
                "url": src,
                "caption": clean_text(
                    image.get("alt", "")
                )
            })

        full_text = "\n\n".join(blocks)

        if not full_text:
            return None

        if len(full_text) > MAX_TRANSLATE_CHARS:
            return None

        return {
            "text": full_text,
            "blocks": blocks,
            "images": images,
            "license": item.get("license", ""),
            "final_url": response.url
        }

    except Exception as error:
        logging.warning(
            "arXiv extraction failed: %s",
            error
        )

        return None


# =====================================================
# TEXT TRANSLATION
# =====================================================

def split_for_translation(text, size=400):
    text = clean_text(text)

    chunks = []

    while len(text) > size:
        cut = text.rfind(". ", 0, size)

        if cut < size // 2:
            cut = text.rfind(" ", 0, size)

        if cut <= 0:
            cut = size

        chunks.append(
            text[:cut].strip()
        )

        text = text[cut:].strip()

    if text:
        chunks.append(text)

    return chunks


def translate_long(text):
    translated_parts = []

    for chunk in split_for_translation(text):
        translated = translate_to_persian(chunk)

        if not translated:
            raise RuntimeError(
                "A text segment could not be translated."
            )

        translated_parts.append(translated)

        time.sleep(0.3)

    return "\n\n".join(translated_parts)


def translate_article_blocks(blocks):
    translated = []

    total = sum(
        len(block) for block in blocks
    )

    if total > MAX_TRANSLATE_CHARS:
        raise ValueError(
            "Article exceeds configured translation limit."
        )

    for index, block in enumerate(blocks, 1):
        logging.info(
            "Translating article block %s/%s",
            index,
            len(blocks)
        )

        translated.append(
            translate_long(block)
        )

    return translated


# =====================================================
# TELEGRAM MESSAGE SPLITTER
# =====================================================

def split_telegram_text(text, limit=MAX_TELEGRAM_MESSAGE):
    text = str(text or "").strip()

    parts = []

    while len(text) > limit:
        cut = text.rfind(
            "\n",
            0,
            limit
        )

        if cut < limit // 2:
            cut = text.rfind(
                ". ",
                0,
                limit
            )

        if cut < limit // 2:
            cut = text.rfind(
                " ",
                0,
                limit
            )

        if cut <= 0:
            cut = limit

        parts.append(
            text[:cut].strip()
        )

        text = text[cut:].strip()

    if text:
        parts.append(text)

    return parts


# =====================================================
# ARTICLE METADATA
# =====================================================

def build_article_header(item):
    title = translate_to_persian(
        item.get("title", "")
    )

    authors = item.get("authors", "")
    journal = item.get("journal", "")
    category = item.get("category", "")
    source = item.get("source", "")
    date = item.get("date", "")
    url = item.get("url", "")

    parts = [
        "🔬 SOUTH SCIENCE",
        "━━━━━━━━━━━━━━━━━━",
        "📌 " + title,
        ""
    ]

    if authors:
        parts.append(
            "👥 نویسندگان: " + authors
        )

    if journal:
        parts.append(
            "📚 نشریه: " + journal
        )

    if category:
        parts.append(
            "🏷 حوزه: " + category
        )

    if source:
        parts.append(
            "🔎 منبع: " + source
        )

    if date:
        parts.append(
            "📅 تاریخ: " + str(date)
        )

    parts.extend([
        "",
        "🌐 منبع اصلی:",
        url,
        "",
        "━━━━━━━━━━━━━━━━━━",
        "📖 متن کامل ترجمه‌شده"
    ])

    return "\n".join(parts)


# =====================================================
# FULL TEXT MESSAGE BUILDER
# =====================================================

def build_full_text_messages(item, article):
    header = build_article_header(item)

    translated_blocks = translate_article_blocks(
        article["blocks"]
    )

    messages = [header]

    for index, block in enumerate(
        translated_blocks,
        1
    ):
        messages.append(
            f"📄 بخش {index}\n\n{block}"
        )

    messages.append(
        "━━━━━━━━━━━━━━━━━━\n"
        "🌐 SOUTH SCIENCE\n"
        "ترجمه ماشینی؛ برای بررسی جزئیات به منبع اصلی مراجعه کنید."
    )

    final_messages = []

    for message in messages:
        final_messages.extend(
            split_telegram_text(message)
        )

    return final_messages
    # =====================================================
# TELEGRAM API
# =====================================================

def telegram_request(method, data=None, files=None):
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is missing.")

    url = (
        f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    )

    for attempt in range(4):
        try:
            response = requests.post(
                url,
                data=data,
                files=files,
                timeout=60
            )

            result = response.json()

            if response.ok and result.get("ok"):
                return result

            if (
                response.status_code == 429
                and attempt < 3
            ):
                wait = result.get(
                    "parameters", {}
                ).get("retry_after", 10)

                time.sleep(wait + 1)
                continue

            raise RuntimeError(
                f"Telegram API error: {result}"
            )

        except requests.RequestException as error:
            if attempt == 3:
                raise

            logging.warning(
                "Telegram connection failed: %s",
                error
            )

            time.sleep(5)

    raise RuntimeError("Telegram request failed.")


def send_text(message):
    return telegram_request(
        "sendMessage",
        data={
            "chat_id": CHANNEL_ID,
            "text": message[:MAX_TELEGRAM_MESSAGE],
            "disable_web_page_preview": True
        }
    )


def send_photo(photo, caption=""):
    return telegram_request(
        "sendPhoto",
        data={
            "chat_id": CHANNEL_ID,
            "caption": caption[:1000]
        },
        files={
            "photo": (
                "south_science.jpg",
                photo,
                "image/jpeg"
            )
        }
    )


# =====================================================
# ARTICLE IMAGE PUBLISHING
# =====================================================

def publish_article_images(images, start_index=0):
    successful = 0

    for index, image_item in enumerate(
        images[start_index:],
        start=start_index + 1
    ):
        image_url = image_item.get("url", "")

        photo = download_image(image_url)

        if not photo:
            continue

        caption = (
            "🖼 تصویر پژوهش\n"
            + image_item.get("caption", "")
        )

        try:
            send_photo(
                photo,
                caption
            )

            successful += 1

            logging.info(
                "Article image published: %s",
                index
            )

            time.sleep(1)

        except Exception as error:
            logging.warning(
                "Image publishing failed: %s",
                error
            )

    return successful


# =====================================================
# FULL ARTICLE PUBLISHING
# =====================================================

def publish_item(item):
    logging.info(
        "Preparing full article: %s",
        item.get("title", "")
    )

    # Extract the complete article.
    if item.get("source") == "arXiv":
        article = extract_arxiv_full_text(item)
    else:
        article = extract_full_article(item)

    # Do not pretend an abstract is a full article.
    if not article:
        logging.warning(
            "Full text unavailable or not permitted: %s",
            item.get("url", "")
        )

        header = build_article_header(item)

        fallback = (
            header
            + "\n\n"
            + "⚠️ متن کامل این مطلب قابل استخراج یا بازنشر نیست."
        )

        if item.get("description"):
            fallback += (
                "\n\n📑 چکیده اصلی:\n"
                + clean_text(item["description"])
            )

        fallback += (
            "\n\nبرای مطالعه متن اصلی:\n"
            + item.get("url", "")
        )

        for part in split_telegram_text(fallback):
            send_text(part)
            time.sleep(1)

        return True

    # Translate every extracted block.
    try:
        messages = build_full_text_messages(
            item,
            article
        )

    except Exception as error:
        logging.error(
            "Translation failed: %s",
            error
        )

        return False

    # Publish the main article image first.
    images = article.get("images", [])

    if not images and item.get("image"):
        images = [{
            "url": item["image"],
            "caption": item.get("title", "")
        }]

    if images:
        cover = download_image(
            images[0]["url"]
        )

        if cover:
            try:
                send_photo(
                    cover,
                    "🔬 " + clean_text(item["title"])
                )

                time.sleep(1)

            except Exception as error:
                logging.warning(
                    "Cover image failed: %s",
                    error
                )

    # Publish complete text in consecutive messages.
    for index, message in enumerate(messages, 1):
        try:
            send_text(message)

            logging.info(
                "Article message %s/%s published",
                index,
                len(messages)
            )

            time.sleep(1.2)

        except Exception as error:
            logging.error(
                "Article text publishing failed: %s",
                error
            )

            return False

    # Publish remaining article images.
    if len(images) > 1:
        publish_article_images(
            images,
            start_index=1
        )

    logging.info(
        "Full article published: %s",
        item.get("title", "")
    )

    return True


# =====================================================
# SAFE FETCH
# =====================================================

def safe_fetch(function):
    try:
        return function()

    except Exception as error:
        logging.warning(
            "%s failed: %s",
            function.__name__,
            error
        )

        return []


# =====================================================
# MAIN
# =====================================================

def main():
    if not BOT_TOKEN or not CHANNEL_ID:
        raise RuntimeError(
            "BOT_TOKEN or CHANNEL_ID is missing."
        )

    logging.info(
        "SOUTH SCIENCE BOT v7.0 FULL TEXT STARTED"
    )

    published = load_published()

    all_items = []

    # UNIVERSITY NEWS
    logging.info(
        "Collecting university news..."
    )

    all_items.extend(
        safe_fetch(fetch_university_news)
    )

    # TECHNOLOGY NEWS
    logging.info(
        "Collecting technology news..."
    )

    all_items.extend(
        safe_fetch(fetch_news)
    )

    # ARXIV
    logging.info(
        "Collecting arXiv papers..."
    )

    all_items.extend(
        safe_fetch(fetch_arxiv)
    )

    # OPEN RESEARCH DATABASES
    logging.info(
        "Collecting OpenAlex papers..."
    )

    all_items.extend(
        safe_fetch(fetch_openalex)
    )

    logging.info(
        "Collecting Crossref papers..."
    )

    all_items.extend(
        safe_fetch(fetch_crossref)
    )

    logging.info(
        "Collecting PubMed papers..."
    )

    all_items.extend(
        safe_fetch(fetch_pubmed)
    )

    logging.info(
        "Collecting Europe PMC papers..."
    )

    all_items.extend(
        safe_fetch(fetch_europe_pmc)
    )

    logging.info(
        "Collecting DOAJ papers..."
    )

    all_items.extend(
        safe_fetch(fetch_doaj)
    )

    # OPTIONAL DATABASES
    all_items.extend(
        safe_fetch(fetch_semantic_scholar)
    )

    all_items.extend(
        safe_fetch(fetch_core)
    )

    all_items.extend(
        safe_fetch(fetch_ieee)
    )

    all_items.extend(
        safe_fetch(fetch_springer)
    )

    all_items.extend(
        safe_fetch(fetch_scopus)
    )

    logging.info(
        "Total collected: %s",
        len(all_items)
    )

    # REMOVE DUPLICATES
    everything = remove_duplicates(
        all_items,
        {}
    )

    all_items = [
        item for item in everything
        if item["id"] not in published
        and title_id(item["title"]) not in published
    ]

    logging.info(
        "Unpublished items: %s",
        len(all_items)
    )

    # SORT BY DATE
    all_items.sort(
        key=lambda item: str(
            item.get("date", "")
        ),
        reverse=True
    )

    # SELECT ITEMS
    selected = limit_items(all_items)

    logging.info(
        "Selected items: %s",
        len(selected)
    )

    successful = 0

    for item in selected:
        if successful >= MAX_POSTS_PER_RUN:
            break

        try:
            result = publish_item(item)

            if result:
                published[item["id"]] = None

                published[
                    title_id(item["title"])
                ] = None

                successful += 1

            time.sleep(3)

        except Exception as error:
            logging.exception(
                "Publishing error: %s",
                error
            )

    save_published(published)

    logging.info(
        "SOUTH SCIENCE BOT FINISHED"
    )

    logging.info(
        "Successfully published: %s",
        successful
    )


# =====================================================
# RUN
# =====================================================

if __name__ == "__main__":
    main()
