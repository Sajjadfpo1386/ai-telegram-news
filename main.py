import os
import re
import json
import time
import html
import requests
import feedparser
import xml.etree.ElementTree as ET

from datetime import datetime, timedelta, timezone


# =====================================================
# JONOB NEWS BOT
# Electrical Engineering | Computer Engineering
# Artificial Intelligence | Robotics
# =====================================================

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHANNEL_ID = os.environ["CHANNEL_ID"]

DB_FILE = "published.json"

MAX_NEWS_PER_RUN = int(os.getenv("MAX_NEWS_PER_RUN", "10"))
DAYS_BACK = int(os.getenv("DAYS_BACK", "7"))

MAILTO = os.getenv("CONTACT_EMAIL", "")

OPENALEX_API_KEY = os.getenv("OPENALEX_API_KEY", "")
SEMANTIC_SCHOLAR_API_KEY = os.getenv("SEMANTIC_SCHOLAR_API_KEY", "")
IEEE_API_KEY = os.getenv("IEEE_API_KEY", "")
SPRINGER_API_KEY = os.getenv("SPRINGER_API_KEY", "")
CORE_API_KEY = os.getenv("CORE_API_KEY", "")

HEADERS = {
    "User-Agent": "JonobResearchBot/1.0"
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
# ذخیره اخبار منتشرشده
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

            time.sleep(1.2)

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
# ارسال به تلگرام
# =====================================================

def send_telegram(text, photo_url=None):

    base = f"https://api.telegram.org/bot{BOT_TOKEN}/"

    if photo_url:

        response = requests.post(
            base + "sendPhoto",

            data={
                "chat_id": CHANNEL_ID,
                "photo": photo_url,
                "caption": text[:1024]
            },

            timeout=45
        )

        result = response.json()

        if not result.get("ok"):

            print("Photo sending failed; sending text instead.")

            send_telegram(text)

    else:

        response = requests.post(
            base + "sendMessage",

            data={
                "chat_id": CHANNEL_ID,
                "text": text,
                "disable_web_page_preview": True
            },

            timeout=30
        )

        result = response.json()

        if not result.get("ok"):

            raise RuntimeError(
                result.get("description", "Telegram send failed")
            )


# =====================================================
# بازسازی چکیده OpenAlex
# =====================================================

def extract_abstract_openalex(inverted):

    if not isinstance(inverted, dict):

        return ""

    words = {}

    for word, positions in inverted.items():

        for pos in positions:

            words[pos] = word

    return " ".join(
        words[i] for i in sorted(words)
    )


# =====================================================
# افزودن نتیجه به فهرست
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
    image=""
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

        "image": image

    })


# =====================================================
# دریافت اخبار RSS
# =====================================================

def fetch_rss(results):

    for source, feed_url in RSS_SOURCES.items():

        try:

            response = requests.get(
                feed_url,
                headers=HEADERS,
                timeout=25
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

                media = entry.get("media_thumbnail", [])

                if media:

                    image = media[0].get("url", "")

                if not image:

                    for enclosure in entry.get("enclosures", []):

                        if "image" in enclosure.get("type", ""):

                            image = enclosure.get(
                                "href",
                                enclosure.get("url", "")
                            )

                            break

                add_result(
                    results,
                    source,
                    title,
                    summary,
                    link,
                    image=image
                )

        except Exception as error:

            print(f"[RSS] {source}:", error)


# =====================================================
# دریافت مقالات OpenAlex
# =====================================================

def fetch_openalex(results):

    base = "https://api.openalex.org/works"

    since = (
        datetime.now(timezone.utc)
        - timedelta(days=DAYS_BACK)
    ).date().isoformat()

    for category, terms in CATEGORIES.items():

        query = terms[0]

        try:

            params = {

                "search": query,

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

            if MAILTO:

                params["mailto"] = MAILTO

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

                location = work.get("primary_location") or {}

                source_obj = location.get("source") or {}

                publisher = (
                    source_obj.get("display_name")
                    or "OpenAlex"
                )

                doi = work.get("doi") or ""

                url = doi or work.get("id", "")

                abstract = extract_abstract_openalex(
                    work.get("abstract_inverted_index")
                )

                add_result(

                    results,

                    "OpenAlex / " + publisher,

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
# دریافت مقالات Crossref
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

            if MAILTO:

                params["mailto"] = MAILTO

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

            time.sleep(1.2)

        except Exception as error:

            print(f"[Crossref] {category}:", error)


# =====================================================
# دریافت مقالات PubMed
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

                "https://eutils.ncbi.nlm.nih.gov/"
                "entrez/eutils/esearch.fcgi",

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

                "https://eutils.ncbi.nlm.nih.gov/"
                "entrez/eutils/efetch.fcgi",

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

                url = (
                    f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
                )

                add_result(

                    results,

                    "PubMed",

                    title,

                    abstract,

                    url,

                    ", ".join(authors),

                    date

                )

            time.sleep(0.4)

        except Exception as error:

            print("[PubMed]:", error)


# =====================================================
# Semantic Scholar - نیازمند API Key
# =====================================================

def fetch_semantic_scholar(results):

    if not SEMANTIC_SCHOLAR_API_KEY:

        print("[Semantic Scholar] API Key تنظیم نشده است.")

        return

    for category, terms in CATEGORIES.items():

        try:

            response = requests.get(

                "https://api.semanticscholar.org/"
                "graph/v1/paper/search",

                params={

                    "query": terms[0],

                    "limit": 10,

                    "fields":
                        "title,abstract,authors,year,"
                        "externalIds,url"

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
# IEEE Xplore - نیازمند API Key
# =====================================================

def fetch_ieee(results):

    if not IEEE_API_KEY:

        print("[IEEE Xplore] API Key تنظیم نشده است.")

        return

    for category, terms in CATEGORIES.items():

        try:

            response = requests.get(

                "https://ieeexploreapi.ieee.org/"
                "api/v1/search/articles",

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
# Springer Nature - نیازمند API Key
# =====================================================

def fetch_springer(results):

    if not SPRINGER_API_KEY:

        print("[Springer] API Key تنظیم نشده است.")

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
# CORE - نیازمند API Key
# =====================================================

def fetch_core(results):

    if not CORE_API_KEY:

        print("[CORE] API Key تنظیم نشده است.")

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
# آماده‌سازی و انتشار مقاله
# =====================================================

def publish_item(item):

    title, abstract = translate_pair(

        item["title"],

        item["abstract"]

    )

    if not title:

        title = item["title"]

    if not abstract:

        abstract = (
            "چکیده در اطلاعات عمومی این رکورد موجود نیست."
        )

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

        f"{item['category']}\n"

        f"📄 مقاله پژوهشی جدید\n\n"

        f"📌 {title}\n\n"

        f"📝 چکیده:\n{abstract}\n\n"

        f"👨‍🔬 نویسندگان: {authors[:350]}\n"

        f"📅 تاریخ: {date}\n"

        f"🏛️ پایگاه: {item['source']}\n"

        f"🔖 DOI: {doi}\n"

        f"🔗 مقاله اصلی:\n{item['url']}\n\n"

        f"━━━━━━━━━━━━━━\n"

        f"🌐 @jonobnewschannel"

    )

    send_telegram(

        message,

        photo_url=item.get("image") or None

    )


# =====================================================
# اجرای اصلی ربات
# =====================================================

def main():

    published = load_published()

    results = []

    print("شروع دریافت اخبار و مقالات جنوب")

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

    print(
        "تعداد مقالات و اخبار جدید:",
        len(candidates)
    )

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

            time.sleep(2)

        except Exception as error:

            print("خطای انتشار:", error)

            time.sleep(2)

    print("پایان اجرا")

    print("تعداد منتشرشده:", count)


if __name__ == "__main__":

    main()
