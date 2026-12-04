import os
import re
import json
import time
import html
import logging
import hashlib
import requests
import feedparser
import xml.etree.ElementTree as ET

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup


# =========================================================
# JONOB SCIENCE BOT
# VERSION 8.0
# =========================================================

PROJECT_NAME = "Jonob Science Bot"
VERSION = "8.0"

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
CHANNEL_ID = os.getenv("CHANNEL_ID", "@jonobnewschannel").strip() or "@jonobnewschannel"

CONTACT_EMAIL = os.getenv("CONTACT_EMAIL", "").strip()

OPENALEX_API_KEY = os.getenv("OPENALEX_API_KEY", "").strip()
SEMANTIC_SCHOLAR_API_KEY = os.getenv(
    "SEMANTIC_SCHOLAR_API_KEY", ""
).strip()

CORE_API_KEY = os.getenv("CORE_API_KEY", "").strip()
IEEE_API_KEY = os.getenv("IEEE_API_KEY", "").strip()
SPRINGER_API_KEY = os.getenv("SPRINGER_API_KEY", "").strip()
ELSEVIER_API_KEY = os.getenv("ELSEVIER_API_KEY", "").strip()

DATA_DIR = "data"
PUBLISHED_FILE = "published.json"

# University news receives the highest publishing priority.
MAX_POSTS_PER_RUN = 8
MAX_UNIVERSITY_NEWS_PER_RUN = 6
MAX_GENERAL_NEWS_PER_CATEGORY = 1
MAX_PAPERS_PER_CATEGORY = 1
MAX_FEED_ENTRIES = 30
MAX_NEWS_AGE_DAYS = 30

REQUEST_TIMEOUT = 25
TELEGRAM_DELAY = 2

MAX_DESCRIPTION_LENGTH = 450

os.makedirs(DATA_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

logger = logging.getLogger(PROJECT_NAME)

SESSION = requests.Session()

SESSION.headers.update({
    "User-Agent": (
        "JonobScienceBot/7.0 "
        "EducationalResearchBot "
        "(contact: {})".format(CONTACT_EMAIL or "not-provided")
    )
})


# =========================================================
# CATEGORIES
# =========================================================

CATEGORIES = {
    "برق": [
        "electrical engineering",
        "electronics",
        "electronic engineering",
        "power system",
        "power electronics",
        "electrical power",
        "smart grid",
        "microgrid",
        "semiconductor",
        "integrated circuit",
        "analog circuit",
        "digital circuit",
        "signal processing",
        "communication system",
        "wireless communication",
        "antenna",
        "electromagnetic",
        "control system",
        "electric motor",
        "battery technology",
        "energy storage",
        "photovoltaic",
        "solar cell",
        "high voltage",
        "circuit design",
        "VLSI",
    ],

    "مهندسی کامپیوتر": [
        "computer engineering",
        "computer science",
        "software engineering",
        "computer architecture",
        "operating system",
        "database",
        "computer network",
        "cybersecurity",
        "network security",
        "distributed system",
        "cloud computing",
        "edge computing",
        "processor",
        "microprocessor",
        "GPU",
        "CPU",
        "programming language",
        "software development",
        "data structure",
        "algorithm",
        "quantum computing",
        "computer vision",
        "natural language processing",
    ],

    "هوش مصنوعی": [
        "artificial intelligence",
        "machine learning",
        "deep learning",
        "neural network",
        "large language model",
        "LLM",
        "generative AI",
        "generative artificial intelligence",
        "transformer model",
        "reinforcement learning",
        "computer vision",
        "natural language processing",
        "AI model",
        "AI agent",
        "multimodal AI",
        "diffusion model",
        "foundation model",
        "speech recognition",
        "intelligent system",
    ],

    "رباتیک": [
        "robotics",
        "robot",
        "humanoid robot",
        "autonomous robot",
        "mobile robot",
        "robot arm",
        "robotic arm",
        "robot manipulation",
        "robot navigation",
        "swarm robotics",
        "drone",
        "unmanned aerial vehicle",
        "UAV",
        "autonomous vehicle",
        "motion planning",
        "robot control",
        "human robot interaction",
        "robot perception",
        "robot learning",
        "soft robotics",
    ],
}


# =========================================================
# NEWS RSS SOURCES
# =========================================================

NEWS_FEEDS = [
    # Official university news and research feeds.
    {"name": "MIT News", "url": "https://news.mit.edu/rss/feed", "university": True},
    {"name": "MIT Artificial Intelligence", "url": "https://news.mit.edu/rss/topic/artificial-intelligence2", "university": True},
    {"name": "MIT Robotics", "url": "https://news.mit.edu/rss/topic/robotics", "university": True},
    {"name": "Harvard Gazette", "url": "https://news.harvard.edu/gazette/feed/", "university": True},
    {"name": "Stanford News", "url": "https://news.stanford.edu/rss/index.xml", "university": True},
    {"name": "Oxford News", "url": "https://www.ox.ac.uk/news/rss.xml", "university": True},
    {"name": "Cambridge News", "url": "https://www.cam.ac.uk/news/feed", "university": True},
    {"name": "UC Berkeley News", "url": "https://news.berkeley.edu/feed/", "university": True},
    {"name": "ETH Zurich News", "url": "https://ethz.ch/en/news-and-events/eth-news/news.rss", "university": True},
    {"name": "Yale News", "url": "https://news.yale.edu/rss.xml", "university": True},
    {"name": "Carnegie Mellon News", "url": "https://www.cmu.edu/news/feeds/news.rss", "university": True},
    {"name": "University of Washington News", "url": "https://www.washington.edu/news/feed/", "university": True},
    {"name": "UCLA News", "url": "https://newsroom.ucla.edu/rss.xml", "university": True},
    {"name": "Cornell Chronicle", "url": "https://news.cornell.edu/taxonomy/term/14242/feed", "university": True},
    {"name": "Georgia Tech News", "url": "https://news.gatech.edu/rss/all", "university": True},
    {"name": "Purdue University News", "url": "https://www.purdue.edu/newsroom/feed/", "university": True},
    {"name": "University of Texas at Austin News", "url": "https://news.utexas.edu/feed/", "university": True},
    {"name": "University of Wisconsin-Madison News", "url": "https://news.wisc.edu/feed/", "university": True},
    {"name": "Technical University of Munich", "url": "https://www.tum.de/news.rss", "university": True},
    {"name": "RWTH Aachen News", "url": "https://www.rwth-aachen.de/cms/root/Die-RWTH/Aktuell/~uma/Pressemitteilungen/lidx/1/?rss=1&dateid=1", "university": True},
    {"name": "KU Leuven News", "url": "https://nieuws.kuleuven.be/en/latest-news/RSS", "university": True},
    {"name": "Lund University News", "url": "https://www.lunduniversity.lu.se/news/rss", "university": True},
    {"name": "Heidelberg University News", "url": "https://backend.uni-heidelberg.de/en/newsroom/3007/all/feed.xml", "university": True},
    {"name": "Penn State News", "url": "https://www.psu.edu/news/rss/rss.xml", "university": True},
    {"name": "Northwestern Now", "url": "https://news.northwestern.edu/feeds/allStories", "university": True},
    {"name": "Arizona State University News", "url": "https://news.asu.edu/rss", "university": True},
    {"name": "University of Illinois News", "url": "https://news.illinois.edu/feed/", "university": True},
    {"name": "IEEE Spectrum", "url": "https://spectrum.ieee.org/feeds/feed.rss"},
    {"name": "ScienceDaily Electronics", "url": "https://www.sciencedaily.com/rss/matter_energy/electronics.xml"},
    {"name": "ScienceDaily Artificial Intelligence", "url": "https://www.sciencedaily.com/rss/computers_math/artificial_intelligence.xml"},
    {"name": "ScienceDaily Robotics", "url": "https://www.sciencedaily.com/rss/computers_math/robotics.xml"},
    {"name": "NASA News", "url": "https://www.nasa.gov/feed/"},
    {"name": "TechXplore Robotics", "url": "https://techxplore.com/rss-feed/robotics/"},
    {"name": "TechXplore Technology", "url": "https://techxplore.com/rss-feed/"},
    {"name": "National Science Foundation", "url": "https://new.nsf.gov/rss/rss_www_news.xml"},
]


# =========================================================
# RESEARCH SEARCH TERMS
# =========================================================

RESEARCH_QUERIES = {
    "برق": (
        '"electrical engineering" OR electronics OR '
        '"power systems" OR "signal processing"'
    ),

    "مهندسی کامپیوتر": (
        '"computer engineering" OR "computer science" OR '
        '"software engineering" OR "computer architecture"'
    ),

    "هوش مصنوعی": (
        '"artificial intelligence" OR "machine learning" OR '
        '"deep learning" OR "large language model"'
    ),

    "رباتیک": (
        'robotics OR "autonomous robot" OR '
        '"robot manipulation" OR "robot learning"'
    ),
}


# =========================================================
# GENERAL HELPERS
# =========================================================

def clean_text(value):
    if not value:
        return ""

    value = html.unescape(str(value))

    soup = BeautifulSoup(value, "html.parser")

    value = soup.get_text(" ", strip=True)

    value = re.sub(r"\s+", " ", value)

    return value.strip()


def make_id(url, title):
    source = url or title

    return hashlib.sha256(
        source.encode("utf-8")
    ).hexdigest()


def parse_date(value):
    if not value:
        return datetime.now(timezone.utc).isoformat()
    raw = str(value).strip()
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except Exception:
        try:
            parsed = parsedate_to_datetime(raw)
        except Exception:
            return datetime.now(timezone.utc).isoformat()
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()


def get_json(url, params=None, headers=None):
    try:
        response = SESSION.get(
            url,
            params=params,
            headers=headers,
            timeout=REQUEST_TIMEOUT
        )

        response.raise_for_status()

        return response.json()

    except Exception as error:
        logger.warning("GET JSON failed [%s]: %s", url, error)

        return None


def get_text(url, params=None):
    try:
        response = SESSION.get(
            url,
            params=params,
            timeout=REQUEST_TIMEOUT
        )

        response.raise_for_status()

        return response.text

    except Exception as error:
        logger.warning("GET failed [%s]: %s", url, error)

        return None


def classify_category(title, description=""):
    text = (
        str(title) + " " + str(description)
    ).lower()

    scores = {}

    for category, keywords in CATEGORIES.items():

        score = 0

        for keyword in keywords:

            if keyword.lower() in text:
                score += 1

        scores[category] = score

    best_category = max(
        scores,
        key=scores.get
    )

    if scores[best_category] == 0:
        return None

    return best_category


def is_relevant(title, description=""):
    return classify_category(title, description) is not None


def load_published():
    if not os.path.exists(PUBLISHED_FILE):
        return []

    try:
        with open(
            PUBLISHED_FILE,
            "r",
            encoding="utf-8"
        ) as file:
            data = json.load(file)

            if isinstance(data, list):
                return data

            return []

    except Exception as error:
        logger.warning("Could not read published.json: %s", error)

        return []


def save_published(items):
    try:
        with open(
            PUBLISHED_FILE,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                items[-10000:],
                file,
                ensure_ascii=False,
                indent=2
            )

    except Exception as error:
        logger.error("Could not save published.json: %s", error)


# =========================================================
# TRANSLATION
# =========================================================

def translate_text(text):
    if not text:
        return ""

    text = str(text).strip()

    if not text:
        return ""

    try:
        response = SESSION.get(
            "https://translate.googleapis.com/translate_a/single",
            params={
                "client": "gtx",
                "sl": "auto",
                "tl": "fa",
                "dt": "t",
                "q": text[:4000],
            },
            timeout=15
        )

        response.raise_for_status()

        result = response.json()

        translated = "".join(
            part[0]
            for part in result[0]
            if part and part[0]
        )

        if translated:
            return translated.strip()

    except Exception as error:
        logger.warning("Google translation failed: %s", error)

    try:
        response = SESSION.get(
            "https://api.mymemory.translated.net/get",
            params={
                "q": text[:450],
                "langpair": "en|fa",
            },
            timeout=15
        )

        response.raise_for_status()

        result = response.json()

        translated = result.get(
            "responseData", {}
        ).get("translatedText", "")

        if translated:
            return html.unescape(translated).strip()

    except Exception as error:
        logger.warning("MyMemory translation failed: %s", error)

    return text


# =========================================================
# NORMALIZE ARTICLE
# =========================================================

def create_item(
    title,
    description,
    url,
    source,
    item_type,
    category=None,
    date=None,
    image=None,
    authors=None,
    journal=None,
    university=False
):
    title = clean_text(title)
    description = clean_text(description)

    if not title or not url:
        return None

    if not category:
        category = classify_category(
            title,
            description
        )

    if not category:
        return None

    return {
        "id": make_id(url, title),
        "title": title,
        "description": description[:MAX_DESCRIPTION_LENGTH],
        "url": url,
        "source": source,
        "type": item_type,
        "category": category,
        "date": parse_date(date),
        "image": image,
        "authors": authors or "",
        "journal": journal or "",
        "university": bool(university),
    }


# =========================================================
# NEWS RSS COLLECTOR
# =========================================================

def fetch_news():
    logger.info("Collecting university and technology news...")

    all_items = []

    for feed_info in NEWS_FEEDS:

        name = feed_info["name"]
        url = feed_info["url"]

        logger.info("Reading news source: %s", name)

        try:
            response = SESSION.get(
                url,
                timeout=REQUEST_TIMEOUT
            )

            response.raise_for_status()

            feed = feedparser.parse(response.content)

            if not feed.entries:
                logger.warning(
                    "No RSS entries found: %s",
                    name
                )

                continue

            for entry in feed.entries[:MAX_FEED_ENTRIES]:

                title = entry.get("title", "")

                description = (
                    entry.get("summary", "")
                    or entry.get("description", "")
                )

                article_url = entry.get("link", "")

                date = (
                    entry.get("published", "")
                    or entry.get("updated", "")
                )

                image = None

                if entry.get("media_content"):

                    image = entry["media_content"][0].get(
                        "url"
                    )

                if not image and entry.get("media_thumbnail"):

                    image = entry["media_thumbnail"][0].get(
                        "url"
                    )

                if not image:

                    soup = BeautifulSoup(
                        description,
                        "html.parser"
                    )

                    image_tag = soup.find("img")

                    if image_tag:
                        image = image_tag.get("src")

                        if image:
                            image = urljoin(
                                article_url,
                                image
                            )

                item = create_item(
                    title=title,
                    description=description,
                    url=article_url,
                    source=name,
                    item_type="news",
                    date=date,
                    image=image,
                    university=feed_info.get("university", False)
                )

                if item:
                    all_items.append(item)

        except Exception as error:
            logger.warning(
                "RSS source failed [%s]: %s",
                name,
                error
            )

        time.sleep(0.3)

    university_count = sum(1 for item in all_items if item.get("university"))
    logger.info(
        "Collected %s news items (%s from universities)",
        len(all_items),
        university_count
    )

    return all_items


# =========================================================
# ARXIV
# =========================================================

def fetch_arxiv():
    logger.info("Collecting papers from arXiv...")

    all_items = []

    url = "https://export.arxiv.org/api/query"

    for category, query in RESEARCH_QUERIES.items():

        try:
            params = {
                "search_query": (
                    "all:" + query
                ),
                "start": 0,
                "max_results": 8,
                "sortBy": "submittedDate",
                "sortOrder": "descending",
            }

            response = SESSION.get(
                url,
                params=params,
                timeout=REQUEST_TIMEOUT
            )

            response.raise_for_status()

            root = ET.fromstring(response.text)

            namespace = {
                "atom": "http://www.w3.org/2005/Atom"
            }

            entries = root.findall(
                "atom:entry",
                namespace
            )

            for entry in entries:

                title = entry.findtext(
                    "atom:title",
                    default="",
                    namespaces=namespace
                )

                summary = entry.findtext(
                    "atom:summary",
                    default="",
                    namespaces=namespace
                )

                link = entry.find(
                    "atom:id",
                    namespace
                )

                article_url = (
                    link.text.strip()
                    if link is not None
                    else ""
                )

                published = entry.findtext(
                    "atom:published",
                    default="",
                    namespaces=namespace
                )

                authors = []

                for author in entry.findall(
                    "atom:author",
                    namespace
                ):

                    author_name = author.findtext(
                        "atom:name",
                        default="",
                        namespaces=namespace
                    )

                    if author_name:
                        authors.append(author_name)

                item = create_item(
                    title=title,
                    description=summary,
                    url=article_url,
                    source="arXiv",
                    item_type="paper",
                    category=category,
                    date=published,
                    authors=", ".join(authors)
                )

                if item:
                    all_items.append(item)

            time.sleep(1)

        except Exception as error:
            logger.warning(
                "arXiv failed for %s: %s",
                category,
                error
            )

    return all_items


# =========================================================
# OPENALEX
# =========================================================

def fetch_openalex():
    logger.info("Collecting papers from OpenAlex...")

    all_items = []

    url = "https://api.openalex.org/works"

    for category, query in RESEARCH_QUERIES.items():

        try:
            params = {
                "search": query,
                "sort": "publication_date:desc",
                "per-page": 8,
            }

            if OPENALEX_API_KEY:
                params["api_key"] = OPENALEX_API_KEY

            if CONTACT_EMAIL:
                params["mailto"] = CONTACT_EMAIL

            data = get_json(url, params=params)

            if not data:
                continue

            for work in data.get("results", []):

                title = work.get("title", "")

                abstract = ""

                inverted = work.get(
                    "abstract_inverted_index"
                )

                if inverted:

                    words = {}

                    for word, positions in inverted.items():

                        for position in positions:
                            words[position] = word

                    abstract = " ".join(
                        words[index]
                        for index in sorted(words)
                    )

                article_url = (
                    work.get("doi")
                    or work.get("id")
                    or ""
                )

                if article_url.startswith("https://doi.org/"):
                    pass

                elif article_url:
                    article_url = (
                        "https://doi.org/" + article_url
                    )

                authors = []

                for authorship in work.get(
                    "authorships", []
                )[:5]:

                    author = authorship.get(
                        "author", {}
                    ).get("display_name")

                    if author:
                        authors.append(author)

                item = create_item(
                    title=title,
                    description=abstract,
                    url=article_url,
                    source="OpenAlex",
                    item_type="paper",
                    category=category,
                    date=work.get("publication_date"),
                    authors=", ".join(authors),
                    journal=(
                        work.get("primary_location", {})
                        .get("source", {})
                        .get("display_name", "")
                    )
                )

                if item:
                    all_items.append(item)

        except Exception as error:
            logger.warning(
                "OpenAlex failed for %s: %s",
                category,
                error
            )

        time.sleep(0.5)

    return all_items


# =========================================================
# CROSSREF
# =========================================================

def fetch_crossref():
    logger.info("Collecting papers from Crossref...")

    all_items = []

    url = "https://api.crossref.org/works"

    for category, query in RESEARCH_QUERIES.items():

        try:
            params = {
                "query": query,
                "filter": "type:journal-article",
                "sort": "published",
                "order": "desc",
                "rows": 8,
            }

            if CONTACT_EMAIL:
                params["mailto"] = CONTACT_EMAIL

            data = get_json(url, params=params)

            if not data:
                continue

            records = (
                data.get("message", {})
                .get("items", [])
            )

            for record in records:

                title_list = record.get("title", [])

                title = (
                    title_list[0]
                    if title_list
                    else ""
                )

                abstract = record.get(
                    "abstract", ""
                )

                doi = record.get("DOI", "")

                article_url = (
                    "https://doi.org/" + doi
                    if doi
                    else record.get("URL", "")
                )

                date_parts = (
                    record.get("published", {})
                    .get("date-parts", [[]])[0]
                )

                date = ""

                if date_parts:
                    date = "-".join(
                        str(part)
                        for part in date_parts
                    )

                authors = []

                for author in record.get(
                    "author", []
                )[:5]:

                    name = " ".join(
                        part
                        for part in [
                            author.get("given", ""),
                            author.get("family", "")
                        ]
                        if part
                    )

                    if name:
                        authors.append(name)

                journal_list = record.get(
                    "container-title", []
                )

                journal = (
                    journal_list[0]
                    if journal_list
                    else ""
                )

                item = create_item(
                    title=title,
                    description=abstract,
                    url=article_url,
                    source="Crossref",
                    item_type="paper",
                    category=category,
                    date=date,
                    authors=", ".join(authors),
                    journal=journal
                )

                if item:
                    all_items.append(item)

        except Exception as error:
            logger.warning(
                "Crossref failed for %s: %s",
                category,
                error
            )

        time.sleep(0.5)

    return all_items


# =========================================================
# PUBMED
# Uses standard XML parser; BeautifulSoup XML parser is not
# required.
# =========================================================

def fetch_pubmed():
    logger.info("Collecting papers from PubMed...")

    all_items = []

    search_url = (
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    )

    summary_url = (
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
    )

    for category, query in RESEARCH_QUERIES.items():

        try:
            search_params = {
                "db": "pubmed",
                "term": query,
                "retmax": 6,
                "sort": "date",
                "retmode": "json",
            }

            search_data = get_json(
                search_url,
                params=search_params
            )

            if not search_data:
                continue

            ids = (
                search_data.get("esearchresult", {})
                .get("idlist", [])
            )

            if not ids:
                continue

            summary_params = {
                "db": "pubmed",
                "id": ",".join(ids),
                "retmode": "json",
            }

            summary_data = get_json(
                summary_url,
                params=summary_params
            )

            if not summary_data:
                continue

            records = summary_data.get(
                "result", {}
            )

            for article_id in ids:

                record = records.get(article_id, {})

                title = record.get("title", "")

                article_url = (
                    "https://pubmed.ncbi.nlm.nih.gov/"
                    + article_id
                    + "/"
                )

                authors = []

                for author in record.get(
                    "authors", []
                )[:5]:

                    name = author.get("name")

                    if name:
                        authors.append(name)

                journal = record.get(
                    "fulljournalname", ""
                )

                date = record.get(
                    "pubdate", ""
                )

                item = create_item(
                    title=title,
                    description="",
                    url=article_url,
                    source="PubMed",
                    item_type="paper",
                    category=category,
                    date=date,
                    authors=", ".join(authors),
                    journal=journal
                )

                if item:
                    all_items.append(item)

        except Exception as error:
            logger.warning(
                "PubMed failed for %s: %s",
                category,
                error
            )

        time.sleep(0.5)

    return all_items


# =========================================================
# EUROPE PMC
# =========================================================

def fetch_europe_pmc():
    logger.info("Collecting papers from Europe PMC...")

    all_items = []

    url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"

    for category, query in RESEARCH_QUERIES.items():

        try:
            params = {
                "query": query,
                "format": "json",
                "pageSize": 6,
                "sort": "FIRST_PDATE_D desc",
            }

            data = get_json(url, params=params)

            if not data:
                continue

            for record in data.get("resultList", {}).get(
                "result", []
            ):

                title = record.get("title", "")

                pmid = record.get("pmid")

                doi = record.get("doi")

                if pmid:
                    article_url = (
                        "https://pubmed.ncbi.nlm.nih.gov/"
                        + pmid
                        + "/"
                    )

                elif doi:
                    article_url = "https://doi.org/" + doi

                else:
                    article_url = record.get("id", "")

                item = create_item(
                    title=title,
                    description=record.get("abstractText", ""),
                    url=article_url,
                    source="Europe PMC",
                    item_type="paper",
                    category=category,
                    date=record.get("firstPublicationDate"),
                    journal=record.get("journalTitle", "")
                )

                if item:
                    all_items.append(item)

        except Exception as error:
            logger.warning(
                "Europe PMC failed for %s: %s",
                category,
                error
            )

        time.sleep(0.5)

    return all_items


# =========================================================
# SEMANTIC SCHOLAR (OPTIONAL API KEY)
# =========================================================

def fetch_semantic_scholar():
    if not SEMANTIC_SCHOLAR_API_KEY:
        logger.info(
            "Semantic Scholar skipped: API key not configured"
        )
        return []

    logger.info("Collecting papers from Semantic Scholar...")

    all_items = []

    url = "https://api.semanticscholar.org/graph/v1/paper/search"

    headers = {
        "x-api-key": SEMANTIC_SCHOLAR_API_KEY
    }

    for category, query in RESEARCH_QUERIES.items():

        try:
            params = {
                "query": query,
                "limit": 6,
                "fields": (
                    "title,abstract,url,year,"
                    "publicationDate,authors,venue"
                ),
            }

            data = get_json(
                url,
                params=params,
                headers=headers
            )

            if not data:
                continue

            for record in data.get("data", []):

                authors = [
                    author.get("name", "")
                    for author in record.get("authors", [])[:5]
                ]

                item = create_item(
                    title=record.get("title", ""),
                    description=record.get("abstract", ""),
                    url=record.get("url", ""),
                    source="Semantic Scholar",
                    item_type="paper",
                    category=category,
                    date=record.get("publicationDate"),
                    authors=", ".join(authors),
                    journal=record.get("venue", "")
                )

                if item:
                    all_items.append(item)

        except Exception as error:
            logger.warning(
                "Semantic Scholar failed for %s: %s",
                category,
                error
            )

        time.sleep(1)

    return all_items


# =========================================================
# CORE (OPTIONAL API KEY)
# =========================================================

def fetch_core():
    if not CORE_API_KEY:
        logger.info("CORE skipped: API key not configured")
        return []

    logger.info("Collecting papers from CORE...")

    all_items = []

    url = "https://api.core.ac.uk/v3/search/works"

    headers = {
        "Authorization": "Bearer " + CORE_API_KEY
    }

    for category, query in RESEARCH_QUERIES.items():

        try:
            data = get_json(
                url,
                params={
                    "q": query,
                    "limit": 6,
                },
                headers=headers
            )

            if not data:
                continue

            for record in data.get("results", []):

                title = record.get("title", "")

                article_url = (
                    record.get("downloadUrl")
                    or record.get("sourceFulltextUrls", [""])[0]
                    or ""
                )

                if not article_url:
                    article_url = record.get("id", "")

                item = create_item(
                    title=title,
                    description=record.get("abstract", ""),
                    url=article_url,
                    source="CORE",
                    item_type="paper",
                    category=category,
                    date=record.get("publishedDate"),
                )

                if item:
                    all_items.append(item)

        except Exception as error:
            logger.warning(
                "CORE failed for %s: %s",
                category,
                error
            )

        time.sleep(0.5)

    return all_items


# =========================================================
# OPTIONAL SOURCES STATUS
# =========================================================

def log_optional_sources():
    optional = {
        "Semantic Scholar": SEMANTIC_SCHOLAR_API_KEY,
        "CORE": CORE_API_KEY,
        "IEEE Xplore": IEEE_API_KEY,
        "Springer Nature": SPRINGER_API_KEY,
        "Elsevier": ELSEVIER_API_KEY,
    }

    for name, key in optional.items():

        if key:
            logger.info("%s API key configured", name)

        else:
            logger.info("%s API skipped: no API key", name)


# =========================================================
# COLLECT ALL ITEMS
# =========================================================

def collect_all_items():

    all_items = []

    collectors = [
        ("News RSS", fetch_news),
        ("arXiv", fetch_arxiv),
        ("OpenAlex", fetch_openalex),
        ("Crossref", fetch_crossref),
        ("PubMed", fetch_pubmed),
        ("Europe PMC", fetch_europe_pmc),
        ("Semantic Scholar", fetch_semantic_scholar),
        ("CORE", fetch_core),
    ]

    for name, collector in collectors:

        try:
            logger.info("Starting collector: %s", name)

            result = collector()

            if result:
                all_items.extend(result)

            logger.info(
                "%s returned %s items",
                name,
                len(result or [])
            )

        except Exception:
            logger.exception(
                "Collector crashed: %s",
                name
            )

    # Remove duplicates within this run.
    unique = {}

    for item in all_items:

        if not item:
            continue

        unique[item["id"]] = item

    all_items = list(unique.values())

    logger.info(
        "Total unique collected items: %s",
        len(all_items)
    )

    return all_items


# =========================================================
# FILTER ALREADY PUBLISHED ITEMS
# =========================================================

def filter_new_items(items, published):

    published_set = set(published)

    new_items = []

    for item in items:

        # Older bot versions sometimes stored raw URLs instead of hashes.
        if item.get("id") in published_set or item.get("url") in published_set:
            continue

        new_items.append(item)

    return new_items


# =========================================================
# SORT ITEMS
# =========================================================

def sort_items(items):

    def date_key(item):
        try:
            return datetime.fromisoformat(
                item["date"].replace("Z", "+00:00")
            )
        except Exception:
            return datetime.min.replace(
                tzinfo=timezone.utc
            )

    return sorted(
        items,
        key=date_key,
        reverse=True
    )


# =========================================================
# SELECT POSTS
# =========================================================

def select_posts(items):
    """Prioritize official university news, then other news and papers."""
    now = datetime.now(timezone.utc)
    fresh_items = []

    for item in items:
        try:
            item_date = datetime.fromisoformat(
                item.get("date", "").replace("Z", "+00:00")
            )
            if item_date.tzinfo is None:
                item_date = item_date.replace(tzinfo=timezone.utc)
            if (now - item_date).total_seconds() / 86400 > MAX_NEWS_AGE_DAYS:
                continue
        except Exception:
            pass
        fresh_items.append(item)

    university_news = sort_items([
        x for x in fresh_items
        if x.get("type") == "news" and x.get("university")
    ])
    general_news = sort_items([
        x for x in fresh_items
        if x.get("type") == "news" and not x.get("university")
    ])
    papers = sort_items([
        x for x in fresh_items if x.get("type") == "paper"
    ])

    selected = []
    selected_ids = set()

    def add_items(collection, limit, category_limit=None, max_per_source=None):
        counts = {}
        source_counts = {}
        added = 0
        for item in collection:
            if len(selected) >= MAX_POSTS_PER_RUN or added >= limit:
                break
            item_id = item.get("id")
            if item_id in selected_ids:
                continue
            category = item.get("category", "")
            if category_limit is not None and counts.get(category, 0) >= category_limit:
                continue
            source = item.get("source", "")
            if max_per_source is not None and source_counts.get(source, 0) >= max_per_source:
                continue
            selected.append(item)
            selected_ids.add(item_id)
            counts[category] = counts.get(category, 0) + 1
            source_counts[source] = source_counts.get(source, 0) + 1
            added += 1

    # Limit each university feed to two posts per run for source diversity.
    add_items(
        university_news,
        MAX_UNIVERSITY_NEWS_PER_RUN,
        max_per_source=2
    )
    add_items(
        general_news,
        MAX_POSTS_PER_RUN - len(selected),
        MAX_GENERAL_NEWS_PER_CATEGORY
    )
    add_items(
        papers,
        MAX_POSTS_PER_RUN - len(selected),
        MAX_PAPERS_PER_CATEGORY
    )
    return sort_items(selected)[:MAX_POSTS_PER_RUN]


# =========================================================
# TELEGRAM MESSAGE FORMAT
# =========================================================

def build_message(item):

    if item["type"] == "paper":
        type_label = "📚 مقاله علمی"

    else:
        type_label = "📰 خبر"

    title_fa = translate_text(
        item["title"]
    )

    description_fa = translate_text(
        item["description"]
    )

    if len(description_fa) > MAX_DESCRIPTION_LENGTH:
        description_fa = (
            description_fa[:MAX_DESCRIPTION_LENGTH].rsplit(
                " ",
                1
            )[0]
            + "..."
        )

    lines = [
        "🔬 <b>جنوب | دانش و فناوری</b>",
        "",
        type_label,
        *(
            ["🏛 <b>اخبار دانشگاهی</b>"]
            if item.get("university")
            else []
        ),
        "📂 دسته: <b>{}</b>".format(
            html.escape(item["category"])
        ),
        "",
        "🔹 <b>{}</b>".format(
            html.escape(title_fa)
        ),
    ]

    if description_fa:
        lines.extend([
            "",
            html.escape(description_fa)
        ])

    if item.get("authors"):
        lines.extend([
            "",
            "✍️ نویسندگان: {}".format(
                html.escape(item["authors"][:250])
            )
        ])

    if item.get("journal"):
        lines.append(
            "📖 نشریه: {}".format(
                html.escape(item["journal"][:150])
            )
        )

    lines.extend([
        "",
        "🌐 منبع: {}".format(
            html.escape(item["source"])
        ),
        "",
        '🔗 <a href="{}">مشاهده مطلب اصلی</a>'.format(
            html.escape(item["url"], quote=True)
        ),
        "",
        "#جنوب #دانش_و_فناوری"
    ])

    if item["category"] == "برق":
        lines.append("#مهندسی_برق")

    elif item["category"] == "مهندسی کامپیوتر":
        lines.append("#مهندسی_کامپیوتر")

    elif item["category"] == "هوش مصنوعی":
        lines.append("#هوش_مصنوعی")

    elif item["category"] == "رباتیک":
        lines.append("#رباتیک")

    if item["type"] == "paper":
        lines.append("#مقاله_علمی")
    else:
        lines.append("#اخبار")

    return "\n".join(lines)


# =========================================================
# TELEGRAM API
# =========================================================

def telegram_request(method, data=None, files=None):

    if not BOT_TOKEN or not CHANNEL_ID:
        logger.error(
            "BOT_TOKEN or CHANNEL_ID is missing"
        )
        return None

    url = (
        "https://api.telegram.org/bot"
        + BOT_TOKEN
        + "/"
        + method
    )

    try:
        response = requests.post(
            url,
            data=data,
            files=files,
            timeout=60
        )

        result = response.json()

        if not result.get("ok"):
            logger.error(
                "Telegram API error: %s",
                result
            )
            return None

        return result

    except Exception as error:
        logger.error(
            "Telegram request failed: %s",
            error
        )

        return None


def send_text(message):

    return telegram_request(
        "sendMessage",
        data={
            "chat_id": CHANNEL_ID,
            "text": message,
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        }
    )


def send_photo(image_url, caption):

    if not image_url:
        return None

    if len(caption) > 1024:
        return None

    return telegram_request(
        "sendPhoto",
        data={
            "chat_id": CHANNEL_ID,
            "photo": image_url,
            "caption": caption,
            "parse_mode": "HTML",
        }
    )


def publish_item(item):

    message = build_message(item)

    image_url = item.get("image")

    result = None

    if image_url:

        result = send_photo(
            image_url,
            message
        )

    if not result:

        result = send_text(message)

    return result


# =========================================================
# MAIN
# =========================================================

def main():

    logger.info(
        "%s v%s started.",
        PROJECT_NAME,
        VERSION
    )

    if not BOT_TOKEN:
        logger.error("BOT_TOKEN is missing.")
        return

    if not CHANNEL_ID:
        logger.error("CHANNEL_ID is missing.")
        return

    log_optional_sources()

    published = load_published()

    logger.info(
        "Previously published items: %s",
        len(published)
    )

    all_items = collect_all_items()

    new_items = filter_new_items(
        all_items,
        published
    )

    logger.info(
        "New unpublished items: %s",
        len(new_items)
    )

    selected = select_posts(new_items)

    logger.info(
        "Selected items for publishing: %s",
        len(selected)
    )

    if not selected:
        logger.info(
            "No new relevant items to publish."
        )
        return

    published_ids = list(published)

    success_count = 0

    for item in selected:

        logger.info(
            "Publishing [%s] [%s]: %s",
            item["type"],
            item["category"],
            item["title"]
        )

        result = publish_item(item)

        if result:

            published_ids.append(
                item["id"]
            )

            success_count += 1

            logger.info(
                "Published successfully: %s",
                item["title"]
            )

        else:

            logger.warning(
                "Publishing failed: %s",
                item["title"]
            )

        save_published(published_ids)

        time.sleep(TELEGRAM_DELAY)

    logger.info(
        "Publishing finished. Successful: %s / %s",
        success_count,
        len(selected)
    )


# =========================================================
# ENTRY POINT
# =========================================================

if __name__ == "__main__":

    try:
        main()

    except Exception:
        logger.exception(
            "Fatal error in Jonob Science Bot"
        )
