import os
import base64
import re
import json
import time
import html
from urllib.parse import urlparse
import hashlib
import logging
from datetime import datetime, timezone
from io import BytesIO
from urllib.parse import urljoin

import requests
import feedparser
from bs4 import BeautifulSoup
from PIL import Image


# =====================================================
# SOUTH / JONOB SCIENCE & UNIVERSITY NEWS BOT
# VERSION 6.1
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

REQUEST_TIMEOUT = 25
MAX_IMAGE_SIZE = 8 * 1024 * 1024
MAX_PDF_SIZE = 45 * 1024 * 1024
MAX_TRANSLATE_CHARS = 30000

# Sites that gave you permission to republish their full articles.
# Example: ["news.mit.edu", "caltech.edu"]
PERMITTED_DOMAINS = ["news.mit.edu" ,
"ox.ac.uk" ,
 "news.harvard.edu" ,
"news.stanford.edu" ,
"cam.ac.uk",
"caltech.edu",
"imperial.ac.uk",
"ethz.ch",
"princeton.edu",
"news.berkeley.edu",
"tsinghua.edu.cn" ,
"news.nus.edu.sg",
"spectrum.ieee.org"
"sciencedaily.com"
"techxplore.com"
"nasa.gov"   , 
"arxiv.org",
"openalex.org",
"crossref.org",
"pubmed.ncbi.nlm.nih.gov",
"europepmc.org",
"doaj.org",
"semanticscholar.org",
"core.ac.uk",
"ieeexplore.ieee.org",
"springer.com",
"scopus.com"    ] 

# Only these licenses allow re-uploading the file to the channel
REDISTRIBUTABLE_LICENSES = {"cc-by", "cc-by-sa", "cc0", "public-domain"}

HEADERS = {
    "User-Agent": (
        "JonobScienceBot/6.0 "
        "(academic and university news aggregator)"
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
# UNIVERSITY AND TECHNOLOGY NEWS SOURCES
# =====================================================

NEWS_FEEDS = [
    # Technology and engineering
    ("IEEE Spectrum", "https://spectrum.ieee.org/feeds/feed.rss"),
    ("ScienceDaily Electronics", "https://www.sciencedaily.com/rss/matter_energy/electronics.xml"),
    ("TechXplore Energy", "https://techxplore.com/rss-feed/energy-green-tech/"),
    ("TechXplore Computer Science", "https://techxplore.com/rss-feed/computer-sciences/"),
    ("TechXplore AI", "https://techxplore.com/rss-feed/artificial-intelligence/"),
    ("TechXplore Robotics", "https://techxplore.com/rss-feed/robotics-news/"),

    # NASA
    ("NASA News", "https://www.nasa.gov/news-release/feed/"),

    # Science
    ("ScienceDaily AI", "https://www.sciencedaily.com/rss/computers_math/artificial_intelligence.xml"),
    ("ScienceDaily Robotics", "https://www.sciencedaily.com/rss/computers_math/robotics.xml"),
]


# =====================================================
# TOP-RANKED UNIVERSITIES
# (name, domain, direct RSS feeds)
# If the direct feeds return nothing, Google News is used.
# =====================================================

UNIVERSITIES = [
    ("MIT", "news.mit.edu", [
        "https://news.mit.edu/rss/topic/mit",
        "https://news.mit.edu/rss/topic/artificial-intelligence2",
        "https://news.mit.edu/rss/topic/computers",
    ]),
    ("University of Oxford", "ox.ac.uk", [
        "https://www.ox.ac.uk/news/rss.xml",
    ]),
    ("Harvard", "news.harvard.edu", [
        "https://news.harvard.edu/gazette/feed/",
    ]),
    ("Stanford", "news.stanford.edu", [
        "https://news.stanford.edu/feed/",
    ]),
    ("University of Cambridge", "cam.ac.uk", [
        "https://www.cam.ac.uk/news/rss.xml",
    ]),
    ("Caltech", "caltech.edu", [
        "https://www.caltech.edu/about/news/rss",
    ]),
    ("Imperial College London", "imperial.ac.uk", []),
    ("ETH Zurich", "ethz.ch", [
        "https://ethz.ch/en/news-and-events/eth-news/news.rss.xml",
    ]),
    ("Princeton", "princeton.edu", []),
    ("UC Berkeley", "news.berkeley.edu", [
        "https://news.berkeley.edu/feed/",
    ]),
    ("Tsinghua University", "tsinghua.edu.cn", []),
    ("National University of Singapore", "news.nus.edu.sg", []),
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
        logging.warning("GET failed %s: %s", url, error)
        return None


def load_published():
    if not os.path.exists(PUBLISHED_FILE):
        return {}

    try:
        with open(PUBLISHED_FILE, "r", encoding="utf-8") as file:
            return dict.fromkeys(json.load(file))

    except Exception:
        return {}


def save_published(published):
    try:
        with open(PUBLISHED_FILE, "w", encoding="utf-8") as file:
            json.dump(
                list(published)[-10000:],
                file,
                ensure_ascii=False,
                indent=2
            )

    except Exception as error:
        logging.error("Saving published file failed: %s", error)


# =====================================================
# TRANSLATION
# =====================================================

def translate_to_persian(text):
    """Persian text, or an error. English is never returned silently."""
    original = clean_text(text)

    for attempt in range(3):
        time.sleep(0.5 + attempt * 5)
        result = try_translation(original)

        # Names, units and one or two words may stay as they are
        if len(original.split()) < 3 or re.search(r"[\u0600-\u06FF]", result):
            return result

    raise RuntimeError("Translation to Persian failed.")


def try_translation(text):
    if not text:
        return ""

    text = clean_text(text)

    if re.search(r"[\u0600-\u06FF]", text):
        return text

    text = text[:450]

    # Google Translate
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
        logging.warning("Google translation failed: %s", error)

    # MyMemory fallback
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

        if translated and "MYMEMORY WARNING" not in translated:
            return translated.strip()

    except Exception as error:
        logging.warning("MyMemory translation failed: %s", error)

    return text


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
        logging.warning("Image extraction failed: %s", error)

    return ""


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
# NEWS FROM RSS SOURCES
# =====================================================

def fetch_news():
    results = []

    for source_name, feed_url in NEWS_FEEDS:
        logging.info("Reading news source: %s", source_name)

        response = safe_get(feed_url)

        if not response:
            continue

        try:
            feed = feedparser.parse(response.content)

            for entry in feed.entries[:20]:
                title = clean_text(entry.get("title", ""))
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
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")

    if not parsed:
        return False

    published_at = datetime(*parsed[:6], tzinfo=timezone.utc)
    age = datetime.now(timezone.utc) - published_at

    return age.days <= UNIVERSITY_MAX_AGE_DAYS


def read_entries(url, params=None):
    response = safe_get(url, params=params)

    if not response:
        return []

    return feedparser.parse(response.content).entries[:50]


def fetch_university_news():
    results = []

    for name, domain, feeds in UNIVERSITIES:
        entries = []

        for feed_url in feeds:
            entries.extend(read_entries(feed_url))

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

        count = 0

        for entry in entries:
            title = clean_text(entry.get("title", ""))
            link = entry.get("link", "")
            description = clean_text(entry.get("summary", ""))

            if from_google:
                # Google News appends " - Publisher" and has no real summary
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
                "image": "" if from_google else get_rss_image(entry),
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
                title = clean_text(entry.get("title", ""))
                abstract = clean_text(entry.get("summary", ""))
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


def fetch_openalex():
    results = []

    for category, keywords in CATEGORIES.items():
        query = " OR ".join(keywords[:5])

        params = {
            "search": query,
            "per-page": 12,
            "sort": "publication_date:desc",
            "select": (
                "id,doi,title,publication_date,"
                "authorships,primary_location,"
                "abstract_inverted_index,best_oa_location"
            )
        }

        if OPENALEX_API_KEY:
            params["api_key"] = OPENALEX_API_KEY

        response = safe_get(
            "https://api.openalex.org/works",
            params=params
        )

        if not response:
            continue

        for work in response.json().get("results", []):
            title = clean_text(work.get("title", ""))

            if not title:
                continue

            abstract = reconstruct_abstract(
                work.get("abstract_inverted_index")
            )

            location = work.get("primary_location") or {}
            source = location.get("source") or {}

            journal = source.get(
                "display_name",
                "OpenAlex"
            )

            doi = work.get("doi", "")
            url = doi or work.get("id", "")

            oa_location = work.get("best_oa_location") or {}

            authors = []

            for author in work.get("authorships", [])[:5]:
                name = (
                    author.get("author", {})
                    .get("display_name", "")
                )

                if name:
                    authors.append(name)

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
                "authors": ", ".join(authors),
                "journal": journal,
                "image": "",
                "pdf_url": oa_location.get("pdf_url") or "",
                "license": oa_location.get("license") or "",
                "id": make_id(url, title)
            })

    return results


# =====================================================
# CROSSREF
# =====================================================

def fetch_crossref():
    results = []

    for category, keywords in CATEGORIES.items():
        response = safe_get(
            "https://api.crossref.org/works",
            params={
                "query": " ".join(keywords[:3]),
                "rows": 12,
                "sort": "published",
                "order": "desc",
                "mailto": CONTACT_EMAIL,
                "select": (
                    "title,author,DOI,published,"
                    "container-title,URL,abstract"
                )
            }
        )

        if not response:
            continue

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
                if doi else item.get("URL", "")
            )

            authors = []

            for author in item.get("author", [])[:5]:
                name = (
                    author.get("given", "") + " " +
                    author.get("family", "")
                ).strip()

                if name:
                    authors.append(name)

            date_parts = item.get(
                "published", {}
            ).get("date-parts", [[]])

            date = ""

            if date_parts and date_parts[0]:
                date = "-".join(
                    str(x) for x in date_parts[0]
                )

            journal_list = item.get("container-title", [])
            journal = (
                journal_list[0]
                if journal_list else "Crossref"
            )

            results.append({
                "type": "paper",
                "category": category,
                "title": title,
                "description": abstract,
                "url": url,
                "source": "Crossref",
                "date": date,
                "authors": ", ".join(authors),
                "journal": journal,
                "image": "",
                "id": make_id(url, title)
            })

    return results


# =====================================================
# PUBMED
# =====================================================

def fetch_pubmed():
    results = []

    queries = {
        "برق": '"electrical engineering"[Title/Abstract]',
        "مهندسی کامپیوتر": '"computer science"[Title/Abstract]',
        "هوش مصنوعی": '"artificial intelligence"[Title/Abstract]',
        "رباتیک": '"robotics"[Title/Abstract]'
    }

    for category, query in queries.items():
        response = safe_get(
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
            params={
                "db": "pubmed",
                "term": query,
                "retmax": 8,
                "sort": "date",
                "retmode": "json"
            }
        )

        if not response:
            continue

        ids = response.json().get(
            "esearchresult", {}
        ).get("idlist", [])

        if not ids:
            continue

        fetch_response = safe_get(
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi",
            params={
                "db": "pubmed",
                "id": ",".join(ids),
                "rettype": "abstract",
                "retmode": "xml"
            }
        )

        if not fetch_response:
            continue

        soup = BeautifulSoup(
            fetch_response.text,
            "xml"
        )

        for article in soup.find_all("PubmedArticle"):
            pmid = article.find("PMID")
            title_tag = article.find("ArticleTitle")

            if not pmid or not title_tag:
                continue

            article_id = pmid.get_text(strip=True)
            title = clean_text(title_tag.get_text(" ", strip=True))

            abstract_parts = article.find_all("AbstractText")
            abstract = clean_text(
                " ".join(x.get_text(" ", strip=True)
                         for x in abstract_parts)
            )

            url = (
                "https://pubmed.ncbi.nlm.nih.gov/"
                + article_id + "/"
            )

            authors = []

            for author in article.find_all("Author")[:5]:
                last = author.find("LastName")
                first = author.find("ForeName")

                name = " ".join(
                    x.get_text(strip=True)
                    for x in (first, last) if x
                )

                if name:
                    authors.append(name)

            journal_tag = article.find("Title")
            journal = (
                journal_tag.get_text(strip=True)
                if journal_tag else "PubMed"
            )

            results.append({
                "type": "paper",
                "category": category,
                "title": title,
                "description": abstract,
                "url": url,
                "source": "PubMed / MEDLINE",
                "date": "",
                "authors": ", ".join(authors),
                "journal": journal,
                "image": "",
                "id": make_id(url, title)
            })

    return results


# =====================================================
# EUROPE PMC
# =====================================================

def fetch_europe_pmc():
    results = []

    queries = {
        "برق": '"electrical engineering"',
        "مهندسی کامپیوتر": '"computer science"',
        "هوش مصنوعی": '"artificial intelligence"',
        "رباتیک": 'robotics'
    }

    for category, query in queries.items():
        response = safe_get(
            "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
            params={
                "query": query,
                "format": "json",
                "pageSize": 10,
                "sort": "FIRST_PDATE_D desc"
            }
        )

        if not response:
            continue

        for item in response.json().get("resultList", {}).get("result", []):
            title = clean_text(item.get("title", ""))

            if not title:
                continue

            abstract = clean_text(item.get("abstractText", ""))

            source_id = item.get("id", "")
            source = item.get("source", "MED")

            url = (
                f"https://europepmc.org/article/{source}/{source_id}"
            )

            authors = item.get("authorString", "")
            journal = item.get("journalTitle", "Europe PMC")

            results.append({
                "type": "paper",
                "category": category,
                "title": title,
                "description": abstract,
                "url": url,
                "source": "Europe PMC",
                "date": item.get("firstPublicationDate", ""),
                "authors": authors,
                "journal": journal,
                "image": "",
                "id": make_id(url, title)
            })

    return results


# =====================================================
# DOAJ
# =====================================================

def fetch_doaj():
    results = []

    for category, keywords in CATEGORIES.items():
        query = keywords[0]

        response = safe_get(
            "https://doaj.org/api/search/articles/" + requests.utils.quote(query),
            params={"pageSize": 10}
        )

        if not response:
            continue

        for record in response.json().get("results", []):
            bib = record.get("bibjson", {})

            title = clean_text(bib.get("title", ""))
            abstract = clean_text(bib.get("abstract", ""))

            if not title:
                continue

            links = bib.get("link", [])
            url = links[0].get("url", "") if links else ""

            if not url:
                continue

            authors = ", ".join(
                author.get("name", "")
                for author in bib.get("author", [])[:5]
            )

            journal = bib.get("journal", {}).get(
                "title", "DOAJ"
            )

            results.append({
                "type": "paper",
                "category": category,
                "title": title,
                "description": abstract,
                "url": url,
                "source": "DOAJ",
                "date": bib.get("year", ""),
                "authors": authors,
                "journal": journal,
                "image": "",
                "id": make_id(url, title)
            })

    return results


# =====================================================
# SEMANTIC SCHOLAR - OPTIONAL API KEY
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
# CORE - OPTIONAL API KEY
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
# IEEE XPLORE - OPTIONAL API KEY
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
# SPRINGER NATURE - OPTIONAL API KEY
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
# SCOPUS - OPTIONAL API KEY AND ACCESS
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
                url = item.get("prism:doi", "")

                if url:
                    url = "https://doi.org/" + url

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
    """Same title from another site or link counts as a duplicate."""
    normalized = re.sub(r"\W+", "", clean_text(title).lower())
    return make_id("", "title:" + normalized)


def remove_duplicates(items, published):
    unique = []
    seen = set()

    for item in items:
        item_id = item.get("id") or make_id(
            item.get("url", ""),
            item.get("title", "")
        )

        key = title_id(item.get("title", ""))

        if {item_id, key} & (seen | set(published)):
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

# Audience: electrical and computer engineering students
IMPORTANT_WORDS = [
    "breakthrough", "first", "researchers", "study", "engineer", "chip",
    "semiconductor", "quantum", "robot", "artificial intelligence",
    "battery", "antenna", "circuit", "algorithm", "scholarship"
]
FLUFF_WORDS = [
    "appointed", "appoints", "award", "honor", "ceremony", "obituary",
    "remembering", "donation", "gift", "alumni", "athletics", "dean"
]


def importance(item):
    text = f"{item.get('title', '')} {item.get('description', '')}".lower()

    def has(word):
        return re.search(rf"\b{word}", text) is not None

    return (
        sum(has(word) for word in IMPORTANT_WORDS)
        - 3 * sum(has(word) for word in FLUFF_WORDS)
    )


def limit_items(items):
    """Select university news first (one per university), then other news and papers."""
    selected = []
    selected_ids = set()
    used_universities = set()
    category_counts = {
        "news": {category: 0 for category in CATEGORIES},
        "paper": {category: 0 for category in CATEGORIES},
    }

    def take_universities(target):
        taken = 0
        # First pass: one per university. Second pass: allow repeats.
        for allow_repeat in (False, True):
            for item in items:
                if taken >= target:
                    return
                if item.get("type") != "university":
                    continue
                if item["id"] in selected_ids:
                    continue
                if not allow_repeat and item["source"] in used_universities:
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
            if item_id in selected_ids or category not in CATEGORIES:
                continue
            cap = MAX_NEWS_PER_CATEGORY if item_type == "news" else MAX_PAPERS_PER_CATEGORY
            if category_counts[item_type][category] >= cap:
                continue
            selected.append(item)
            selected_ids.add(item_id)
            category_counts[item_type][category] += 1
            taken += 1

    # Most relevant first; newest first among equal scores
    items = sorted(items, key=importance, reverse=True)

    take_universities(MAX_UNIVERSITY_PER_RUN)
    take("news", MAX_NEWS_PER_RUN)
    take("paper", MAX_PAPERS_PER_RUN)

    # Fill any empty slots.
    for item_type in ("news", "paper"):
        remaining = MAX_POSTS_PER_RUN - len(selected)
        if remaining > 0:
            take(item_type, remaining)

    # Backups: used when slots are empty or a post fails
    selected = selected[:MAX_POSTS_PER_RUN]
    chosen = {item["id"] for item in selected}
    backups = [item for item in items if item["id"] not in chosen]

    return selected + backups[:20]


# =====================================================
# PDF
# =====================================================

def pdf_link(item):
    url = item.get("url", "")

    if item.get("source") == "arXiv" and "/abs/" in url:
        return url.replace("/abs/", "/pdf/")

    return item.get("pdf_url", "")


def can_attach_pdf(item):
    return bool(
        item.get("pdf_url")
        and item.get("license") in REDISTRIBUTABLE_LICENSES
    )


def is_permitted(url):
    host = (urlparse(url).hostname or "").lower()

    return any(
        host == domain or host.endswith("." + domain)
        for domain in PERMITTED_DOMAINS
    )


def split_for_translation(text, size=440):
    """Split at sentence or word ends; translate_to_persian cuts at 450."""
    chunks = []

    while len(text) > size:
        cut = text.rfind(". ", 0, size) + 1

        if cut < size // 2:
            cut = text.rfind(" ", 0, size)

        if cut <= 0:
            cut = size

        chunks.append(text[:cut].strip())
        text = text[cut:].strip()

    if text:
        chunks.append(text)

    return chunks


def translate_article(article):
    """Translate text blocks in place. Images, charts and tables stay."""
    blocks = ["p", "h1", "h2", "h3", "h4", "li", "figcaption",
              "blockquote", "td", "th"]
    used = 0

    for block in article.find_all(blocks):
        # Containers are handled through their inner blocks
        if block.find(blocks):
            continue

        text = " ".join(block.get_text(" ").split())

        if not re.search(r"[A-Za-z]{2}", text):
            continue

        used += len(text)

        if used > MAX_TRANSLATE_CHARS:
            return False

        translated = " ".join(
            translate_to_persian(chunk)
            for chunk in split_for_translation(text)
        )

        media = block.find_all(["img", "svg"])
        block.clear()
        block.append(translated)

        for element in media:
            block.append(element)

    return True


# Mark text blocks and return their text; formulas and images become [#n]
COLLECT_JS = r"""() => {
  const tags = 'p,h1,h2,h3,h4,h5,h6,li,figcaption,blockquote,td,th';
  const keep = 'math,img,svg,picture,video';
  const root = document.querySelector('article')
    || document.querySelector('main') || document.body;
  const texts = [];
  window.blocks = [];
  root.querySelectorAll(tags).forEach(el => {
    if (el.querySelector(tags) || el.closest('math,svg')) return;
    const media = [...el.querySelectorAll(keep)]
      .filter(m => !m.parentElement.closest(keep));
    const copy = el.cloneNode(true);
    [...copy.querySelectorAll(keep)]
      .filter(m => !m.parentElement.closest(keep))
      .forEach((m, i) => m.replaceWith(' [#' + i + '] '));
    copy.querySelectorAll('.descriptor').forEach(d => d.remove());
    const text = copy.textContent.replace(/\s+/g, ' ').trim();
    if (/[A-Za-z]{2}/.test(text.replace(/\[#\d+\]/g, ''))) {
      window.blocks.push({el, media});
      texts.push(text);
    }
  });
  return texts;
}"""

# Rebuild each block: translated text with formulas and images in place
APPLY_JS = r"""([translated, note]) => {
  const digits = '۰۱۲۳۴۵۶۷۸۹';
  translated.forEach((text, i) => {
    const {el, media} = window.blocks[i];
    const parts = text.split(/\[\s*#\s*([0-9۰-۹]+)\s*\]/);
    const used = new Set();
    const nodes = [];
    parts.forEach((part, n) => {
      if (n % 2 === 0) { nodes.push(part); return; }
      const k = Number(part.replace(/[۰-۹]/g, d => digits.indexOf(d)));
      if (media[k]) { nodes.push(media[k]); used.add(k); }
    });
    media.forEach((m, k) => { if (!used.has(k)) nodes.push(m); });
    el.replaceChildren(...nodes);
    el.dir = 'rtl';
    el.style.textAlign = 'right';
  });
  const banner = document.createElement('p');
  banner.dir = 'rtl';
  banner.textContent = note;
  banner.style.cssText = 'text-align:right;padding:10px;background:#eee;color:#000';
  document.body.prepend(banner);
}"""


def open_arxiv_version(item):
    """Full-text HTML of an arXiv paper, only if it has an open license."""
    if item.get("source") != "arXiv":
        return item

    response = safe_get(item["url"])

    if not response:
        return item

    found = re.search(
        r"creativecommons\.org/(licenses/by/|licenses/by-sa/|publicdomain/zero/)",
        response.text
    )

    if not found:
        return item

    license_name = {
        "licenses/by/": "cc-by",
        "licenses/by-sa/": "cc-by-sa",
        "publicdomain/zero/": "cc0"
    }[found.group(1)]

    return dict(
        item,
        url=item["url"].replace("/abs/", "/html/"),
        pdf_url=pdf_link(item),
        license=license_name
    )


def make_layout_pdf(item):
    """Print the real page (layout, images, charts) with translated text."""
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as engine:
            browser = engine.chromium.launch()

            try:
                page = browser.new_page(viewport={"width": 1000, "height": 1400})
                response = page.goto(
                    item["url"], wait_until="load", timeout=60000
                )

                if response and not response.ok:
                    return None

                if not (is_permitted(page.url) or can_attach_pdf(item)):
                    return None

                # Scroll so that lazy images and charts get loaded
                for _ in range(20):
                    page.mouse.wheel(0, 1200)
                    page.wait_for_timeout(300)

                translated = []
                used = 0

                for text in page.evaluate(COLLECT_JS):
                    used += len(text)

                    if used > MAX_TRANSLATE_CHARS:
                        return None

                    translated.append(" ".join(
                        translate_to_persian(chunk)
                        for chunk in split_for_translation(text)
                    ))

                if not translated:
                    return None

                note = (
                    "ترجمه‌ی ماشینی از متن اصلی. "
                    f"{(item.get('license') or '').upper()} — "
                    f"{item.get('authors', '')} — {item['url']}"
                )
                page.evaluate(APPLY_JS, [translated, note])
                page.emulate_media(media="screen")

                pdf = page.pdf(
                    format="A4",
                    print_background=True,
                    scale=0.75
                )

            finally:
                browser.close()

        return pdf if len(pdf) <= MAX_PDF_SIZE else None

    except Exception as error:
        logging.warning("Layout PDF failed: %s", error)
        return None


def make_page_pdf(item):
    """Build a PDF (text, images, charts) from a permitted article page."""
    try:
        from readability import Document
        response = safe_get(item["url"])

        # Open-licensed articles may sit on any publisher's site
        if not response or not (
            is_permitted(response.url) or can_attach_pdf(item)
        ):
            return None

        article = BeautifulSoup(
            Document(response.text).summary(html_partial=True),
            "html.parser"
        )

        # Lazy-loaded images keep the real address in data-src
        for image in article.find_all("img"):
            if image.get("data-src"):
                image["src"] = image["data-src"]
                image.attrs.pop("srcset", None)

        if not translate_article(article):
            return None

        note = ""

        content = (
            f"<h1>{html.escape(translate_to_persian(item['title']))}</h1>"
            f"<div class='glass small'>{html.escape(item['source'])} — "
            f"<bdi>{html.escape(item['url'])}</bdi><br>ترجمه‌ی ماشینی"
            f"</div>{note}<div class='glass article'>{article}</div>"
        )

        pdf = render_pdf(content, base_url=response.url)

        return pdf if len(pdf) <= MAX_PDF_SIZE else None

    except Exception as error:
        logging.warning("PDF creation failed: %s", error)
        return None


def download_pdf(url):
    try:
        response = SESSION.get(url, timeout=60, stream=True)
        response.raise_for_status()

        data = bytearray()

        for chunk in response.iter_content(65536):
            data.extend(chunk)

            if len(data) > MAX_PDF_SIZE:
                return None

        # Many sites return an HTML page instead of the file
        if not data.startswith(b"%PDF"):
            return None

        return bytes(data)

    except Exception as error:
        logging.warning("PDF download failed: %s", error)
        return None


# Text printed at the top and bottom of every PDF
PDF_BRAND_TEXT = "جنوب | علم و فناوری"
PDF_FOOTER_TEXT = "تهیه‌شده برای کانال جنوب"
LOGO_FILE = "logo.png"


def translate_long(text):
    return " ".join(
        translate_to_persian(chunk)
        for chunk in split_for_translation(clean_text(text))
    )


def render_pdf(content, base_url=None):
    """Put content into the channel design (logo, font, background)."""
    from weasyprint import HTML
    from weasyprint.text.fonts import FontConfiguration
    from weasyprint.urls import URLFetcher

    def data_url(path, mime):
        with open(path, "rb") as file:
            return f"data:{mime};base64," + base64.b64encode(file.read()).decode()

    font_css = ""

    for weight, file_name in (
        (400, "Graphik_Arabic.otf"),
        (500, "Graphik_Arabic_Medium.otf"),
        (700, "Graphik_Arabic_Bold.otf")
    ):
        path = os.path.join("fonts", file_name)

        if os.path.exists(path):
            font_css += (
                "@font-face {font-family: 'Graphik Arabic';"
                f"font-weight: {weight}; src: url('{data_url(path, 'font/otf')}');}}"
            )
        else:
            logging.warning("Font file missing: %s", path)

    logo = ""

    if os.path.exists(LOGO_FILE):
        logo = f'<img class="logo" src="{data_url(LOGO_FILE, "image/png")}">'

    page = f"""<html dir="rtl" lang="fa"><meta charset="utf-8"><style>
{font_css}
@page {{
  size: A4; margin: 0;
  background:
    radial-gradient(circle at 95% 5%, #8b6fe0 0%, rgba(139,111,224,0) 40%),
    radial-gradient(circle at 5% 95%, #6b3fb5 0%, rgba(107,63,181,0) 40%),
    #0c1033;
}}
.footer {{ position: fixed; bottom: 0.6cm; left: 0; right: 0;
           text-align: center; font-size: 9pt; color: #b9bbdd; }}
.sheet {{ padding: 1.5cm; box-decoration-break: clone; }}
body {{ font-family: 'Graphik Arabic', 'Noto Naskh Arabic', sans-serif; line-height: 2;
        text-align: right; color: #f2f3ff; margin: 0; }}
.glass {{ background: rgba(255,255,255,0.09);
          border: 1px solid rgba(255,255,255,0.25);
          border-radius: 14px; padding: 14px 20px; margin-bottom: 14px; }}
.brand .logo {{ height: 38px; vertical-align: middle; margin-left: 12px; }}
.brand {{ font-size: 14pt; }}
h1, h2 {{ font-weight: 700; }}
.brand {{ font-weight: 500; }}
h1 {{ font-size: 22pt; line-height: 1.7; margin: 22px 6px; }}
h2 {{ font-size: 13pt; margin: 0 0 6px; color: #c9b8ff; }}
.cards {{ display: flex; gap: 10px; }}
.cards .glass {{ flex: 1; font-size: 10pt; }}
.small {{ font-size: 9pt; color: #b9bbdd; overflow-wrap: anywhere; }}
a {{ color: #c9b8ff; }}

img, table {{ max-width: 100%; height: auto; }}
.article {{ overflow-wrap: anywhere; }}
</style>
<div class="footer">{PDF_FOOTER_TEXT}</div>
<div class="sheet">
<div class="glass brand">{logo}{PDF_BRAND_TEXT}</div>
{content}
</div>"""

    return HTML(
        string=page,
        base_url=base_url,
        url_fetcher=URLFetcher(
            timeout=20,
            allowed_protocols=["http", "https", "data"]
        )
    ).write_pdf(font_config=FontConfiguration())


def make_summary_pdf(item):
    """Persian summary sheet: paper abstract or a short news excerpt."""
    try:
        is_paper = item["type"] == "paper"
        description = item.get("description", "")

        if not is_paper:
            description = shorten(description, 400)

        title = html.escape(translate_to_persian(item["title"]))
        body = html.escape(translate_long(description))
        heading = "چکیده" if is_paper else "خلاصه‌ی خبر"
        authors = html.escape(item.get("authors", ""))

        content = f"""<h1>{title}</h1>
<div class="cards">
<div class="glass"><h2>منبع</h2><bdi>{html.escape(item["source"])}</bdi></div>
<div class="glass"><h2>تاریخ</h2><bdi>{html.escape(str(item.get("date", "")) or "—")}</bdi></div>
<div class="glass"><h2>حوزه</h2>{html.escape(item["category"])}</div>
</div>
{f'<div class="glass"><h2>{heading}</h2>{body}</div>' if body else ""}
{f'<div class="glass"><h2>نویسندگان</h2><bdi>{authors}</bdi></div>' if authors else ""}
<div class="glass small"><a href="{html.escape(item["url"], quote=True)}">مشاهده‌ی متن اصلی</a><br>
<bdi>{html.escape(item["url"])}</bdi><br>ترجمه‌ی ماشینی</div>"""

        return render_pdf(content)

    except Exception as error:
        logging.warning("PDF creation failed: %s", error)
        return None


def build_pdf(item):
    """Return (item, pdf bytes) or (item, None)."""
    pdf = None
    item = open_arxiv_version(item)

    if is_permitted(item["url"]) or can_attach_pdf(item):
        # Whole-page printing only suits arXiv papers (keeps formulas).
        # News pages get the clean channel design: article and images only.
        if item.get("source") == "arXiv":
            pdf = make_layout_pdf(item)
        else:
            pdf = make_page_pdf(item)

    if not pdf:
        pdf = make_summary_pdf(item)

    return item, pdf


def attach_pdf(item, pdf, message_id):
    """Send the PDF. If that fails, remove the post too."""
    caption = (
        f"📄 {shorten(item['title'], 300)}\n"
        f"👥 {shorten(item.get('authors', ''), 200)}\n"
        f"⚖️ {(item.get('license') or item.get('source', '')).upper()}\n"
        f"{item['url']}"
    )

    name = re.sub(r"[^A-Za-z0-9]+", "_", item["title"]).strip("_")[:60]

    try:
        telegram_request(
            "sendDocument",
            data={
                "chat_id": CHANNEL_ID,
                "caption": caption[:1000],
                "reply_parameters": json.dumps({"message_id": message_id})
            },
            files={
                "document": (f"{name or 'article'}.pdf", pdf, "application/pdf")
            }
        )

    except Exception:
        telegram_request(
            "deleteMessage",
            data={"chat_id": CHANNEL_ID, "message_id": message_id}
        )
        raise


# =====================================================
# TELEGRAM MESSAGES
# =====================================================

def build_message(item):
    title = shorten(
        translate_to_persian(item["title"]),
        150
    )

    description = shorten(
        translate_to_persian(item.get("description", "")),
        220
    )

    category = html.escape(item["category"])
    source = html.escape(item["source"])
    date = html.escape(str(item.get("date", "")))

    if item["type"] in ("news", "university"):
        heading = "📰 <b>خبر دانشگاهی و فناوری</b>"
        link_label = "مشاهده خبر اصلی"
        footer = "🌐 <b>جنوب | اخبار علم و فناوری</b>"
    else:
        heading = "📚 <b>مقاله علمی و پژوهشی</b>"
        link_label = "مشاهده مقاله"
        footer = "🌐 <b>جنوب | پژوهش و فناوری</b>"

    message = (
        f"{heading}\n"
        "━━━━━━━━━━━━━━\n"
        f"📌 <b>{html.escape(title)}</b>\n\n"
    )

    if description:
        label = "📝 <b>چکیده:</b>\n" if item["type"] == "paper" else "📝 "
        message += (
            f"{label}{html.escape(description)}\n\n"
        )

    if item["type"] == "paper":
        authors = shorten(item.get("authors", ""), 90)
        journal = shorten(item.get("journal", ""), 70)

        if authors:
            message += (
                f"👥 <b>نویسندگان:</b> "
                f"{html.escape(authors)}\n"
            )

        if journal:
            message += (
                f"🏛 <b>نشریه:</b> "
                f"{html.escape(journal)}\n"
            )

    message += (
        f"🏷 <b>حوزه:</b> {category}\n"
        f"🔎 <b>منبع:</b> {source}\n"
        f"📅 <b>تاریخ:</b> {date}\n\n"
        f"🔗 <a href=\"{html.escape(item['url'], quote=True)}\">"
        f"{link_label}</a>\n"
    )

    if pdf_link(item):
        message += (
            f"📄 <a href=\"{html.escape(pdf_link(item), quote=True)}\">"
            "PDF اصلی (انگلیسی)</a>\n"
        )

    message += (
        "━━━━━━━━━━━━━━\n"
        f"{footer}"
    )

    return message


# =====================================================
# TELEGRAM API
# =====================================================

def telegram_request(method, data=None, files=None):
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
        except requests.ConnectionError:
            if attempt == 3:
                raise
            time.sleep(10)
            continue

        try:
            result = response.json()
        except Exception:
            result = {}

        if response.ok and result.get("ok"):
            return result

        if response.status_code == 429 and attempt < 3:
            wait = result.get("parameters", {}).get("retry_after", 10)
            time.sleep(wait + 1)
            continue

        break

    raise RuntimeError(f"Telegram API error: {result}")


def send_text(message):
    return telegram_request(
        "sendMessage",
        data={
            "chat_id": CHANNEL_ID,
            "text": message[:4000],
            "parse_mode": "HTML",
            "disable_web_page_preview": True
        }
    )


def send_photo(photo, caption):
    return telegram_request(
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


# =====================================================
# PUBLISH ITEM
# =====================================================

def publish_item(item):
    message = build_message(item)
    pdf_item, pdf = build_pdf(item)

    if not pdf:
        logging.warning("Skipped, no PDF: %s", item["title"])
        return False

    image_url = item.get("image", "")

    if not image_url and not item.get("skip_page_image"):
        image_url = extract_page_image(
            item.get("url", "")
        )

    if image_url:
        photo = download_image(image_url)

        if photo:
            try:
                result = send_photo(photo, message)
                logging.info(
                    "Photo published: %s",
                    item["title"]
                )
            except Exception as error:
                logging.warning(
                    "Photo sending failed: %s",
                    error
                )

            else:
                attach_pdf(pdf_item, pdf, result["result"]["message_id"])
                return True

    try:
        result = send_text(message)

        logging.info(
            "Text published: %s",
            item["title"]
        )

        attach_pdf(pdf_item, pdf, result["result"]["message_id"])
        return True

    except Exception as error:
        logging.error(
            "Telegram publishing failed: %s",
            error
        )

        return False


# =====================================================
# MAIN
# =====================================================

def safe_fetch(function):
    try:
        return function()

    except Exception as error:
        logging.warning("%s failed: %s", function.__name__, error)
        return []


def main():
    if not BOT_TOKEN or not CHANNEL_ID:
        raise RuntimeError(
            "BOT_TOKEN or CHANNEL_ID is missing."
        )

    logging.info("Jonob Science Bot v6.0 started.")

    published = load_published()

    all_items = []

    # NEWS
    logging.info("Collecting university and technology news...")
    all_items.extend(safe_fetch(fetch_university_news))
    all_items.extend(safe_fetch(fetch_news))

    # OPEN RESEARCH DATABASES
    logging.info("Collecting papers from arXiv...")
    all_items.extend(safe_fetch(fetch_arxiv))

    logging.info("Collecting papers from OpenAlex...")
    all_items.extend(safe_fetch(fetch_openalex))

    logging.info("Collecting papers from Crossref...")
    all_items.extend(safe_fetch(fetch_crossref))

    logging.info("Collecting papers from PubMed...")
    all_items.extend(safe_fetch(fetch_pubmed))

    logging.info("Collecting papers from Europe PMC...")
    all_items.extend(safe_fetch(fetch_europe_pmc))

    logging.info("Collecting papers from DOAJ...")
    all_items.extend(safe_fetch(fetch_doaj))

    # OPTIONAL DATABASES
    all_items.extend(safe_fetch(fetch_semantic_scholar))
    all_items.extend(safe_fetch(fetch_core))
    all_items.extend(safe_fetch(fetch_ieee))
    all_items.extend(safe_fetch(fetch_springer))
    all_items.extend(safe_fetch(fetch_scopus))

    logging.info(
        "Total collected before filtering: %s",
        len(all_items)
    )

    # Keep everything, so old items can fill empty slots
    everything = remove_duplicates(all_items, {})
    all_items = [i for i in everything if i["id"] not in published]

    logging.info("New (unpublished) items: %s", len(all_items))

    all_items.sort(
        key=lambda item: str(item.get("date", "")),
        reverse=True
    )

    selected = limit_items(all_items)

    logging.info(
        "Selected for publishing: %s",
        len(selected)
    )

    successful = 0

    for item in selected:
        if successful >= MAX_POSTS_PER_RUN:
            break

        try:
            if publish_item(item):
                published.pop(item["id"], None)
                published[item["id"]] = None
                published[title_id(item["title"])] = None
                successful += 1

            time.sleep(3)

        except Exception as error:
            logging.error(
                "Publish error: %s",
                error
            )

    save_published(published)

    logging.info(
        "Jonob finished. Published: %s",
        successful
    )


if __name__ == "__main__":
    main()
