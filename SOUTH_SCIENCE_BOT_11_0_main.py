import os
import re
import json
import time
import html
import hashlib
import logging
import threading

from datetime import datetime, timezone
from io import BytesIO
from xml.sax.saxutils import escape
from urllib.parse import (
    urlparse, urljoin, urlunparse, parse_qsl, urlencode
)

import requests
import feedparser

from bs4 import BeautifulSoup
from PIL import Image


# =====================================================
# SOUTH SCIENCE TELEGRAM BOT
# VERSION 11.0
# =====================================================

VERSION = "11.0"

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHANNEL_ID = os.getenv("CHANNEL_ID")

OPENALEX_API_KEY = os.getenv("OPENALEX_API_KEY")
SEMANTIC_SCHOLAR_API_KEY = os.getenv("SEMANTIC_SCHOLAR_API_KEY")
CORE_API_KEY = os.getenv("CORE_API_KEY")
IEEE_API_KEY = os.getenv("IEEE_API_KEY")
SPRINGER_API_KEY = os.getenv("SPRINGER_API_KEY")
ELSEVIER_API_KEY = os.getenv("ELSEVIER_API_KEY")

CONTACT_EMAIL = os.getenv(
    "CONTACT_EMAIL",
    "contact@example.com"
)


# =====================================================
# FILES
# =====================================================

PUBLISHED_FILE = "published.json"
IMAGE_HISTORY_FILE = "image_history.json"
PUBLICATION_STATE_FILE = "publication_state.json"

MAX_HISTORY_ITEMS = 10000


# =====================================================
# PUBLICATION LIMITS
# =====================================================

MAX_POSTS_PER_RUN = 7

MAX_UNIVERSITY_PER_RUN = 2

MAX_NEWS_PER_RUN = 2

MAX_PAPERS_PER_RUN = 3

# حداقل فاصله بین شروع دو نوبت انتشار
PUBLICATION_INTERVAL_MINUTES = 100

MAX_NEWS_PER_CATEGORY = 2

MAX_PAPERS_PER_CATEGORY = 2

UNIVERSITY_MAX_AGE_DAYS = 60

UNIVERSITY_CATEGORY = "دانشگاه و پژوهش"


# =====================================================
# EXTRACTION CONFIGURATION
# =====================================================

REQUEST_TIMEOUT = 30

MAX_IMAGE_SIZE = 8 * 1024 * 1024

MAX_TRANSLATE_CHARS = 100000

MAX_TELEGRAM_MESSAGE = 3900

MAX_ARTICLE_IMAGES = int(os.getenv("MAX_ARTICLE_IMAGES", "40"))

MAX_TABLE_ROWS = int(os.getenv("MAX_TABLE_ROWS", "200"))

MAX_TABLE_COLS = int(os.getenv("MAX_TABLE_COLS", "20"))

PRESERVE_TABLES = True

PRESERVE_CAPTIONS = True

PRESERVE_IMAGES = True

# PDF output configuration
PDF_OUTPUT_DIR = os.getenv("PDF_OUTPUT_DIR", "published_pdfs")
PDF_MAX_SIZE = int(os.getenv("PDF_MAX_SIZE", str(45 * 1024 * 1024)))
PDF_FONT_REGULAR = os.getenv("PDF_FONT_REGULAR", "")
PDF_FONT_BOLD = os.getenv("PDF_FONT_BOLD", "")
PDF_PREFERRED_FONT = "Vazirmatn"
PDF_PAGE_SIZE = "A4"
PDF_REQUIRE_ALL_IMAGES = os.getenv("PDF_REQUIRE_ALL_IMAGES", "true").strip().lower() in {"1", "true", "yes", "on"}


# =====================================================
# TRANSLATION CONFIGURATION
# =====================================================

TRANSLATION_CHUNK_SIZE = 400

TRANSLATION_DELAY = 0.25

TRANSLATION_RETRIES = 3

FULL_TEXT_MODE = True


# =====================================================
# TELEGRAM CONFIGURATION
# =====================================================

TELEGRAM_MAX_RETRIES = 4

TELEGRAM_RETRY_DELAY = 5

TELEGRAM_MESSAGE_DELAY = 1.1

TELEGRAM_IMAGE_DELAY = 1


# =====================================================
# AUTHORIZATION
# =====================================================

KNOWN_SOURCE_DOMAINS = {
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
}


def load_domain_list(env_name, defaults):
    value = os.getenv(env_name, "").strip()

    if not value:
        return set(defaults)

    return {
        x.strip().lower().lstrip(".")
        for x in value.split(",")
        if x.strip()
    }


# این فهرست‌ها بر اساس مجوزی که کاربر اعلام کرده تنظیم شده‌اند.
# مسئولیت تطبیق دقیق دامنه‌ها و شرایط قرارداد با دارنده مجوز است.

AUTHORIZED_TEXT_DOMAINS = load_domain_list(
    "AUTHORIZED_TEXT_DOMAINS",
    KNOWN_SOURCE_DOMAINS
)

AUTHORIZED_IMAGE_DOMAINS = load_domain_list(
    "AUTHORIZED_IMAGE_DOMAINS",
    KNOWN_SOURCE_DOMAINS
)

AUTHORIZED_PAPER_DOMAINS = load_domain_list(
    "AUTHORIZED_PAPER_DOMAINS",
    {
        "arxiv.org",
        "europepmc.org",
        "doaj.org",
        "core.ac.uk",
        "openalex.org",
        "crossref.org",
        "pubmed.ncbi.nlm.nih.gov",
        "semanticscholar.org",
        "ieeexplore.ieee.org",
        "springer.com"
    }
)

ALLOW_FULL_TEXT_REPUBLICATION = True

ALLOW_TRANSLATED_REPUBLICATION = True

ALLOW_IMAGE_REPUBLICATION = True

ALLOW_TABLE_REPUBLICATION = True

ALLOW_COMMERCIAL_USE = False

ALLOWED_LICENSES = {
    "cc-by",
    "cc-by-sa",
    "cc0",
    "public-domain"
}


# =====================================================
# HEADERS AND LOGGING
# =====================================================

HEADERS = {
    "User-Agent": (
        f"SouthScienceBot/{VERSION} "
        f"(scientific research aggregator; {CONTACT_EMAIL})"
    )
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("SOUTH_SCIENCE")

SESSION = requests.Session()
SESSION.headers.update(HEADERS)

PUBLISHED_LOCK = threading.Lock()
IMAGE_LOCK = threading.Lock()
STATE_LOCK = threading.Lock()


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
# UNIVERSITIES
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
        ["https://www.ox.ac.uk/news/rss.xml"]
    ),

    (
        "Harvard",
        "news.harvard.edu",
        ["https://news.harvard.edu/gazette/feed/"]
    ),

    (
        "Stanford",
        "news.stanford.edu",
        ["https://news.stanford.edu/feed/"]
    ),

    (
        "University of Cambridge",
        "cam.ac.uk",
        ["https://www.cam.ac.uk/news/rss.xml"]
    ),

    (
        "Caltech",
        "caltech.edu",
        ["https://www.caltech.edu/about/news/rss"]
    ),

    (
        "Imperial College London",
        "imperial.ac.uk",
        []
    ),

    (
        "ETH Zurich",
        "ethz.ch",
        ["https://ethz.ch/en/news-and-events/eth-news/news.rss.xml"]
    ),

    (
        "Princeton",
        "princeton.edu",
        []
    ),

    (
        "UC Berkeley",
        "news.berkeley.edu",
        ["https://news.berkeley.edu/feed/"]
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
# ARXIV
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

    text = html.unescape(
        soup.get_text(" ", strip=True)
    )

    return re.sub(r"\s+", " ", text).strip()


def make_id(url, title):
    value = (url or title or "").strip().lower()

    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


def title_id(title):
    normalized = re.sub(
        r"\W+",
        "",
        clean_text(title).lower()
    )

    return make_id("", "title:" + normalized)


def normalize_url(url):
    try:
        p = urlparse(url.strip())

        query = [
            (k, v)
            for k, v in parse_qsl(p.query)
            if not k.lower().startswith("utm_")
        ]

        return urlunparse((
            p.scheme.lower(),
            p.netloc.lower(),
            p.path.rstrip("/"),
            "",
            urlencode(query),
            ""
        ))

    except Exception:
        return (url or "").strip()


def domain_is_authorized(url, allowed_domains):
    try:
        hostname = (urlparse(url).hostname or "").lower()

        if not hostname:
            return False

        return any(
            hostname == domain
            or hostname.endswith("." + domain)
            for domain in allowed_domains
        )

    except Exception:
        return False


def safe_get(url, params=None, headers=None, timeout=None):
    try:
        response = SESSION.get(
            url,
            params=params,
            headers=headers,
            timeout=timeout or REQUEST_TIMEOUT,
            allow_redirects=True
        )

        response.raise_for_status()

        return response

    except Exception as exc:
        logger.warning("GET failed %s: %s", url, exc)

        return None


def get_date(entry):
    try:
        parsed = (
            entry.get("published_parsed")
            or entry.get("updated_parsed")
        )

        if parsed:
            return datetime(
                *parsed[:6]
            ).strftime("%Y-%m-%d")

    except Exception:
        pass

    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def is_recent(entry):
    parsed = (
        entry.get("published_parsed")
        or entry.get("updated_parsed")
    )

    if not parsed:
        return False

    try:
        published_at = datetime(
            *parsed[:6],
            tzinfo=timezone.utc
        )

        age = datetime.now(timezone.utc) - published_at

        return 0 <= age.days <= UNIVERSITY_MAX_AGE_DAYS

    except Exception:
        return False


def detect_category(title, description):
    text = (
        clean_text(title)
        + " "
        + clean_text(description)
    ).lower()

    scores = {
        cat: sum(
            1 for word in words
            if word.lower() in text
        )
        for cat, words in CATEGORIES.items()
    }

    best = max(scores, key=scores.get)

    return best if scores[best] else None


# =====================================================
# JSON STORAGE
# =====================================================

def atomic_save(path, data):
    temporary = path + ".tmp"

    with open(temporary, "w", encoding="utf-8") as f:
        json.dump(
            data,
            f,
            ensure_ascii=False,
            indent=2
        )

    os.replace(temporary, path)


def load_json(path, default):
    if not os.path.exists(path):
        return default

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        return data

    except Exception as exc:
        logger.error("JSON read failed %s: %s", path, exc)

        return default


def load_published():
    raw = load_json(PUBLISHED_FILE, {})

    if isinstance(raw, list):
        return {
            str(item): {}
            for item in raw
        }

    if isinstance(raw, dict):
        return raw

    return {}


def save_published(published):
    with PUBLISHED_LOCK:
        atomic_save(
            PUBLISHED_FILE,
            dict(list(published.items())[-MAX_HISTORY_ITEMS:])
        )


def load_image_history():
    data = load_json(IMAGE_HISTORY_FILE, [])

    return set(data if isinstance(data, list) else [])


def save_image_history(history):
    with IMAGE_LOCK:
        atomic_save(
            IMAGE_HISTORY_FILE,
            list(history)[-MAX_HISTORY_ITEMS:]
        )


def load_publication_state():
    data = load_json(PUBLICATION_STATE_FILE, {})

    return data if isinstance(data, dict) else {}


def save_publication_state(state):
    with STATE_LOCK:
        atomic_save(PUBLICATION_STATE_FILE, state)


def publication_is_due():
    """Allow one publication batch every 100 minutes.

    The timestamp is stored in publication_state.json, which must be
    committed by the GitHub Actions workflow so it survives new runners.
    """
    state = load_publication_state()
    now = datetime.now(timezone.utc)
    last_run = state.get("last_batch_started_at")

    if last_run:
        try:
            last_time = datetime.fromisoformat(str(last_run))
            if last_time.tzinfo is None:
                last_time = last_time.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            logger.warning("Invalid last_batch_started_at; resetting schedule.")
            last_time = None

        if last_time is not None:
            elapsed = (now - last_time).total_seconds()
            required = PUBLICATION_INTERVAL_MINUTES * 60
            if elapsed < required:
                remaining = int(required - elapsed)
                logger.info(
                    "Publication skipped. Next batch in about %d minute(s).",
                    (remaining + 59) // 60
                )
                return False

    # ثبت شروع نوبت قبل از جمع‌آوری/انتشار برای جلوگیری از اجرای تکراری
    state["last_batch_started_at"] = now.isoformat()
    save_publication_state(state)
    logger.info(
        "Publication batch authorized. Interval: %d minutes.",
        PUBLICATION_INTERVAL_MINUTES
    )
    return True


def item_identity(item):
    return item.get("id") or make_id(
        item.get("url", ""),
        item.get("title", "")
    )


# =====================================================
# TRANSLATION
# =====================================================

def split_for_translation(text, size=TRANSLATION_CHUNK_SIZE):
    text = str(text or "").strip()

    chunks = []

    while len(text) > size:

        cut = max(
            text.rfind(". ", 0, size),
            text.rfind("? ", 0, size),
            text.rfind("! ", 0, size),
            text.rfind("; ", 0, size)
        )

        if cut < size // 2:
            cut = text.rfind(" ", 0, size)

        if cut <= 0:
            cut = size

        chunks.append(text[:cut].strip())

        text = text[cut:].strip()

    if text:
        chunks.append(text)

    return chunks



def translate_chunk(chunk):
    if not chunk or not chunk.strip():
        return ""

    chunk = str(chunk).strip()

    # Do not send numeric cells, punctuation, or standalone equations to
    # public translation services. This prevents pointless requests (for
    # example, "0") and avoids corrupting scientific notation.
    if (
        re.fullmatch(r"[\d\s.,;:%+\-−×÷=<>≤≥≈~()\[\]{}\\/^_*|]+", chunk)
        or re.fullmatch(r"[A-Za-z]{1,3}", chunk)
        or ("\\" in chunk and not re.search(r"\b[A-Za-z]{4,}\b", chunk))
    ):
        return chunk

    # Skip only text that is predominantly Persian, not any chunk that
    # happens to contain a Persian character.
    persian_chars = len(re.findall(r"[\u0600-\u06FF]", chunk))
    latin_chars = len(re.findall(r"[A-Za-z]", chunk))
    if persian_chars >= 3 and persian_chars >= latin_chars:
        return chunk

    services = ("google", "mymemory")
    last_error = None

    for service in services:
        for attempt in range(max(1, int(TRANSLATION_RETRIES))):
            try:
                if service == "google":
                    response = SESSION.get(
                        "https://translate.googleapis.com/translate_a/single",
                        params={
                            "client": "gtx", "sl": "auto", "tl": "fa",
                            "dt": "t", "q": chunk
                        },
                        timeout=35
                    )
                    response.raise_for_status()
                    data = response.json()
                    translated = "".join(
                        part[0] for part in (data[0] or [])
                        if part and part[0]
                    ).strip()
                else:
                    response = SESSION.get(
                        "https://api.mymemory.translated.net/get",
                        params={"q": chunk, "langpair": "en|fa"},
                        timeout=35
                    )
                    response.raise_for_status()
                    data = response.json()
                    translated = html.unescape(
                        data.get("responseData", {}).get("translatedText", "")
                    ).strip()
                    if "MYMEMORY WARNING" in translated.upper():
                        translated = ""

                if translated and len(translated) >= max(2, int(len(chunk) * 0.12)):
                    return translated

                raise RuntimeError(f"{service} returned empty/short translation")

            except Exception as exc:
                last_error = exc
                logger.warning(
                    "%s translation attempt %d failed: %s",
                    service, attempt + 1, exc
                )
                if attempt + 1 < max(1, int(TRANSLATION_RETRIES)):
                    time.sleep(min(15, 2 ** attempt))

    raise RuntimeError(f"All translation services failed: {last_error}")



def translate_long(text):
    text = str(text or "")
    chunks = split_for_translation(text)

    if not chunks:
        return ""

    translated = []
    for index, chunk in enumerate(chunks, 1):
        result = translate_chunk(chunk)
        if not result or not result.strip():
            raise RuntimeError(
                f"Translation failed at chunk {index}/{len(chunks)}"
            )
        translated.append(result.strip())
        time.sleep(TRANSLATION_DELAY)

    result = "\n".join(translated).strip()
    if not result:
        raise RuntimeError("Translation result is empty")

    return result


def translate_to_persian(text):
    return translate_long(text) if text else ""


# =====================================================
# LICENSE VERIFICATION
# =====================================================

def normalize_license(value):
    value = (value or "").strip().lower()

    if not value:
        return ""

    compact = re.sub(
        r"[^a-z0-9]+",
        "-",
        value
    ).strip("-")

    if (
        "creativecommons.org/publicdomain/zero" in value
        or compact.startswith("cc0")
    ):
        return "cc0"

    if (
        "by-nc" in compact
        or "by-nd" in compact
    ):
        return ""

    if (
        "creativecommons.org/licenses/by-sa" in value
        or "cc-by-sa" in compact
    ):
        return "cc-by-sa"

    if (
        "creativecommons.org/licenses/by/" in value
        or compact.startswith("cc-by")
    ):
        return "cc-by"

    if (
        "public domain" in value
        or compact == "public-domain"
    ):
        return "public-domain"

    return ""


def detect_article_license(soup):
    candidates = []

    for tag in soup.find_all("meta"):

        name = (
            tag.get("name")
            or tag.get("property")
            or ""
        ).lower()

        if any(
            key in name
            for key in ("license", "rights", "copyright")
        ):
            candidates.append(tag.get("content", ""))

    for tag in soup.find_all(["a", "link"]):

        rel = tag.get("rel", [])

        rel_text = (
            " ".join(rel)
            if isinstance(rel, list)
            else str(rel)
        )

        if "license" in rel_text.lower():

            candidates.append(tag.get("href", ""))

            candidates.append(
                tag.get_text(" ", strip=True)
            )

    for candidate in candidates:

        normalized = normalize_license(candidate)

        if normalized:
            return normalized

    return ""


def article_is_republishable(item, soup=None):
    if not ALLOW_FULL_TEXT_REPUBLICATION:
        return False

    license_name = normalize_license(
        item.get("license", "")
    )

    if not license_name and soup is not None:
        license_name = detect_article_license(soup)

    if license_name in ALLOWED_LICENSES:
        item["license"] = license_name
        return True

    url = item.get("url", "")

    if domain_is_authorized(
        url,
        AUTHORIZED_TEXT_DOMAINS
    ):
        item["license"] = "authorized_permission"
        return True

    return False


def extract_arxiv_id(url):
    match = re.search(
        r"arxiv\.org/(?:abs|html|pdf)/"
        r"((?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7}))"
        r"(?:v\d+)?",
        url or "",
        re.I
    )

    return match.group(1) if match else ""


def fetch_arxiv_license(arxiv_id):
    if not arxiv_id:
        return ""

    response = safe_get(
        "https://export.arxiv.org/api/query",
        params={
            "id_list": arxiv_id,
            "max_results": 1
        }
    )

    if not response:
        return ""

    try:
        soup = BeautifulSoup(
            response.content,
            "xml"
        )

        candidates = []

        for tag in soup.find_all(True):

            if tag.name.lower().endswith("license"):

                candidates.append(
                    tag.get_text(strip=True)
                )

                candidates.append(
                    tag.get("href", "")
                )

        for tag in soup.find_all("link"):

            if (tag.get("rel") or "").lower() == "license":
                candidates.append(tag.get("href", ""))

        for candidate in candidates:

            license_name = normalize_license(candidate)

            if license_name:
                return license_name

    except Exception as exc:
        logger.warning("arXiv license parsing failed: %s", exc)

    return ""


# =====================================================
# MEDIA
# =====================================================

BLOCKED_IMAGE_WORDS = (
    "logo",
    "favicon",
    "avatar",
    "tracking",
    "pixel",
    "placeholder",
    "advertisement",
    "sprite"
)


def valid_media_url(url):
    if not url:
        return False

    try:
        parsed = urlparse(url)

        if parsed.scheme not in ("http", "https"):
            return False

        if not parsed.hostname:
            return False

        lowered = url.lower()

        if any(
            word in lowered
            for word in BLOCKED_IMAGE_WORDS
        ):
            return False

        return True

    except Exception:
        return False


def image_candidate_score(img, article):
    score = 0

    if img.find_parent("figure"):
        score += 5

    if img.get("alt"):
        score += 2

    try:
        if (
            int(img.get("width", 0)) >= 300
            and int(img.get("height", 0)) >= 180
        ):
            score += 2

    except Exception:
        pass

    classes = " ".join(
        img.get("class", [])
    ).lower()

    if any(
        x in classes
        for x in ("hero", "article", "figure", "main")
    ):
        score += 3

    if img.find_parent(
        ["header", "nav", "footer", "aside"]
    ):
        score -= 10

    return score


def extract_images_from_article(
    article,
    base_url,
    limit=MAX_ARTICLE_IMAGES
):

    if not PRESERVE_IMAGES or not ALLOW_IMAGE_REPUBLICATION:
        return []

    images = []

    seen_urls = set()

    candidates = sorted(
        article.find_all("img"),
        key=lambda x: image_candidate_score(x, article),
        reverse=True
    )

    for img in candidates:

        src = (
            img.get("data-src")
            or img.get("data-lazy-src")
            or img.get("data-original")
            or img.get("src")
            or ""
        )

        src = urljoin(base_url, src)

        normalized = normalize_url(src)

        if not valid_media_url(src):
            continue

        if normalized in seen_urls:
            continue

        if not domain_is_authorized(
            src,
            AUTHORIZED_IMAGE_DOMAINS
        ):
            continue

        if img.find_parent(
            ["header", "nav", "footer", "aside"]
        ):
            continue

        figure = img.find_parent("figure")

        caption = ""

        if figure and figure.find("figcaption"):
            caption = clean_text(
                figure.find("figcaption").get_text(" ", strip=True)
            )

        if not caption:
            caption = clean_text(
                img.get("alt", "")
            )

        images.append({
            "url": src,
            "caption": caption
        })

        seen_urls.add(normalized)

        if len(images) >= limit:
            break

    return images


def download_image(url):
    if not valid_media_url(url):
        return None

    if not domain_is_authorized(
        url,
        AUTHORIZED_IMAGE_DOMAINS
    ):
        return None

    try:

        response = SESSION.get(
            url,
            timeout=REQUEST_TIMEOUT,
            stream=True
        )

        response.raise_for_status()

        content_type = response.headers.get(
            "Content-Type",
            ""
        ).lower()

        if not content_type.startswith("image/"):
            return None

        data = bytearray()

        for chunk in response.iter_content(8192):

            if chunk:
                data.extend(chunk)

            if len(data) > MAX_IMAGE_SIZE:
                return None

        raw = bytes(data)

        image = Image.open(BytesIO(raw))

        image.verify()

        image = Image.open(
            BytesIO(raw)
        ).convert("RGB")

        width, height = image.size

        if width < 300 or height < 180:
            return None

        output = BytesIO()

        image.save(
            output,
            format="JPEG",
            quality=86
        )

        output.seek(0)

        return output

    except Exception as exc:

        logger.warning(
            "Image download failed %s: %s",
            url,
            exc
        )

        return None


def get_rss_image(entry):
    for key in ("media_content", "media_thumbnail"):

        for media in entry.get(key, []):

            candidate = media.get("url", "")

            if (
                valid_media_url(candidate)
                and domain_is_authorized(
                    candidate,
                    AUTHORIZED_IMAGE_DOMAINS
                )
            ):
                return candidate

    for link in entry.get("links", []):

        if (link.get("type") or "").startswith("image/"):

            candidate = link.get("href", "")

            if (
                valid_media_url(candidate)
                and domain_is_authorized(
                    candidate,
                    AUTHORIZED_IMAGE_DOMAINS
                )
            ):
                return candidate

    soup = BeautifulSoup(
        entry.get("summary", ""),
        "html.parser"
    )

    img = soup.find("img")

    if img:

        candidate = img.get("src", "")

        if (
            valid_media_url(candidate)
            and domain_is_authorized(
                candidate,
                AUTHORIZED_IMAGE_DOMAINS
            )
        ):
            return candidate

    return ""


# =====================================================
# NEWS COLLECTION
# =====================================================

def fetch_news():
    results = []

    for source_name, feed_url in NEWS_FEEDS:

        logger.info(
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

                category = detect_category(
                    title,
                    description
                )

                if not title or not link or not category:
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

        except Exception as exc:

            logger.warning(
                "RSS error %s: %s",
                source_name,
                exc
            )

    return results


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


# =====================================================
# UNIVERSITY COLLECTION
# =====================================================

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
                    "q": f"site:{domain} when:{UNIVERSITY_MAX_AGE_DAYS}d",
                    "hl": "en-US",
                    "gl": "US",
                    "ceid": "US:en"
                }
            )

        for entry in entries:

            title = clean_text(
                entry.get("title", "")
            )

            link = entry.get("link", "")

            description = (
                ""
                if from_google
                else clean_text(entry.get("summary", ""))
            )

            if from_google:
                title = title.rsplit(" - ", 1)[0]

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
                "id": make_id(link, title)
            })

        logger.info(
            "%s: %d entries checked",
            name,
            len(entries)
        )

    return results


# =====================================================
# RESEARCH COLLECTORS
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
                    "max_results": 60,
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

                authors = ", ".join(
                    author.get("name", "")
                    for author in entry.get("authors", [])[:8]
                )

                results.append({
                    "type": "paper",
                    "category": category,
                    "title": title,
                    "description": abstract,
                    "url": link,
                    "source": "arXiv",
                    "date": get_date(entry),
                    "authors": authors,
                    "journal": "arXiv",
                    "license": "",
                    "image": "",
                    "id": make_id(link, title)
                })

    return results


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

        for keyword in keywords[:3]:

            response = safe_get(
                "https://api.openalex.org/works",
                params={
                    "search": keyword,
                    "filter": "is_oa:true",
                    "per-page": 15,
                    "sort": "publication_date:desc",
                    "mailto": CONTACT_EMAIL,
                    "api_key": OPENALEX_API_KEY or ""
                }
            )

            if not response:
                continue

            try:

                for work in response.json().get("results", []):

                    title = clean_text(
                        work.get("title", "")
                    )

                    if not title:
                        continue

                    authors = []

                    for auth in work.get("authorships", [])[:8]:

                        name = (
                            auth.get("author", {})
                            .get("display_name", "")
                        )

                        if name:
                            authors.append(name)

                    location = work.get("best_oa_location") or {}

                    source = (
                        work.get("primary_location") or {}
                    ).get("source") or {}

                    url = (
                        work.get("doi")
                        or work.get("id")
                        or ""
                    )

                    if not url.startswith("http"):
                        continue

                    results.append({
                        "type": "paper",
                        "category": category,
                        "title": title,
                        "description": reconstruct_abstract(
                            work.get("abstract_inverted_index")
                        ),
                        "url": url,
                        "pdf_url": location.get("pdf_url") or "",
                        "source": "OpenAlex",
                        "date": work.get("publication_date", ""),
                        "authors": ", ".join(authors),
                        "journal": source.get("display_name", "OpenAlex"),
                        "license": normalize_license(
                            location.get("license", "")
                        ),
                        "image": "",
                        "id": make_id(url, title)
                    })

            except Exception as exc:

                logger.warning(
                    "OpenAlex failed: %s",
                    exc
                )

            time.sleep(1)

    return results


def fetch_crossref():
    results = []

    for category, keywords in CATEGORIES.items():

        for keyword in keywords[:2]:

            response = safe_get(
                "https://api.crossref.org/works",
                params={
                    "query": keyword,
                    "rows": 12,
                    "sort": "published",
                    "order": "desc",
                    "mailto": CONTACT_EMAIL
                }
            )

            if not response:
                continue

            try:

                works = response.json().get(
                    "message", {}
                ).get(
                    "items", []
                )

                for work in works:

                    titles = work.get("title", [])

                    doi = work.get("DOI", "")

                    if not titles or not doi:
                        continue

                    title = clean_text(titles[0])

                    url = "https://doi.org/" + doi

                    authors = []

                    for author in work.get("author", [])[:8]:

                        name = " ".join(
                            x
                            for x in (
                                author.get("given", ""),
                                author.get("family", "")
                            )
                            if x
                        )

                        if name:
                            authors.append(name)

                    date_parts = (
                        work.get("published", {})
                        .get("date-parts", [[]])[0]
                    )

                    date = (
                        "-".join(str(x) for x in date_parts)
                        if date_parts
                        else ""
                    )

                    journal = work.get(
                        "container-title",
                        []
                    )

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
                        "journal": (
                            journal[0]
                            if journal
                            else ""
                        ),
                        "license": "",
                        "image": "",
                        "id": make_id(url, title)
                    })

            except Exception as exc:

                logger.warning(
                    "Crossref failed: %s",
                    exc
                )

            time.sleep(1)

    return results


def fetch_pubmed():
    results = []

    for category, keywords in CATEGORIES.items():

        for keyword in keywords[:2]:

            search = safe_get(
                "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
                params={
                    "db": "pubmed",
                    "term": keyword,
                    "retmax": 12,
                    "sort": "date",
                    "retmode": "json"
                }
            )

            if not search:
                continue

            try:

                ids = search.json().get(
                    "esearchresult", {}
                ).get(
                    "idlist", []
                )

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

                for pid in ids:

                    paper = data.get(pid, {})

                    title = clean_text(
                        paper.get("title", "")
                    )

                    if not title:
                        continue

                    url = (
                        f"https://pubmed.ncbi.nlm.nih.gov/{pid}/"
                    )

                    authors = ", ".join(
                        author.get("name", "")
                        for author in paper.get("authors", [])[:8]
                    )

                    results.append({
                        "type": "paper",
                        "category": category,
                        "title": title,
                        "description": "",
                        "url": url,
                        "source": "PubMed",
                        "date": paper.get("pubdate", ""),
                        "authors": authors,
                        "journal": paper.get(
                            "fulljournalname", ""
                        ),
                        "license": "",
                        "image": "",
                        "id": make_id(url, title)
                    })

            except Exception as exc:

                logger.warning(
                    "PubMed failed: %s",
                    exc
                )

            time.sleep(1)

    return results


def fetch_europe_pmc():
    results = []

    for category, keywords in CATEGORIES.items():

        for keyword in keywords[:2]:

            response = safe_get(
                "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
                params={
                    "query": keyword + " OPEN_ACCESS:Y",
                    "format": "json",
                    "pageSize": 15,
                    "sort": "FIRST_PDATE_D desc"
                }
            )

            if not response:
                continue

            try:

                papers = response.json().get(
                    "resultList", {}
                ).get(
                    "result", []
                )

                for paper in papers:

                    title = clean_text(
                        paper.get("title", "")
                    )

                    pmcid = paper.get("pmcid", "")

                    if not title or not pmcid:
                        continue

                    url = (
                        f"https://europepmc.org/articles/{pmcid}"
                    )

                    license_name = ""

                    xml_response = safe_get(
                        "https://www.ebi.ac.uk/europepmc/webservices/rest/"
                        + pmcid
                        + "/fullTextXML"
                    )

                    if xml_response:

                        license_name = detect_article_license(
                            BeautifulSoup(
                                xml_response.content,
                                "xml"
                            )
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
                        "authors": paper.get(
                            "authorString", ""
                        ),
                        "journal": paper.get(
                            "journalTitle", ""
                        ),
                        "license": license_name,
                        "image": "",
                        "id": make_id(url, title)
                    })

            except Exception as exc:

                logger.warning(
                    "Europe PMC failed: %s",
                    exc
                )

            time.sleep(1)

    return results


def fetch_doaj():
    results = []

    for category, keywords in CATEGORIES.items():

        for keyword in keywords[:2]:

            response = safe_get(
                "https://doaj.org/api/search/articles/"
                + requests.utils.quote(keyword),
                params={
                    "pageSize": 12,
                    "page": 1
                }
            )

            if not response:
                continue

            try:

                for record in response.json().get("results", []):

                    bib = record.get("bibjson") or {}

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

                    links = bib.get("link", [])

                    fulltext = next(
                        (
                            x.get("url")
                            for x in links
                            if x.get("type") == "fulltext"
                        ),
                        ""
                    )

                    url = (
                        "https://doi.org/" + doi
                        if doi
                        else fulltext
                    )

                    if not url:
                        continue

                    license_data = bib.get("license") or {}

                    license_name = normalize_license(
                        license_data.get("type", "")
                        or license_data.get("url", "")
                    )

                    authors = ", ".join(
                        author.get("name", "")
                        for author in bib.get("author", [])[:10]
                    )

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
                        "journal": (
                            bib.get("journal") or {}
                        ).get("title", ""),
                        "license": license_name,
                        "image": "",
                        "id": make_id(url, title)
                    })

            except Exception as exc:

                logger.warning(
                    "DOAJ failed: %s",
                    exc
                )

            time.sleep(1)

    return results


def fetch_semantic_scholar():
    results = []

    if not SEMANTIC_SCHOLAR_API_KEY:
        logger.info("Semantic Scholar skipped: no API key")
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

        try:

            for item in response.json().get("data", []):

                title = clean_text(
                    item.get("title", "")
                )

                url = item.get("url", "")

                if not title or not url:
                    continue

                results.append({
                    "type": "paper",
                    "category": category,
                    "title": title,
                    "description": clean_text(
                        item.get("abstract", "")
                    ),
                    "url": url,
                    "source": "Semantic Scholar",
                    "date": (
                        item.get("publicationDate")
                        or str(item.get("year", ""))
                    ),
                    "authors": ", ".join(
                        author.get("name", "")
                        for author in item.get("authors", [])[:6]
                    ),
                    "journal": item.get("venue", ""),
                    "license": "",
                    "image": "",
                    "id": make_id(url, title)
                })

        except Exception as exc:

            logger.warning(
                "Semantic Scholar failed: %s",
                exc
            )

    return results


def fetch_core():
    results = []

    if not CORE_API_KEY:
        logger.info("CORE skipped: no API key")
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

        try:

            for item in response.json().get("results", []):

                title = clean_text(
                    item.get("title", "")
                )

                url = (
                    item.get("downloadUrl")
                    or (
                        item.get("sourceFulltextUrls")
                        or [""]
                    )[0]
                    or item.get("doi", "")
                )

                if not title or not url:
                    continue

                results.append({
                    "type": "paper",
                    "category": category,
                    "title": title,
                    "description": clean_text(
                        item.get("abstract", "")
                    ),
                    "url": url,
                    "source": "CORE",
                    "date": item.get("publishedDate", ""),
                    "authors": ", ".join(
                        author.get("name", "")
                        for author in item.get("authors", [])[:6]
                    ),
                    "journal": "CORE",
                    "license": normalize_license(
                        item.get("license", "")
                    ),
                    "image": "",
                    "id": make_id(url, title)
                })

        except Exception as exc:

            logger.warning(
                "CORE failed: %s",
                exc
            )

    return results


def fetch_ieee():
    results = []

    if not IEEE_API_KEY:
        logger.info("IEEE Xplore skipped: no API key")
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

        try:

            for item in response.json().get("articles", []):

                title = clean_text(
                    item.get("title", "")
                )

                url = (
                    item.get("html_url")
                    or item.get("pdf_url")
                    or ""
                )

                if not title or not url:
                    continue

                results.append({
                    "type": "paper",
                    "category": category,
                    "title": title,
                    "description": clean_text(
                        item.get("abstract", "")
                    ),
                    "url": url,
                    "source": "IEEE Xplore",
                    "date": str(
                        item.get("publication_year", "")
                    ),
                    "authors": ", ".join(
                        author.get("full_name", "")
                        for author in item.get("authors", [])[:6]
                    ),
                    "journal": item.get(
                        "publication_title", "IEEE"
                    ),
                    "license": "",
                    "image": "",
                    "id": make_id(url, title)
                })

        except Exception as exc:

            logger.warning(
                "IEEE failed: %s",
                exc
            )

    return results


def fetch_springer():
    results = []

    if not SPRINGER_API_KEY:
        logger.info("Springer skipped: no API key")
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

        try:

            for item in response.json().get("records", []):

                title = clean_text(
                    item.get("title", "")
                )

                url_items = item.get("url", [])

                url = (
                    url_items[0].get("value", "")
                    if url_items
                    else ""
                )

                if not title or not url:
                    continue

                results.append({
                    "type": "paper",
                    "category": category,
                    "title": title,
                    "description": clean_text(
                        item.get("abstract", "")
                    ),
                    "url": url,
                    "source": "Springer Nature",
                    "date": item.get("publicationDate", ""),
                    "authors": ", ".join(
                        author.get("creator", "")
                        for author in item.get("creators", [])[:6]
                    ),
                    "journal": item.get(
                        "publicationName", "Springer"
                    ),
                    "license": normalize_license(
                        item.get("openaccess", "")
                    ),
                    "image": "",
                    "id": make_id(url, title)
                })

        except Exception as exc:

            logger.warning(
                "Springer failed: %s",
                exc
            )

    return results


def fetch_scopus():
    results = []

    if not ELSEVIER_API_KEY:
        logger.info("Scopus skipped: no API key")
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

        try:

            entries = (
                response.json()
                .get("search-results", {})
                .get("entry", [])
            )

            for item in entries:

                title = clean_text(
                    item.get("dc:title", "")
                )

                links = item.get("link", [])

                url = (
                    links[0].get("@href", "")
                    if links
                    else ""
                )

                if not url and item.get("prism:doi"):
                    url = (
                        "https://doi.org/"
                        + item["prism:doi"]
                    )

                if not title or not url:
                    continue

                results.append({
                    "type": "paper",
                    "category": category,
                    "title": title,
                    "description": clean_text(
                        item.get("dc:description", "")
                    ),
                    "url": url,
                    "source": "Scopus",
                    "date": item.get("prism:coverDate", ""),
                    "authors": item.get("dc:creator", ""),
                    "journal": item.get(
                        "prism:publicationName", "Scopus"
                    ),
                    "license": "",
                    "image": "",
                    "id": make_id(url, title)
                })

        except Exception as exc:

            logger.warning(
                "Scopus failed: %s",
                exc
            )

    return results


# =====================================================
# DEDUPLICATION
# =====================================================

def remove_duplicates(items, published):
    unique = []

    seen = set(published.keys())

    for item in items:

        if not item.get("url") or not item.get("title"):
            continue

        item["id"] = item_identity(item)

        keys = {
            item["id"],
            title_id(item["title"]),
            normalize_url(item["url"])
        }

        if keys & seen:
            continue

        seen.update(keys)

        unique.append(item)

    return unique


# =====================================================
# IMPORTANCE
# =====================================================

def importance(item):
    """Heuristic editorial ranking: relevance + freshness + source quality."""
    title = clean_text(item.get("title", "")).lower()
    description = clean_text(item.get("description", "")).lower()
    text = title + " " + description

    high_value = (
        "breakthrough", "novel", "new method", "new approach",
        "first demonstration", "record efficiency", "state-of-the-art",
        "artificial intelligence", "machine learning", "deep learning",
        "quantum", "semiconductor", "microchip", "robotics", "robot",
        "battery", "fusion", "photonics", "wireless", "antenna",
        "circuit", "algorithm", "computer architecture", "neural network",
        "large language model", "autonomous", "medical imaging"
    )
    low_value = (
        "appointed", "ceremony", "obituary", "donation", "alumni",
        "athletics", "award ceremony", "campus event", "open day"
    )

    # Put greater weight on the headline than on incidental mentions.
    score = 3 * sum(term in title for term in high_value)
    score += sum(term in description for term in high_value)
    score -= 4 * sum(term in title for term in low_value)
    score -= 2 * sum(term in description for term in low_value)

    # Prefer recent items. Unknown dates receive no freshness bonus.
    try:
        raw_date = str(item.get("date", ""))[:10]
        published_at = datetime.strptime(raw_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        age_days = max(0, (datetime.now(timezone.utc) - published_at).days)
        if age_days <= 1:
            score += 8
        elif age_days <= 3:
            score += 6
        elif age_days <= 7:
            score += 4
        elif age_days <= 14:
            score += 2
        elif age_days > 45:
            score -= 5
    except (TypeError, ValueError):
        pass

    # Prefer established scientific and university publishers when otherwise comparable.
    source = str(item.get("source", "")).lower()
    trusted_sources = (
        "mit", "harvard", "stanford", "caltech", "princeton",
        "berkeley", "oxford", "cambridge", "eth zurich", "ieee",
        "nasa", "nature", "science", "cell", "arxiv", "openalex",
        "pubmed", "europe pmc", "springer", "elsevier"
    )
    if any(name in source for name in trusted_sources):
        score += 3

    # Papers with a substantive abstract are more useful for full-paper processing.
    if item.get("type") == "paper":
        if len(description) >= 500:
            score += 3
        elif len(description) < 120:
            score -= 3

    return score


# =====================================================
# EDITORIAL QUALITY GATE
# =====================================================

MIN_EDITORIAL_SCORE = int(os.getenv("MIN_EDITORIAL_SCORE", "3"))
MAX_ARTICLE_AGE_DAYS = int(os.getenv("MAX_ARTICLE_AGE_DAYS", "45"))


def editorial_quality_reason(item):
    """Return a rejection reason for weak/off-topic/stale science items."""
    kind = item.get("type")
    if kind not in ("paper", "news"):
        return None

    title = clean_text(item.get("title", ""))
    description = clean_text(item.get("description", ""))
    category = item.get("category")

    if len(title) < 24:
        return "عنوان بسیار کوتاه یا ناقص"
    if len(description) < (180 if kind == "paper" else 100):
        return "چکیده/توضیحات ناکافی"
    if category not in CATEGORIES:
        return "خارج از حوزه‌های تخصصی"

    combined = (title + " " + description).lower()
    if not any(term.lower() in combined for term in CATEGORIES[category]):
        return "ارتباط موضوعی ضعیف با دسته‌بندی"

    low_value = (
        "appointed", "ceremony", "obituary", "donation", "alumni",
        "athletics", "award ceremony", "campus event", "open day",
        "student life", "commencement", "job opening", "webinar"
    )
    if any(term in title.lower() for term in low_value):
        return "خبر اداری/تشریفاتی یا غیرپژوهشی"

    try:
        raw_date = str(item.get("date", ""))[:10]
        published_at = datetime.strptime(raw_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        age_days = (datetime.now(timezone.utc) - published_at).days
        if age_days < -1 or age_days > MAX_ARTICLE_AGE_DAYS:
            return "قدیمی یا دارای تاریخ نامعتبر"
    except (TypeError, ValueError):
        return "تاریخ انتشار نامشخص"

    if importance(item) < MIN_EDITORIAL_SCORE:
        return "امتیاز تحریریه پایین"
    return None


# =====================================================
# SELECTION
# =====================================================

def limit_items(items):

    selected = []

    selected_ids = set()

    university_sources = set()

    counts = {
        "news": {
            cat: 0 for cat in CATEGORIES
        },
        "paper": {
            cat: 0 for cat in CATEGORIES
        }
    }

    totals = {
        "university": 0,
        "news": 0,
        "paper": 0
    }

    eligible = []
    rejected = 0
    for candidate in items:
        reason = editorial_quality_reason(candidate)
        if reason:
            rejected += 1
            logger.debug("Editorial filter rejected '%s': %s", candidate.get("title", ""), reason)
        else:
            eligible.append(candidate)

    logger.info("Editorial quality gate: accepted=%d rejected=%d", len(eligible), rejected)
    ordered = sorted(
        eligible,
        key=importance,
        reverse=True
    )

    def can_take(item):

        kind = item.get("type")

        if kind not in totals:
            return False

        if item_identity(item) in selected_ids:
            return False

        if len(selected) >= max(0, MAX_POSTS_PER_RUN):
            return False

        limits = {
            "university": MAX_UNIVERSITY_PER_RUN,
            "news": MAX_NEWS_PER_RUN,
            "paper": MAX_PAPERS_PER_RUN
        }

        if totals[kind] >= max(0, limits[kind]):
            return False

        if kind in ("news", "paper"):

            category = item.get("category")

            if category not in CATEGORIES:
                return False

            cap = (
                MAX_NEWS_PER_CATEGORY
                if kind == "news"
                else MAX_PAPERS_PER_CATEGORY
            )

            if counts[kind][category] >= max(0, cap):
                return False

        return True

    for allow_repeat in (False, True):

        for item in ordered:

            if totals["university"] >= max(
                0,
                MAX_UNIVERSITY_PER_RUN
            ):
                break

            if item.get("type") != "university":
                continue

            if not can_take(item):
                continue

            source = item.get("source", "")

            if not allow_repeat and source in university_sources:
                continue

            selected.append(item)

            selected_ids.add(item_identity(item))

            totals["university"] += 1

            university_sources.add(source)

    for kind in ("news", "paper"):

        for item in ordered:

            if item.get("type") != kind:
                continue

            if not can_take(item):
                continue

            selected.append(item)

            selected_ids.add(item_identity(item))

            totals[kind] += 1

            counts[kind][item["category"]] += 1

    logger.info(
        "Selection totals: %s",
        totals
    )

    return selected


# =====================================================
# ARTICLE EXTRACTION
# =====================================================


def choose_article_root(soup):
    """
    Select the most likely article container instead of blindly taking
    the first <article> element. This avoids short teaser/header containers.
    """
    selectors = (
        '[itemprop="articleBody"]',
        '.article-body',
        '.article-content',
        '.article__body',
        '.post-content',
        '.entry-content',
        '.story-body',
        '.article__content',
        'main article',
        'article',
        'main',
    )

    candidates = []
    seen_nodes = set()

    for selector in selectors:
        for node in soup.select(selector):
            marker = id(node)
            if marker in seen_nodes:
                continue
            seen_nodes.add(marker)

            text = node.get_text(" ", strip=True)
            paragraphs = node.find_all("p")
            headings = node.find_all(["h1", "h2", "h3", "h4"])
            if len(text) < 400 or len(paragraphs) < 2:
                continue

            link_chars = sum(
                len(a.get_text(" ", strip=True))
                for a in node.find_all("a")
            )
            # Prefer substantial prose and paragraph-rich containers;
            # penalize navigation/link-heavy wrappers.
            score = (
                len(text)
                + len(paragraphs) * 120
                + len(headings) * 35
                - link_chars * 0.85
            )
            candidates.append((score, node, len(text), len(paragraphs)))

    if not candidates:
        fallback = soup.body or soup
        logger.warning("No strong article container found; using body fallback")
        return fallback

    candidates.sort(key=lambda item: item[0], reverse=True)
    score, node, chars, paragraph_count = candidates[0]

    logger.info(
        "Selected article root: chars=%d paragraphs=%d score=%.1f",
        chars, paragraph_count, score
    )
    return node


def extract_semantic_node_text(node, include_images=True):
    """Read text while retaining MathML/MathJax formula alternatives and image alt text."""
    fragment = BeautifulSoup(str(node), "html.parser")
    for math_node in fragment.find_all(["math", "mjx-container"]):
        annotation = math_node.find("annotation")
        formula = (
            math_node.get("alttext")
            or math_node.get("aria-label")
            or (annotation.get_text(" ", strip=True) if annotation else "")
            or math_node.get_text(" ", strip=True)
        )
        math_node.replace_with(f" [فرمول: {formula}] " if formula else " [فرمول] ")
    for image_node in fragment.find_all("img"):
        alt = clean_text(image_node.get("alt", ""))
        if include_images:
            image_node.replace_with(f" [تصویر: {alt}] " if alt else " ")
        else:
            image_node.decompose()
    return clean_text(fragment.get_text(" ", strip=True))


def extract_table_node(table):
    rows = []
    for tr in table.find_all("tr")[:MAX_TABLE_ROWS]:
        cells = []
        for cell in tr.find_all(["th", "td"], recursive=False)[:MAX_TABLE_COLS]:
            cells.append(extract_semantic_node_text(cell))
        if cells:
            rows.append(cells)
    if not rows:
        return None
    caption_tag = table.find("caption")
    caption = clean_text(caption_tag.get_text(" ", strip=True)) if caption_tag else ""
    return {"caption": caption, "rows": rows}


def extract_tables(root):
    tables = []
    for table in root.find_all("table"):
        if table.find_parent("table"):
            continue
        data = extract_table_node(table)
        if data:
            tables.append(data)
    return tables


def extract_article_blocks(root, with_types=False):
    """Extract text blocks in DOM order; skip text nested inside figures/tables."""
    blocks, block_types, seen = [], [], set()
    allowed = ["h1", "h2", "h3", "h4", "p", "blockquote", "li"]
    for node in root.find_all(allowed):
        if node.find(allowed) or node.find_parent(["table", "figure"]):
            continue
        text = extract_semantic_node_text(node, include_images=False)
        if not text or len(text) < 12:
            continue
        fingerprint = re.sub(r"\s+", " ", text).strip().casefold()
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        blocks.append(text)
        block_types.append(node.name.lower())
    logger.info("Extracted article text blocks: %d", len(blocks))
    return (blocks, block_types) if with_types else blocks


def extract_ordered_content(root, images, base_url=""):
    """Build a single DOM-ordered stream of text, tables and figures for PDF layout."""
    blocks, block_types, tables, order = [], [], [], []
    image_by_url = {normalize_url(x.get("url", "")): i for i, x in enumerate(images)}
    seen_text = set()
    ordered_image_indexes = set()
    allowed_text = ["h1", "h2", "h3", "h4", "p", "blockquote", "li"]

    for node in root.find_all(["h1", "h2", "h3", "h4", "p", "blockquote", "li", "table", "figure"]):
        if node.name == "table":
            if node.find_parent("table") or node.find_parent("figure"):
                continue
            table_data = extract_table_node(node) if PRESERVE_TABLES else None
            if table_data:
                table_index = len(tables)
                tables.append(table_data)
                order.append({"type": "table", "index": table_index})
            continue

        if node.name == "figure":
            if node.find_parent("figure"):
                continue
            figure_image_indexes = []
            for img in node.find_all("img"):
                src = (img.get("data-src") or img.get("data-lazy-src") or
                       img.get("data-original") or img.get("src") or "")
                normalized = normalize_url(urljoin(base_url, src))
                # Match by normalized URL, with a second pass for absolute URLs already stored.
                image_index = image_by_url.get(normalized)
                if image_index is None:
                    for candidate_url, candidate_index in image_by_url.items():
                        if src and (candidate_url.endswith(src.split("?")[0]) or src.split("?")[0].endswith(candidate_url)):
                            image_index = candidate_index
                            break
                if image_index is not None and image_index not in figure_image_indexes:
                    figure_image_indexes.append(image_index)
            caption_tag = node.find("figcaption")
            caption = clean_text(caption_tag.get_text(" ", strip=True)) if caption_tag else ""
            if figure_image_indexes:
                for image_index in figure_image_indexes:
                    caption_index = None
                    if caption and PRESERVE_CAPTIONS:
                        caption_index = len(blocks)
                        blocks.append(caption)
                        block_types.append("caption")
                    order.append({"type": "image", "index": image_index, "caption_block": caption_index})
                    ordered_image_indexes.add(image_index)
            elif caption and PRESERVE_CAPTIONS:
                caption_index = len(blocks)
                blocks.append(caption)
                block_types.append("caption")
                order.append({"type": "block", "index": caption_index})
            continue

        if node.name not in allowed_text or node.find(allowed_text):
            continue
        if node.find_parent(["table", "figure"]):
            continue
        value = extract_semantic_node_text(node, include_images=False)
        if not value or len(value) < 12:
            continue
        fingerprint = re.sub(r"\s+", " ", value).strip().casefold()
        if fingerprint in seen_text:
            continue
        seen_text.add(fingerprint)
        block_index = len(blocks)
        blocks.append(value)
        block_types.append(node.name.lower())
        order.append({"type": "block", "index": block_index})

        # Some publishers use inline images without wrapping them in <figure>.
        for img in node.find_all("img"):
            if img.find_parent("figure"):
                continue
            src = (img.get("data-src") or img.get("data-lazy-src") or
                   img.get("data-original") or img.get("src") or "")
            normalized = normalize_url(urljoin(base_url, src))
            image_index = image_by_url.get(normalized)
            if image_index is None or image_index in ordered_image_indexes:
                continue
            caption = clean_text(images[image_index].get("caption", ""))
            caption_index = None
            if caption and PRESERVE_CAPTIONS:
                caption_index = len(blocks)
                blocks.append(caption)
                block_types.append("caption")
            order.append({"type": "image", "index": image_index, "caption_block": caption_index})
            ordered_image_indexes.add(image_index)

    # Keep any extracted image that was not inside a semantic block as a final figure.
    for image_index, image_item in enumerate(images):
        if image_index in ordered_image_indexes:
            continue
        caption_index = None
        caption = clean_text(image_item.get("caption", ""))
        if caption and PRESERVE_CAPTIONS:
            caption_index = len(blocks)
            blocks.append(caption)
            block_types.append("caption")
        order.append({"type": "image", "index": image_index, "caption_block": caption_index})

    return blocks, block_types, tables, order


def calculate_article_size(blocks, tables):

    total = sum(
        len(block)
        for block in blocks
    )

    for table in tables:

        total += len(
            table.get("caption", "")
        )

        for row in table["rows"]:

            total += sum(
                len(cell)
                for cell in row
            )

    return total



def extract_full_article(item):
    response = safe_get(item.get("url", ""))
    if not response:
        raise RuntimeError("Article download failed")

    soup = BeautifulSoup(response.text, "html.parser")
    item["final_url"] = response.url

    if not article_is_republishable(item, soup):
        logger.warning("Republication permission unavailable: %s", response.url)
        return None

    for node in soup.find_all([
        "script", "style", "noscript", "iframe", "form",
        "nav", "footer", "header", "button", "aside"
    ]):
        node.decompose()

    root = choose_article_root(soup)
    images = extract_images_from_article(root, response.url)
    blocks, block_types, tables, content_order = extract_ordered_content(root, images, response.url)
    total_chars = calculate_article_size(blocks, tables)

    if not blocks:
        raise RuntimeError("No readable article text was extracted")
    if total_chars > MAX_TRANSLATE_CHARS:
        raise ValueError(
            f"Article has {total_chars} characters; configured limit is "
            f"{MAX_TRANSLATE_CHARS}. No partial article will be published."
        )

    logger.info(
        "EXTRACTION REPORT | chars=%d | blocks=%d | tables=%d | images=%d | ordered_elements=%d",
        total_chars, len(blocks), len(tables), len(images), len(content_order)
    )
    return {
        "blocks": blocks,
        "block_types": block_types,
        "tables": tables,
        "images": images,
        "content_order": content_order,
        "license": item.get("license", ""),
        "final_url": response.url,
        "original_characters": total_chars,
        "original_blocks": len(blocks),
    }


def extract_arxiv_full_text(item):
    arxiv_id = extract_arxiv_id(item.get("url", ""))
    if not arxiv_id:
        return None
    if not domain_is_authorized("https://arxiv.org", AUTHORIZED_TEXT_DOMAINS):
        return None

    license_name = fetch_arxiv_license(arxiv_id)
    if license_name in ALLOWED_LICENSES:
        item["license"] = license_name
    elif domain_is_authorized("https://arxiv.org", AUTHORIZED_TEXT_DOMAINS):
        item["license"] = "authorized_permission"
    else:
        return None

    response = safe_get(f"https://arxiv.org/html/{arxiv_id}")
    if not response:
        return None
    soup = BeautifulSoup(response.text, "html.parser")
    root = soup.find("article") or soup.find("main") or soup.body or soup
    images = extract_images_from_article(root, response.url)
    blocks, block_types, tables, content_order = extract_ordered_content(root, images, response.url)
    total = calculate_article_size(blocks, tables)
    if not blocks or total > MAX_TRANSLATE_CHARS:
        return None
    return {
        "blocks": blocks,
        "block_types": block_types,
        "tables": tables,
        "images": images,
        "content_order": content_order,
        "license": item.get("license", ""),
        "final_url": response.url,
        "original_characters": total,
        "original_blocks": len(blocks),
    }


# =====================================================
# TRANSLATE ARTICLE
# =====================================================


def validate_translated_block(original, translated, label):
    original = str(original or "").strip()
    translated = str(translated or "").strip()
    if not translated:
        raise RuntimeError(f"Empty translation: {label}")
    if len(original) >= 100:
        if len(translated) < max(20, int(len(original) * 0.16)):
            raise RuntimeError(
                f"Translation appears truncated: {label} "
                f"(source={len(original)} chars, translated={len(translated)} chars)"
            )
        source_latin = len(re.findall(r"[A-Za-z]", original))
        source_persian = len(re.findall(r"[\u0600-\u06FF]", original))
        translated_persian = len(re.findall(r"[\u0600-\u06FF]", translated))
        if source_latin > source_persian * 1.5 and translated_persian < 5:
            raise RuntimeError(f"Translation remained untranslated: {label}")
    return translated


def translate_article_content(article):
    blocks = article.get("blocks", [])
    tables = article.get("tables", [])

    if not blocks:
        raise RuntimeError("Article has no extracted text blocks")

    total = calculate_article_size(blocks, tables)
    if total > MAX_TRANSLATE_CHARS:
        raise ValueError(
            f"Article has {total} characters; limit is {MAX_TRANSLATE_CHARS}"
        )

    translated_blocks = []
    for index, block in enumerate(blocks, 1):
        logger.info("TRANSLATING BLOCK %d/%d (%d chars)", index, len(blocks), len(block))
        translated = translate_long(block)
        translated = validate_translated_block(block, translated, f"article block {index}")
        translated_blocks.append(translated)

    if len(translated_blocks) != len(blocks):
        raise RuntimeError("Translated paragraph count does not match extracted count")

    translated_tables = []
    for table_index, table in enumerate(tables, 1):
        logger.info("TRANSLATING TABLE %d/%d", table_index, len(tables))
        caption = translate_long(table.get("caption", "")) if table.get("caption") else ""
        rows = []
        for row_index, row in enumerate(table.get("rows", []), 1):
            translated_row = []
            for cell_index, cell in enumerate(row, 1):
                translated_cell = translate_long(cell) if cell else ""
                if cell and not translated_cell.strip():
                    raise RuntimeError(
                        f"Empty table translation at table {table_index}, "
                        f"row {row_index}, cell {cell_index}"
                    )
                translated_row.append(translated_cell)
            rows.append(translated_row)
        translated_tables.append({"caption": caption, "rows": rows})

    if len(translated_tables) != len(tables):
        raise RuntimeError("Translated table count does not match extracted count")

    translated_image_captions = []
    for image_index, image_item in enumerate(article.get("images", []), 1):
        caption = clean_text(image_item.get("caption", ""))
        if caption:
            translated_caption = translate_long(caption)
            if not translated_caption.strip():
                raise RuntimeError(f"Empty image caption translation at image {image_index}")
        else:
            translated_caption = f"شکل {image_index}"
        translated_image_captions.append(translated_caption)
    article["translated_image_captions"] = translated_image_captions

    original_chars = sum(len(x) for x in blocks)
    translated_chars = sum(len(x) for x in translated_blocks)

    logger.info(
        "TRANSLATION REPORT | blocks=%d/%d | tables=%d/%d | original_chars=%d | translated_chars=%d",
        len(translated_blocks), len(blocks),
        len(translated_tables), len(tables),
        original_chars, translated_chars
    )

    return translated_blocks, translated_tables


def split_telegram_text(
    text,
    limit=MAX_TELEGRAM_MESSAGE
):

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

            if cut >= limit // 2:
                cut += 1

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
# RENDER TABLES
# =====================================================

def render_table(table, index):

    lines = [
        f"📊 جدول {index}"
    ]

    if table.get("caption"):
        lines.append(
            table["caption"]
        )

    for row in table.get("rows", []):

        lines.append(
            " | ".join(row)
        )

    return "\n".join(lines)


# =====================================================
# ARTICLE HEADER
# =====================================================

def build_article_header(item):

    title = translate_long(
        item.get("title", "")
    )

    parts = [
        "🔬 SOUTH SCIENCE",
        "━━━━━━━━━━━━━━━━━━",
        "📌 " + title,
        ""
    ]

    if item.get("authors"):

        parts.append(
            "👥 نویسندگان: "
            + item["authors"]
        )

    if item.get("journal"):

        parts.append(
            "📚 نشریه: "
            + item["journal"]
        )

    if item.get("category"):

        parts.append(
            "🏷 حوزه: "
            + item["category"]
        )

    if item.get("source"):

        parts.append(
            "🔎 منبع: "
            + item["source"]
        )

    if item.get("date"):

        parts.append(
            "📅 تاریخ: "
            + str(item["date"])
        )

    parts.extend([
        "",
        "🌐 منبع اصلی:",
        item.get("final_url") or item.get("url", ""),
        "",
        "━━━━━━━━━━━━━━━━━━",
        "📖 متن کامل ترجمه‌شده"
    ])

    return "\n".join(parts)


# =====================================================
# BUILD FULL ARTICLE MESSAGES
# =====================================================

def build_full_text_messages(item, article):

    translated_blocks, translated_tables = (
        translate_article_content(article)
    )

    messages = [
        build_article_header(item)
    ]

    for index, block in enumerate(
        translated_blocks,
        1
    ):

        messages.append(
            f"📄 بخش {index}\n\n{block}"
        )

    for index, table in enumerate(
        translated_tables,
        1
    ):

        messages.append(
            render_table(table, index)
        )

    messages.append(
        "━━━━━━━━━━━━━━━━━━\n"
        "🌐 SOUTH SCIENCE\n"
        "ترجمه ماشینی است؛ برای استناد علمی، "
        "متن و جزئیات را با منبع اصلی تطبیق دهید.\n"
        f"مجوز: {article.get('license', 'نامشخص')}"
    )

    final_messages = []

    for message in messages:

        final_messages.extend(
            split_telegram_text(message)
        )

    if not final_messages:
        raise RuntimeError(
            "No Telegram messages generated"
        )

    return final_messages


# =====================================================
# PDF DOCUMENT GENERATION
# =====================================================


def _pdf_prepare_text(value):
    """Shape one plain-text line for ReportLab while preserving mixed LTR runs."""
    text_value = str(value or "")
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
        persian_count = len(re.findall(r"[\u0600-\u06FF]", text_value))
        latin_count = len(re.findall(r"[A-Za-z]", text_value))
        base_dir = "R" if persian_count >= latin_count else "L"
        reshaper = arabic_reshaper.ArabicReshaper(configuration={
            "delete_harakat": False,
            "shift_harakat_position": True,
            "support_ligatures": True,
        })
        return get_display(reshaper.reshape(text_value), base_dir=base_dir)
    except ImportError as exc:
        raise RuntimeError(
            "PDF Persian dependencies missing. Install arabic-reshaper and python-bidi."
        ) from exc


def _register_pdf_fonts():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfbase.pdfmetrics import registerFontFamily

    project_dir = os.path.dirname(os.path.abspath(__file__))
    fonts_dir = os.path.join(project_dir, "fonts")
    os.makedirs(fonts_dir, exist_ok=True)
    regular_path = PDF_FONT_REGULAR or os.path.join(fonts_dir, "Vazirmatn-Regular.ttf")
    bold_path = PDF_FONT_BOLD or os.path.join(fonts_dir, "Vazirmatn-Bold.ttf")

    official_base = "https://raw.githubusercontent.com/rastikerdar/vazirmatn/v33.003/fonts/ttf"
    for font_path, filename in ((regular_path, "Vazirmatn-Regular.ttf"),
                                (bold_path, "Vazirmatn-Bold.ttf")):
        if os.path.isfile(font_path) and os.path.getsize(font_path) > 50000:
            continue
        try:
            response = requests.get(f"{official_base}/{filename}", timeout=35)
            response.raise_for_status()
            if len(response.content) < 50000:
                raise RuntimeError("Downloaded font file is unexpectedly small")
            os.makedirs(os.path.dirname(os.path.abspath(font_path)), exist_ok=True)
            with open(font_path, "wb") as font_file:
                font_file.write(response.content)
            logger.info("Downloaded official Vazirmatn font: %s", filename)
        except Exception as exc:
            raise RuntimeError(
                f"Required Vazirmatn font {filename} is missing and could not be downloaded. "
                f"Place it in {fonts_dir} or set the corresponding PDF_FONT_* environment variable. "
                f"Download error: {exc}"
            ) from exc

    pdfmetrics.registerFont(TTFont("SouthPersian", regular_path))
    pdfmetrics.registerFont(TTFont("SouthPersian-Bold", bold_path))
    registerFontFamily(
        "SouthPersian", normal="SouthPersian",
        bold="SouthPersian-Bold", italic="SouthPersian",
        boldItalic="SouthPersian-Bold"
    )
    logger.info("Registered embedded Vazirmatn fonts: regular=%s bold=%s", regular_path, bold_path)


def _pdf_safe_paragraph(value):
    """Escape markup first, shape plain text per line, then add safe line breaks."""
    raw = str(value or "")
    raw = raw.replace("\r\n", "\n").replace("\r", "\n")
    raw = re.sub(r"<\s*/?\s*br\s*/?\s*>", "\n", raw, flags=re.IGNORECASE)
    raw = re.sub(r"</?\s*p\s*>", "\n", raw, flags=re.IGNORECASE)
    raw = re.sub(r"<[^>]*>", " ", raw)
    shaped_lines = []
    for line in raw.split("\n"):
        shaped = _pdf_prepare_text(line) if line else ""
        shaped_lines.append(escape(shaped))
    return "<br/>".join(shaped_lines)


def _pdf_page_number(canvas, doc):
    """Consistent academic running header, divider and footer on every page."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm

    page_width, page_height = A4
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#D9E1E8"))
    canvas.setLineWidth(0.55)
    canvas.line(20*mm, page_height - 15*mm, page_width - 20*mm, page_height - 15*mm)
    canvas.setFont("SouthPersian-Bold", 8)
    canvas.setFillColor(colors.HexColor("#243746"))
    brand = _pdf_prepare_text("SOUTH SCIENCE | دانش و پژوهش")
    canvas.drawRightString(page_width - 20*mm, page_height - 11.5*mm, brand)

    canvas.setStrokeColor(colors.HexColor("#D9E1E8"))
    canvas.line(20*mm, 15*mm, page_width - 20*mm, 15*mm)
    canvas.setFont("SouthPersian", 8)
    canvas.setFillColor(colors.HexColor("#657786"))
    page_label = _pdf_prepare_text(f"صفحه {doc.page}")
    canvas.drawRightString(page_width - 20*mm, 10.5*mm, page_label)
    canvas.drawString(20*mm, 10.5*mm, "SOUTH SCIENCE")
    canvas.restoreState()

def create_article_pdf(item, article, translated_blocks, translated_tables):
    """Render a clean, journal-style Persian A4 article PDF."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT, TA_CENTER, TA_JUSTIFY, TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
        Image as RLImage, KeepTogether, HRFlowable
    )
    from reportlab.lib.utils import ImageReader

    _register_pdf_fonts()
    os.makedirs(PDF_OUTPUT_DIR, exist_ok=True)
    identity = item_identity(item)
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(identity))[:80]
    output_path = os.path.join(PDF_OUTPUT_DIR, f"south_science_{safe_id}.pdf")

    ink = colors.HexColor("#243746")
    muted = colors.HexColor("#647684")
    accent = colors.HexColor("#477C78")
    pale = colors.HexColor("#F1F5F6")
    line = colors.HexColor("#DCE4E8")

    styles = getSampleStyleSheet()
    brand_style = ParagraphStyle(
        "SouthBrand", parent=styles["Normal"], fontName="SouthPersian-Bold",
        fontSize=9, leading=14, textColor=colors.white, alignment=TA_RIGHT,
        spaceAfter=0
    )
    title_style = ParagraphStyle(
        "SouthTitle", parent=styles["Title"], fontName="SouthPersian-Bold",
        fontSize=20, leading=29, alignment=TA_RIGHT, textColor=ink,
        spaceBefore=2, spaceAfter=11, wordWrap="RTL"
    )
    english_title_style = ParagraphStyle(
        "SouthEnglishTitle", parent=styles["Normal"], fontName="Helvetica",
        fontSize=9, leading=13, alignment=TA_LEFT, textColor=muted,
        spaceAfter=9, wordWrap="LTR"
    )
    section_style = ParagraphStyle(
        "SouthSection", parent=styles["Heading2"], fontName="SouthPersian-Bold",
        fontSize=13.5, leading=21, alignment=TA_RIGHT, textColor=ink,
        spaceBefore=13, spaceAfter=6, keepWithNext=True, wordWrap="RTL"
    )
    subsection_style = ParagraphStyle(
        "SouthSubsection", parent=section_style, fontSize=11.5, leading=18,
        spaceBefore=10, spaceAfter=5
    )
    body_style = ParagraphStyle(
        "SouthBody", parent=styles["BodyText"], fontName="SouthPersian",
        fontSize=10.4, leading=17.2, alignment=TA_JUSTIFY,
        textColor=colors.HexColor("#202A30"), spaceAfter=9,
        wordWrap="RTL", splitLongWords=1, allowWidows=0, allowOrphans=0
    )
    quote_style = ParagraphStyle(
        "SouthQuote", parent=body_style, leftIndent=9*mm, rightIndent=4*mm,
        borderColor=accent, borderWidth=1.2, borderPadding=7,
        textColor=colors.HexColor("#40535D"), spaceBefore=5, spaceAfter=11
    )
    meta_style = ParagraphStyle(
        "SouthMeta", parent=styles["Normal"], fontName="SouthPersian",
        fontSize=9.2, leading=16, alignment=TA_RIGHT,
        textColor=muted, spaceAfter=2, wordWrap="RTL"
    )
    table_style = ParagraphStyle(
        "SouthTable", parent=meta_style, fontSize=9.1, leading=15,
        textColor=ink, spaceAfter=0
    )
    caption_style = ParagraphStyle(
        "SouthCaption", parent=meta_style, fontSize=9, leading=15,
        alignment=TA_CENTER, textColor=muted, spaceBefore=4, spaceAfter=10
    )

    doc = SimpleDocTemplate(
        output_path, pagesize=A4,
        rightMargin=20*mm, leftMargin=20*mm,
        topMargin=22*mm, bottomMargin=20*mm,
        title=str(item.get("title", "SOUTH SCIENCE")),
        author="SOUTH SCIENCE",
        subject=str(item.get("category", "Scientific article")),
        pageCompression=1
    )

    story = []
    title_fa = translate_long(item.get("title", ""))
    title_en = clean_text(item.get("title", ""))

    brand_box = Table([[Paragraph(_pdf_safe_paragraph("SOUTH SCIENCE | مقاله و گزارش علمی"), brand_style)]],
                      colWidths=[doc.width], hAlign="RIGHT")
    brand_box.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), ink),
        ("LINEBEFORE", (0,0), (0,-1), 4, accent),
        ("LEFTPADDING", (0,0), (-1,-1), 10),
        ("RIGHTPADDING", (0,0), (-1,-1), 10),
        ("TOPPADDING", (0,0), (-1,-1), 8),
        ("BOTTOMPADDING", (0,0), (-1,-1), 8),
    ]))
    story.extend([brand_box, Spacer(1, 13)])
    story.append(Paragraph(_pdf_safe_paragraph(title_fa or title_en or "بدون عنوان"), title_style))
    if title_en and title_en != title_fa:
        story.append(Paragraph(_pdf_safe_paragraph(title_en), english_title_style))
    story.append(HRFlowable(width="100%", thickness=1, color=line, spaceBefore=2, spaceAfter=10))

    meta_pairs = []
    for key, label in (("type", "نوع محتوا"), ("authors", "نویسندگان"), ("journal", "نشریه"),
                       ("source", "منبع"), ("category", "حوزه تخصصی"), ("date", "تاریخ انتشار"),
                       ("doi", "شناسه DOI")):
        value = clean_text(item.get(key, ""))
        if value:
            meta_pairs.append([Paragraph(_pdf_safe_paragraph(label), table_style),
                               Paragraph(_pdf_safe_paragraph(value), table_style)])
    if meta_pairs:
        # Right-to-left order: value column appears on the right in the PDF.
        meta_table = Table([list(reversed(row)) for row in meta_pairs],
                           colWidths=[doc.width*0.72, doc.width*0.28], hAlign="RIGHT")
        meta_table.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (-1,-1), pale),
            ("TEXTCOLOR", (0,0), (-1,-1), muted),
            ("LINEBELOW", (0,0), (-1,-1), 0.35, line),
            ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
            ("LEFTPADDING", (0,0), (-1,-1), 8),
            ("RIGHTPADDING", (0,0), (-1,-1), 8),
            ("TOPPADDING", (0,0), (-1,-1), 5),
            ("BOTTOMPADDING", (0,0), (-1,-1), 5),
        ]))
        story.extend([meta_table, Spacer(1, 10)])

    source_url = article.get("final_url") or item.get("url", "")
    if source_url:
        story.append(Paragraph(_pdf_safe_paragraph("نشانی منبع اصلی:"), meta_style))
        source_url_safe = html.escape(str(source_url), quote=True)
        source_link_style = ParagraphStyle(
            "SouthSourceLink", parent=styles["Normal"], fontName="Helvetica",
            fontSize=7.6, leading=11, alignment=TA_LEFT,
            textColor=colors.HexColor("#315F82"), spaceAfter=7, wordWrap="CJK"
        )
        story.append(Paragraph(
            f'<link href="{source_url_safe}" color="#315F82">{html.escape(str(source_url))}</link>',
            source_link_style
        ))
        story.append(Spacer(1, 5))
    story.append(HRFlowable(width="100%", thickness=0.7, color=line, spaceBefore=3, spaceAfter=8))

    # Structured abstract block: clearly separated from the article body.
    raw_abstract = clean_text(item.get("description", ""))
    if raw_abstract:
        try:
            abstract_fa = clean_text(translate_long(raw_abstract))
        except Exception as exc:
            logger.warning("PDF abstract translation failed: %s", exc)
            abstract_fa = ""
        if abstract_fa:
            abstract_heading = ParagraphStyle(
                "SouthAbstractHeading", parent=section_style,
                fontSize=13, leading=20, spaceBefore=5, spaceAfter=5
            )
            abstract_body = ParagraphStyle(
                "SouthAbstractBody", parent=body_style,
                fontSize=9.8, leading=16.5, backColor=pale,
                borderColor=line, borderWidth=0.5, borderPadding=8,
                spaceBefore=2, spaceAfter=9
            )
            story.append(Paragraph(_pdf_safe_paragraph("چکیده"), abstract_heading))
            story.append(Paragraph(_pdf_safe_paragraph(abstract_fa), abstract_body))

    raw_keywords = item.get("keywords", [])
    if isinstance(raw_keywords, str):
        raw_keywords = [x.strip() for x in re.split(r"[,;|]", raw_keywords) if x.strip()]
    if raw_keywords:
        keyword_text = "، ".join(str(x) for x in raw_keywords[:12])
        try:
            keyword_text = translate_long(keyword_text)
        except Exception:
            pass
        story.append(Paragraph(
            _pdf_safe_paragraph("کلیدواژه‌ها: " + keyword_text), meta_style
        ))
        story.append(Spacer(1, 7))

    block_types = article.get("block_types", [])
    content_order = article.get("content_order") or []
    translated_image_captions = article.get("translated_image_captions", [])
    image_errors = []

    def append_text_block(index):
        if index < 0 or index >= len(translated_blocks):
            return
        value = str(translated_blocks[index] or "").strip()
        if not value:
            return
        block_type = block_types[index] if index < len(block_types) else "p"
        safe_value = _pdf_safe_paragraph(value)
        if block_type in ("h1", "h2"):
            story.append(Paragraph(safe_value, section_style))
        elif block_type in ("h3", "h4"):
            story.append(Paragraph(safe_value, subsection_style))
        elif block_type == "blockquote":
            story.append(Paragraph(safe_value, quote_style))
        elif block_type == "li":
            story.append(Paragraph(_pdf_safe_paragraph("• " + value), body_style))
        elif block_type == "caption":
            story.append(Paragraph(safe_value, caption_style))
        else:
            story.append(Paragraph(safe_value, body_style))

    def append_table(table_index):
        if table_index < 0 or table_index >= len(translated_tables):
            return
        table_data = translated_tables[table_index]
        caption = table_data.get("caption") or f"جدول {table_index + 1}"
        story.append(Paragraph(_pdf_safe_paragraph(caption), subsection_style))
        rows = table_data.get("rows", [])
        if not rows:
            return
        shaped_rows = []
        for row in rows:
            shaped_rows.append([
                Paragraph(_pdf_safe_paragraph(cell), table_style)
                for cell in reversed(row)
            ])
        tbl = Table(shaped_rows, repeatRows=1, hAlign="RIGHT")
        tbl.setStyle(TableStyle([
            ("FONTNAME", (0,0), (-1,-1), "SouthPersian"),
            ("ALIGN", (0,0), (-1,-1), "RIGHT"),
            ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
            ("GRID", (0,0), (-1,-1), 0.45, line),
            ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#E5ECEF")),
            ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#F7F9FA")]),
            ("LEFTPADDING", (0,0), (-1,-1), 6),
            ("RIGHTPADDING", (0,0), (-1,-1), 6),
            ("TOPPADDING", (0,0), (-1,-1), 6),
            ("BOTTOMPADDING", (0,0), (-1,-1), 6),
        ]))
        story.extend([tbl, Spacer(1, 10)])

    def append_image(image_index, caption_block=None):
        if image_index < 0 or image_index >= len(article.get("images", [])):
            return
        image_item = article["images"][image_index]
        image_url = image_item.get("url", "")
        image_buffer = download_image(image_url)
        if not image_buffer:
            image_errors.append(image_url)
            caption = None
            if caption_block is not None and 0 <= caption_block < len(translated_blocks):
                caption = translated_blocks[caption_block]
            elif image_index < len(translated_image_captions):
                caption = translated_image_captions[image_index]
            if caption:
                story.append(Paragraph(_pdf_safe_paragraph(caption), caption_style))
            return
        image_buffer.seek(0)
        try:
            reader = ImageReader(image_buffer)
            iw, ih = reader.getSize()
            max_w, max_h = doc.width, 112*mm
            scale = min(max_w / float(iw), max_h / float(ih), 1.0)
            image_flowable = RLImage(image_buffer, width=iw*scale, height=ih*scale)
            if caption_block is not None and 0 <= caption_block < len(translated_blocks):
                caption = translated_blocks[caption_block]
            elif image_index < len(translated_image_captions):
                caption = translated_image_captions[image_index]
            else:
                caption = f"شکل {image_index + 1}"
            story.append(KeepTogether([
                image_flowable,
                Paragraph(_pdf_safe_paragraph(caption), caption_style),
                Spacer(1, 7)
            ]))
        except Exception as exc:
            image_errors.append(f"{image_url} ({exc})")

    if content_order:
        rendered_blocks, rendered_tables, rendered_images = set(), set(), set()
        for element in content_order:
            element_type = element.get("type")
            index = int(element.get("index", -1))
            if element_type == "block":
                append_text_block(index)
                rendered_blocks.add(index)
            elif element_type == "table":
                append_table(index)
                rendered_tables.add(index)
            elif element_type == "image":
                append_image(index, element.get("caption_block"))
                if element.get("caption_block") is not None:
                    rendered_blocks.add(int(element.get("caption_block")))
                rendered_images.add(index)
        # Compatibility safety: render any element missing from an older/malformed order map.
        for index in range(len(translated_blocks)):
            if index not in rendered_blocks:
                append_text_block(index)
        for index in range(len(translated_tables)):
            if index not in rendered_tables:
                append_table(index)
        for index in range(len(article.get("images", []))):
            if index not in rendered_images:
                append_image(index)
    else:
        for index in range(len(translated_blocks)):
            append_text_block(index)
        for index in range(len(translated_tables)):
            append_table(index)
        for index in range(len(article.get("images", []))):
            append_image(index)

    if image_errors:
        logger.warning("PDF created with %d unavailable images: %s", len(image_errors), "; ".join(image_errors[:5]))

    story.extend([Spacer(1, 12), HRFlowable(width="100%", thickness=0.6, color=line, spaceBefore=4, spaceAfter=7)])
    story.append(Paragraph(
        _pdf_safe_paragraph(
            "یادداشت انتشار: این نسخه، ترجمه فارسی محتوای استخراج‌شده از منبع اصلی است. "
            "برای استناد علمی، نسخه اصلی و اطلاعات کتاب‌شناختی آن ملاک است."
        ), meta_style
    ))
    story.append(Spacer(1, 4))
    story.append(Paragraph(
        _pdf_safe_paragraph("وضعیت مجوز بازنشر: " + str(article.get("license", "نامشخص"))),
        meta_style
    ))
    doc.build(story, onFirstPage=_pdf_page_number, onLaterPages=_pdf_page_number)

    if image_errors and PDF_REQUIRE_ALL_IMAGES:
        if os.path.isfile(output_path):
            os.remove(output_path)
        raise RuntimeError(
            f"PDF quality gate failed: {len(image_errors)} permitted article image(s) could not be embedded. "
            "The article was not published with missing figures."
        )

    if not os.path.isfile(output_path) or os.path.getsize(output_path) <= 0:
        raise RuntimeError("PDF generation failed")
    if os.path.getsize(output_path) > PDF_MAX_SIZE:
        os.remove(output_path)
        raise RuntimeError(f"PDF exceeds configured size limit ({PDF_MAX_SIZE} bytes)")
    try:
        from pypdf import PdfReader
        reader = PdfReader(output_path, strict=True)
        if not reader.pages:
            raise RuntimeError("Generated PDF contains no pages")
        extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
        if len(re.sub(r"\s+", "", extracted)) < 80:
            raise RuntimeError("Generated PDF text validation failed: too little extractable text")
        if "\ufffd" in extracted:
            raise RuntimeError("Generated PDF contains Unicode replacement characters")
    except ImportError:
        logger.warning("pypdf unavailable; PDF structural text validation skipped")
    return output_path

def send_document(file_path, caption=""):
    if not os.path.isfile(file_path):
        raise FileNotFoundError(file_path)
    if os.path.getsize(file_path) > PDF_MAX_SIZE:
        raise ValueError("PDF is larger than configured Telegram upload limit")
    with open(file_path, "rb") as document_file:
        return telegram_request(
            "sendDocument",
            data={"chat_id": CHANNEL_ID, "caption": caption[:1000]},
            files={"document": (os.path.basename(file_path), document_file, "application/pdf")}
        )


def build_pdf_intro(item):
    """Create a concise, editorial-quality Telegram article announcement."""
    raw_title = clean_text(item.get("title", ""))
    title = translate_long(raw_title) if raw_title else "عنوان در دسترس نیست"
    raw_summary = clean_text(item.get("description", ""))
    summary = ""
    if raw_summary:
        try:
            summary = clean_text(translate_long(raw_summary[:1500]))
        except Exception as exc:
            logger.warning("Telegram abstract translation failed: %s", exc)
            summary = ""
    if len(summary) > 1050:
        summary = summary[:1047].rsplit(" ", 1)[0] + "…"

    esc = html.escape
    kind = item.get("type", "paper")
    kind_label = "مقاله پژوهشی" if kind == "paper" else (
        "پژوهش دانشگاهی" if kind == "university" else "خبر علمی"
    )
    category = clean_text(item.get("category", ""))
    authors = clean_text(item.get("authors", ""))
    journal = clean_text(item.get("journal", ""))
    source = clean_text(item.get("source", ""))
    date = clean_text(item.get("date", ""))
    doi = clean_text(item.get("doi", ""))

    parts = [
        "<b>SOUTH SCIENCE</b>  <i> | علم، پژوهش و فناوری</i>",
        "<code>━━━━━━━━━━━━━━━━━━━━</code>",
        "<b>" + esc(title) + "</b>",
        "",
        "<b>معرفی پژوهش</b>",
        "نوع: " + esc(kind_label),
    ]
    if category:
        parts.append("حوزه: " + esc(category))
    if authors:
        parts.append("نویسندگان: " + esc(authors[:300]))
    if journal:
        parts.append("نشریه/محل انتشار: " + esc(journal[:220]))
    if source:
        parts.append("ناشر یا پایگاه: " + esc(source[:160]))
    if date:
        parts.append("تاریخ انتشار: " + esc(date))
    if doi:
        parts.append("DOI: <code>" + esc(doi[:180]) + "</code>")
    if summary:
        parts.extend(["", "<b>چکیده و مسئله پژوهش</b>", esc(summary)])
    parts.extend([
        "",
        "<code>━━━━━━━━━━━━━━━━━━━━</code>",
        "📄 <b>نسخه فارسی مقاله</b>",
        "فایل پیوست شامل متن ترجمه‌شده، ساختار بخش‌ها و عناصر علمیِ قابل استخراج از منبع است.",
        "<i>ترجمه ماشینی است و جایگزین نسخه رسمی ناشر یا داوری علمی نیست.</i>",
        "<i>در صورت ناقص بودن استخراج شکل، جدول یا فرمول، نسخه اصلی را بررسی کنید.</i>"
    ])
    message = "\n".join(parts)
    if len(message) > 3900:
        message = message[:3890].rsplit(" ", 1)[0] + "…"
    return message


def build_article_keyboard(item):
    url = item.get("final_url") or item.get("url")
    if not url or not str(url).startswith(("https://", "http://")):
        return None
    return {"inline_keyboard": [[{"text": "🌐 مشاهده مقاله در منبع اصلی", "url": str(url)}]]}


# =====================================================
# TELEGRAM API
# =====================================================

def telegram_request(
    method,
    data=None,
    files=None
):

    if not BOT_TOKEN:
        raise RuntimeError(
            "BOT_TOKEN is missing"
        )

    url = (
        f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    )

    for attempt in range(TELEGRAM_MAX_RETRIES):

        try:

            response = requests.post(
                url,
                data=data,
                files=files,
                timeout=60
            )

            try:
                result = response.json()

            except Exception:
                result = {
                    "description": response.text[:500]
                }

            if response.ok and result.get("ok"):
                return result

            if response.status_code == 429:

                wait = (
                    result.get("parameters", {})
                    .get("retry_after", 10)
                )

                time.sleep(
                    int(wait) + 1
                )

                continue

            raise RuntimeError(
                f"Telegram API error: {result}"
            )

        except requests.RequestException as exc:

            if attempt == TELEGRAM_MAX_RETRIES - 1:
                raise

            logger.warning(
                "Telegram network error: %s",
                exc
            )

            time.sleep(
                TELEGRAM_RETRY_DELAY
            )

    raise RuntimeError(
        "Telegram request failed"
    )


def send_text(message, parse_mode=None, reply_markup=None):

    if len(message) > 4096:
        raise ValueError(f"Telegram message exceeds limit: {len(message)}")

    payload = {
        "chat_id": CHANNEL_ID,
        "text": message,
        "disable_web_page_preview": True
    }
    if parse_mode:
        payload["parse_mode"] = parse_mode
    if reply_markup:
        payload["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)

    return telegram_request("sendMessage", data=payload)


def send_photo(photo, caption=""):

    # محدودیت caption تلگرام 1024 کاراکتر است.
    if len(caption) > 1000:

        raise ValueError(
            "Photo caption exceeds safe Telegram caption limit"
        )

    return telegram_request(
        "sendPhoto",
        data={
            "chat_id": CHANNEL_ID,
            "caption": caption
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
# PERSISTENT IMAGE DEDUPLICATION
# =====================================================

def image_already_sent(digest):

    history = load_image_history()

    return digest in history


def record_image_sent(digest):

    history = load_image_history()

    history.add(digest)

    save_image_history(history)


# =====================================================
# IMAGE PUBLISHING
# =====================================================

def publish_article_images(images):

    if not ALLOW_IMAGE_REPUBLICATION:
        return 0

    successful = 0

    for image_item in images:

        photo = download_image(
            image_item.get("url", "")
        )

        if not photo:
            continue

        raw = photo.getvalue()

        digest = hashlib.sha256(
            raw
        ).hexdigest()

        if image_already_sent(digest):
            continue

        caption = "🖼 تصویر پژوهش"

        image_caption = image_item.get(
            "caption",
            ""
        )

        if image_caption:

            translated_caption = translate_long(
                image_caption
            )

            caption += "\n" + translated_caption

        if len(caption) > 1000:

            caption = caption[:990] + "..."

        try:

            send_photo(
                photo,
                caption
            )

            record_image_sent(digest)

            successful += 1

            time.sleep(
                TELEGRAM_IMAGE_DELAY
            )

        except Exception as exc:

            logger.warning(
                "Image send failed: %s",
                exc
            )

    return successful


# =====================================================
# PUBLICATION FINGERPRINT
# =====================================================

def messages_fingerprint(messages):

    value = "\n---MESSAGE---\n".join(messages)

    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


# =====================================================
# PUBLICATION STATE
# =====================================================

def get_publication_record(item_id):

    state = load_publication_state()

    return state.get(item_id)


def update_publication_record(
    item_id,
    fingerprint,
    next_index,
    total,
    status
):

    state = load_publication_state()

    state[item_id] = {
        "fingerprint": fingerprint,
        "next_text_index": next_index,
        "total_messages": total,
        "status": status,
        "updated_at": datetime.now(
            timezone.utc
        ).isoformat()
    }

    save_publication_state(state)


def clear_publication_record(item_id):

    state = load_publication_state()

    state.pop(item_id, None)

    save_publication_state(state)


# =====================================================
# SEND ARTICLE TEXT WITH RESUME
# =====================================================

def publish_text_messages(item, messages):

    item_id = item_identity(item)

    fingerprint = messages_fingerprint(
        messages
    )

    record = get_publication_record(
        item_id
    )

    start_index = 0

    if record:

        if record.get("fingerprint") == fingerprint:

            start_index = int(
                record.get("next_text_index", 0)
            )

            logger.info(
                "Resuming article from message %d",
                start_index + 1
            )

        else:

            logger.warning(
                "Content changed; restarting publication."
            )

            clear_publication_record(
                item_id
            )

    for index in range(
        start_index,
        len(messages)
    ):

        message = messages[index]

        try:

            result = send_text(message)

            message_id = (
                result.get("result", {})
                .get("message_id")
            )

            update_publication_record(
                item_id,
                fingerprint,
                index + 1,
                len(messages),
                "partial"
            )

            logger.info(
                "Message %d/%d sent. Telegram ID: %s",
                index + 1,
                len(messages),
                message_id
            )

            time.sleep(
                TELEGRAM_MESSAGE_DELAY
            )

        except Exception as exc:

            logger.error(
                "Text delivery failed at %d/%d: %s",
                index + 1,
                len(messages),
                exc
            )

            return False

    update_publication_record(
        item_id,
        fingerprint,
        len(messages),
        len(messages),
        "text_completed"
    )

    return True


# =====================================================
# PUBLISH ITEM
# =====================================================

def publish_item(item):

    logger.info("Preparing full PDF publication: %s", item.get("title", ""))

    if item.get("source") == "arXiv":
        article = extract_arxiv_full_text(item)
    else:
        article = extract_full_article(item)

    if not article:
        logger.warning("Full text or permission unavailable: %s", item.get("url"))
        return False

    try:
        translated_blocks, translated_tables = translate_article_content(article)
        pdf_path = create_article_pdf(item, article, translated_blocks, translated_tables)
        intro = build_pdf_intro(item)
    except Exception as exc:
        logger.exception("Translation/PDF build failed: %s", exc)
        return False

    item_id = item_identity(item)
    fingerprint_source = json.dumps({
        "title": item.get("title", ""),
        "blocks": translated_blocks,
        "tables": translated_tables,
        "images": [x.get("url", "") for x in article.get("images", [])]
    }, ensure_ascii=False, sort_keys=True)
    fingerprint = hashlib.sha256(fingerprint_source.encode("utf-8")).hexdigest()
    record = get_publication_record(item_id) or {}

    # Send the introduction once, then the document. Resume state prevents duplicate intro.
    if record.get("fingerprint") != fingerprint:
        record = {"fingerprint": fingerprint, "intro_sent": False, "document_sent": False}
        state = load_publication_state()
        state[item_id] = record
        save_publication_state(state)

    try:
        if not record.get("intro_sent"):
            send_text(intro, parse_mode="HTML", reply_markup=build_article_keyboard(item))
            record["intro_sent"] = True
            state = load_publication_state()
            state[item_id] = record
            save_publication_state(state)
            time.sleep(TELEGRAM_MESSAGE_DELAY)

        if not record.get("document_sent"):
            result = send_document(pdf_path, caption="SOUTH SCIENCE | نسخه فارسی مقاله پژوهشی\nترجمه ماشینی؛ نسخه اصلی ناشر مرجع است.")
            record["document_sent"] = True
            record["telegram_document_message_id"] = (
                result.get("result", {}).get("message_id")
            )
            state = load_publication_state()
            state[item_id] = record
            save_publication_state(state)

        clear_publication_record(item_id)
        logger.info("ACADEMIC PDF DELIVERED | item=%s | file=%s", item_id, pdf_path)
        return True
    except Exception as exc:
        logger.exception("PDF delivery failed; publication can be retried: %s", exc)
        state = load_publication_state()
        state[item_id] = record
        save_publication_state(state)
        return False


# =====================================================
# SAFE COLLECTOR
# =====================================================

def safe_fetch(function):

    try:

        return function()

    except Exception as exc:

        logger.exception(
            "%s failed: %s",
            function.__name__,
            exc
        )

        return []


# =====================================================
# MAIN
# =====================================================

def main():

    if not BOT_TOKEN or not CHANNEL_ID:

        raise RuntimeError(
            "BOT_TOKEN or CHANNEL_ID is missing"
        )

    # اجرای دستی و زمان‌بندی‌شده هر دو از همین کنترل عبور می‌کنند.
    if not publication_is_due():
        logger.info("No publication batch due; exiting without publishing.")
        return

    logger.info(
        "SOUTH SCIENCE BOT v%s STARTED",
        VERSION
    )

    published = load_published()

    all_items = []

    collectors = [
        fetch_university_news,
        fetch_news,
        fetch_arxiv,
        fetch_openalex,
        fetch_crossref,
        fetch_pubmed,
        fetch_europe_pmc,
        fetch_doaj,
        fetch_semantic_scholar,
        fetch_core,
        fetch_ieee,
        fetch_springer,
        fetch_scopus
    ]

    for collector in collectors:

        logger.info(
            "Collecting: %s",
            collector.__name__
        )

        collected = safe_fetch(
            collector
        )

        all_items.extend(
            collected
        )

    logger.info(
        "Total collected: %d",
        len(all_items)
    )

    all_items = remove_duplicates(
        all_items,
        published
    )

    all_items = [
        item
        for item in all_items
        if item_identity(item) not in published
        and title_id(item.get("title", "")) not in published
    ]

    logger.info(
        "Unpublished after dedupe: %d",
        len(all_items)
    )

    selected = limit_items(
        all_items
    )

    logger.info(
        "Selected this run: %d",
        len(selected)
    )

    successful = 0

    for item in selected:

        if successful >= max(
            0,
            MAX_POSTS_PER_RUN
        ):
            break

        try:

            if publish_item(item):

                now = datetime.now(
                    timezone.utc
                ).isoformat()

                published[
                    item_identity(item)
                ] = {
                    "title": item.get("title", ""),
                    "source": item.get("source", ""),
                    "url": item.get("url", ""),
                    "date": now,
                    "version": VERSION,
                    "status": "published"
                }

                published[
                    title_id(item.get("title", ""))
                ] = {
                    "title": item.get("title", ""),
                    "date": now,
                    "status": "title_deduplication"
                }

                save_published(
                    published
                )

                successful += 1

            else:

                logger.info(
                    "Publication incomplete; item remains retryable."
                )

            time.sleep(3)

        except Exception as exc:

            logger.exception(
                "Publishing failed: %s",
                exc
            )

    save_published(
        published
    )

    logger.info(
        "SOUTH SCIENCE BOT FINISHED | Successful: %d",
        successful
    )


# =====================================================
# ENTRY POINT
# =====================================================

if __name__ == "__main__":

    main()
