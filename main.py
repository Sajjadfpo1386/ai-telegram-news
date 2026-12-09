#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
South / Jonob Research News Bot
ربات انتشار خودکار اخبار علمی/دانشگاهی و مقالات پژوهشی در کانال تلگرام.
"""

import hashlib
import html
import json
import logging
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

import feedparser
import requests

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("jonob-bot")


# --------------------------------------------------------------------------
# تنظیمات
# --------------------------------------------------------------------------
def env(name, default=""):
    return (os.getenv(name) or default).strip()


BOT_TOKEN = env("BOT_TOKEN")
CHANNEL_ID = env("CHANNEL_ID")
CONTACT_EMAIL = env("CONTACT_EMAIL")
DRY_RUN = env("DRY_RUN", "0") in ("1", "true", "yes")

OPENALEX_API_KEY = env("OPENALEX_API_KEY")
SEMANTIC_SCHOLAR_API_KEY = env("SEMANTIC_SCHOLAR_API_KEY")
IEEE_API_KEY = env("IEEE_API_KEY")
SPRINGER_API_KEY = env("SPRINGER_API_KEY")
CORE_API_KEY = env("CORE_API_KEY")

MAX_POSTS = int(env("MAX_POSTS", "8") or 8)
MAX_AGE_HOURS = int(env("MAX_AGE_HOURS", "72") or 72)
TIME_BUDGET = int(env("TIME_BUDGET", "330") or 330)  # ثانیه

STATE_FILE = Path("published.json")
UA = "JonobResearchNewsBot/1.0 (research news bot; contact: %s)" % (CONTACT_EMAIL or "noreply@example.com")

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": UA, "Accept": "*/*"})


# --------------------------------------------------------------------------
# موضوعات و کلیدواژه‌ها
# --------------------------------------------------------------------------
TOPICS = {
    "مهندسی برق": [
        "electrical engineering", "power system", "power electronics", "electric machine",
        "electric vehicle", "voltage", "smart grid", "microgrid", "high voltage",
        "control system", "signal processing", "antenna", "microwave", "telecommunication",
        "renewable energy", "photovoltaic", "wind turbine", "battery", "energy storage",
        "wireless power", "semiconductor", "circuit", "amplifier", "sensor network",
    ],
    "مهندسی کامپیوتر": [
        "computer engineering", "computer science", "software engineering", "algorithm",
        "computer network", "network security", "cybersecurity", "database", "operating system",
        "computer architecture", "distributed system", "cloud computing", "edge computing",
        "parallel computing", "quantum computing", "embedded system", "compiler",
        "blockchain", "internet of things", "iot", "federated learning",
    ],
    "هوش مصنوعی": [
        "artificial intelligence", "machine learning", "deep learning", "neural network",
        "large language model", "language model", "llm", "transformer", "computer vision",
        "natural language processing", "nlp", "reinforcement learning", "generative model",
        "diffusion model", "graph neural", "foundation model", "explainable ai",
        "speech recognition", "recommender system", "data mining",
    ],
    "رباتیک": [
        "robot", "robotic", "robotics", "autonomous vehicle", "manipulator", "humanoid",
        "drone", "uav", "unmanned aerial", "slam", "actuator", "exoskeleton",
        "soft robot", "swarm robot", "motion planning", "grasping", "teleoperation",
        "legged robot", "quadruped", "ros ", "robot operating system",
    ],
}


def detect_topics(text):
    t = (text or "").lower()
    hits = []
    for topic, kws in TOPICS.items():
        score = sum(1 for k in kws if k in t)
        if score:
            hits.append((score, topic))
    hits.sort(key=lambda x: x[0], reverse=True)
    return [h[1] for h in hits[:2]]


# --------------------------------------------------------------------------
# ابزارهای عمومی
# --------------------------------------------------------------------------
TAG_RE = re.compile(r"<[^>]+>")


def clean_text(s, limit=None):
    if not s:
        return ""
    s = str(s)
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s, flags=re.S | re.I)
    s = TAG_RE.sub(" ", s)
    s = html.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    if limit and len(s) > limit:
        s = s[:limit].rsplit(" ", 1)[0] + "…"
    return s


def trim(s, n):
    s = (s or "").strip()
    if len(s) <= n:
        return s
    return s[:n].rsplit(" ", 1)[0] + "…"


def article_id(url, title):
    u = re.sub(r"[?#].*$", "", (url or "")).strip().lower()
    if not u:
        u = (title or "").strip().lower()
    return hashlib.sha1(u.encode("utf-8")).hexdigest()[:16]


def parse_iso(s):
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], start=1)}


def parse_loose_date(s):
    if not s:
        return None
    s = str(s).strip()
    for fmt in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%B %Y", "%b %Y", "%Y"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
        except Exception:
            continue
    m = re.search(r"(\d{4})", s)
    if m:
        return datetime(int(m.group(1)), 1, 1, tzinfo=timezone.utc)
    return None


def make_article(source, title, summary, url, published=None, topics=None):
    title = clean_text(title)
    summary = clean_text(summary)
    url = (url or "").strip()
    if not title or not url:
        return None
    if not url.lower().startswith(("http://", "https://")):
        url = "https://doi.org/" + url.replace("https://doi.org/", "").strip()
    if not published:
        published = datetime.now(timezone.utc)
    return {
        "source": source,
        "title": title,
        "summary": summary,
        "url": url,
        "published": published,
        "topics": topics if topics is not None else detect_topics(title + " " + summary),
        "id": article_id(url, title),
    }


# --------------------------------------------------------------------------
# وضعیت انتشار (ضد تکرار)
# --------------------------------------------------------------------------
def load_state():
    if STATE_FILE.exists():
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                ids = data.get("ids") or []
            elif isinstance(data, list):
                ids = data
            else:
                ids = []
            return [str(x) for x in ids]
        except Exception as e:
            log.warning("خواندن published.json ناموفق بود: %s", e)
    return []


def save_state(state):
    if DRY_RUN:
        return
    state = state[-6000:]
    STATE_FILE.write_text(
        json.dumps({"ids": state}, ensure_ascii=False, indent=2), encoding="utf-8"
    )


# --------------------------------------------------------------------------
# منبع ۱: RSS
# --------------------------------------------------------------------------
RSS_FEEDS = [
    # (نام, آدرس, موضوع پیش‌فرض)
    ("NASA", "https://www.nasa.gov/feed/", []),
    ("Nature", "https://www.nature.com/nature.rss", []),
    ("IEEE Spectrum", "https://spectrum.ieee.org/feeds/feed.rss", ["مهندسی برق"]),
    ("arXiv cs.AI", "https://export.arxiv.org/rss/cs.AI", ["هوش مصنوعی"]),
    ("arXiv cs.LG", "https://export.arxiv.org/rss/cs.LG", ["هوش مصنوعی"]),
    ("arXiv cs.CV", "https://export.arxiv.org/rss/cs.CV", ["هوش مصنوعی"]),
    ("arXiv cs.CL", "https://export.arxiv.org/rss/cs.CL", ["هوش مصنوعی"]),
    ("arXiv cs.RO", "https://export.arxiv.org/rss/cs.RO", ["رباتیک"]),
    ("arXiv cs.AR", "https://export.arxiv.org/rss/cs.AR", ["مهندسی کامپیوتر"]),
    ("arXiv cs.NI", "https://export.arxiv.org/rss/cs.NI", ["مهندسی کامپیوتر"]),
    ("arXiv cs.SE", "https://export.arxiv.org/rss/cs.SE", ["مهندسی کامپیوتر"]),
    ("arXiv cs.CR", "https://export.arxiv.org/rss/cs.CR", ["مهندسی کامپیوتر"]),
    ("arXiv eess.SP", "https://export.arxiv.org/rss/eess.SP", ["مهندسی برق"]),
    ("arXiv eess.SY", "https://export.arxiv.org/rss/eess.SY", ["مهندسی برق"]),
    ("arXiv eess.AS", "https://export.arxiv.org/rss/eess.AS", ["مهندسی برق"]),
]


def _entry_date(entry):
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        tm = entry.get(key)
        if tm:
            try:
                return datetime(*tm[:6], tzinfo=timezone.utc)
            except Exception:
                pass
    return None


def fetch_rss(name, url, default_topics, since):
    out = []
    try:
        r = SESSION.get(url, timeout=25)
        r.raise_for_status()
        feed = feedparser.parse(r.content)
    except Exception as e:
        log.warning("RSS «%s» ناموفق: %s", name, e)
        return out

    for entry in feed.entries[:25]:
        published = _entry_date(entry)
        if published and published < since:
            continue
        title = entry.get("title", "")
        link = entry.get("link", "") or entry.get("id", "")
        summary = entry.get("summary", "") or entry.get("description", "")
        topics = list(default_topics)
        for t in detect_topics(title + " " + summary):
            if t not in topics:
                topics.append(t)
        art = make_article(name, title, summary, link, published, topics)
        if art:
            out.append(art)
    return out


def fetch_all_rss(since):
    out = []
    for name, url, defaults in RSS_FEEDS:
        out.extend(fetch_rss(name, url, defaults, since))
    return out


# --------------------------------------------------------------------------
# منبع ۲: OpenAlex
# --------------------------------------------------------------------------
OPENALEX_QUERIES = [
    "artificial intelligence",
    "robotics",
    "electrical engineering",
    "computer engineering",
    "machine learning",
]


def reconstruct_abstract(inv):
    if not inv:
        return ""
    pos = []
    for word, idxs in inv.items():
        for i in idxs or []:
            pos.append((i, word))
    pos.sort()
    return " ".join(w for _, w in pos)


def fetch_openalex(since):
    out = []
    date_from = since.strftime("%Y-%m-%d")
    for q in OPENALEX_QUERIES:
        params = {
            "search": q,
            "filter": f"from_publication_date:{date_from}",
            "sort": "publication_date:desc",
            "per-page": "6",
        }
        if CONTACT_EMAIL:
            params["mailto"] = CONTACT_EMAIL
        if OPENALEX_API_KEY:
            params["api_key"] = OPENALEX_API_KEY
        try:
            r = SESSION.get("https://api.openalex.org/works", params=params, timeout=25)
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            log.warning("OpenAlex «%s» ناموفق: %s", q, e)
            continue

        for w in data.get("results", []):
            title = w.get("title") or w.get("display_name") or ""
            loc = w.get("primary_location") or {}
            url = loc.get("landing_page_url") or w.get("doi") or w.get("id") or ""
            abstract = reconstruct_abstract(w.get("abstract_inverted_index"))
            art = make_article("OpenAlex", title, abstract, url,
                               parse_iso(w.get("publication_date")), None)
            if art:
                out.append(art)
    return out


# --------------------------------------------------------------------------
# منبع ۳: Crossref
# --------------------------------------------------------------------------
CROSSREF_QUERIES = ["artificial intelligence", "robotics", "electrical engineering", "computer engineering"]


def fetch_crossref(since):
    out = []
    for q in CROSSREF_QUERIES:
        params = {
            "query.bibliographic": q,
            "filter": f"from-pub-date:{since.strftime('%Y-%m-%d')},type:journal-article",
            "rows": "6",
            "sort": "published",
            "order": "desc",
            "select": "DOI,title,abstract,URL,published,container-title",
        }
        if CONTACT_EMAIL:
            params["mailto"] = CONTACT_EMAIL
        try:
            r = SESSION.get("https://api.crossref.org/works", params=params, timeout=25)
            r.raise_for_status()
            items = (r.json().get("message") or {}).get("items") or []
        except Exception as e:
            log.warning("Crossref «%s» ناموفق: %s", q, e)
            continue

        for it in items:
            title = (it.get("title") or [""])[0]
            abstract = it.get("abstract") or ""
            doi = it.get("DOI") or ""
            url = f"https://doi.org/{doi}" if doi else (it.get("URL") or "")
            pub = None
            parts = ((it.get("published") or {}).get("date-parts") or [[None]])[0]
            if parts and parts[0]:
                try:
                    pub = datetime(int(parts[0]),
                                   int(parts[1]) if len(parts) > 1 and parts[1] else 1,
                                   int(parts[2]) if len(parts) > 2 and parts[2] else 1,
                                   tzinfo=timezone.utc)
                except Exception:
                    pub = None
            art = make_article("Crossref", title, abstract, url, pub, None)
            if art:
                out.append(art)
    return out


# --------------------------------------------------------------------------
# منبع ۴: PubMed (E-utilities)
# --------------------------------------------------------------------------
PUBMED_TERMS = [
    '"artificial intelligence"[Title/Abstract]',
    '"robotics"[Title/Abstract]',
    '"electrical engineering"[Title/Abstract]',
    '"deep learning"[Title/Abstract]',
]


def _text(el):
    return "".join(el.itertext()).strip() if el is not None else ""


def _pubmed_date(art_el):
    for path in (".//ArticleDate", ".//JournalIssue/PubDate"):
        el = art_el.find(path)
        if el is None:
            continue
        y = _text(el.find("Year"))
        if not y:
            continue
        m = _text(el.find("Month"))
        d = _text(el.find("Day"))
        try:
            mi = int(m) if m.isdigit() else MONTHS.get(m[:3].title(), 1)
            di = int(d) if d.isdigit() else 1
            return datetime(int(y), mi, di, tzinfo=timezone.utc)
        except Exception:
            continue
    return None


def fetch_pubmed(since):
    out = []
    base = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
    common = {"db": "pubmed", "retmode": "json", "tool": "jonob_bot"}
    if CONTACT_EMAIL:
        common["email"] = CONTACT_EMAIL

    for term in PUBMED_TERMS:
        try:
            r = SESSION.get(base + "esearch.fcgi", timeout=25, params={
                **common, "term": term, "retmax": "5", "sort": "date",
                "datetype": "pdat",
                "mindate": since.strftime("%Y/%m/%d"),
                "maxdate": datetime.now(timezone.utc).strftime("%Y/%m/%d"),
            })
            r.raise_for_status()
            ids = ((r.json().get("esearchresult") or {}).get("idlist")) or []
            if not ids:
                continue

            r2 = SESSION.get(base + "efetch.fcgi", timeout=30, params={
                "db": "pubmed", "retmode": "xml", "id": ",".join(ids),
            })
            r2.raise_for_status()
            root = ET.fromstring(r2.content)
        except Exception as e:
            log.warning("PubMed «%s» ناموفق: %s", term, e)
            continue

        for art_el in root.findall(".//PubmedArticle"):
            pmid = _text(art_el.find(".//PMID"))
            title = _text(art_el.find(".//ArticleTitle"))
            abstract = " ".join(_text(a) for a in art_el.findall(".//Abstract/AbstractText"))
            url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else ""
            art = make_article("PubMed", title, abstract, url, _pubmed_date(art_el), None)
            if art:
                out.append(art)
    return out


# --------------------------------------------------------------------------
# منبع ۵ (اختیاری): Semantic Scholar
# --------------------------------------------------------------------------
def fetch_semantic_scholar(since):
    if not SEMANTIC_SCHOLAR_API_KEY:
        return []
    out = []
    headers = {"x-api-key": SEMANTIC_SCHOLAR_API_KEY}
    for q in ["artificial intelligence", "robotics", "electrical engineering"]:
        try:
            r = SESSION.get(
                "https://api.semanticscholar.org/graph/v1/paper/search",
                params={"query": q, "limit": 5,
                        "fields": "title,abstract,url,publicationDate,externalIds"},
                headers=headers, timeout=25,
            )
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            log.warning("Semantic Scholar «%s» ناموفق: %s", q, e)
            continue
        for p in data.get("data", []):
            url = p.get("url") or ""
            if not url:
                doi = (p.get("externalIds") or {}).get("DOI")
                url = f"https://doi.org/{doi}" if doi else ""
            art = make_article("Semantic Scholar", p.get("title"), p.get("abstract"),
                               url, parse_iso(p.get("publicationDate")), None)
            if art:
                out.append(art)
    return out


# --------------------------------------------------------------------------
# منبع ۶ (اختیاری): IEEE Xplore
# --------------------------------------------------------------------------
def fetch_ieee(since):
    if not IEEE_API_KEY:
        return []
    out = []
    year = datetime.now(timezone.utc).year
    for q in ["artificial intelligence", "robotics", "power systems"]:
        params = {
            "querytext": q, "apikey": IEEE_API_KEY, "max_records": 5,
            "sort_field": "publication_date", "sort_order": "desc",
            "start_year": max(since.year, year - 1), "end_year": year,
        }
        try:
            r = SESSION.get("https://ieeexploreapi.ieee.org/api/v1/search/articles",
                            params=params, timeout=25)
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            log.warning("IEEE «%s» ناموفق: %s", q, e)
            continue
        for a in data.get("articles", []):
            url = a.get("html_url") or a.get("pdf_url") or ""
            art = make_article("IEEE Xplore", a.get("article_title"), a.get("abstract"),
                               url, parse_loose_date(a.get("publication_date")), None)
            if art:
                out.append(art)
    return out


# --------------------------------------------------------------------------
# منبع ۷ (اختیاری): Springer Nature
# --------------------------------------------------------------------------
def fetch_springer(since):
    if not SPRINGER_API_KEY:
        return []
    out = []
    for q in ["artificial intelligence", "robotics", "electrical engineering"]:
        try:
            r = SESSION.get("https://api.springernature.com/meta/v2/json",
                            params={"q": f"keyword:{q}", "api_key": SPRINGER_API_KEY, "p": 5},
                            timeout=25)
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            log.warning("Springer «%s» ناموفق: %s", q, e)
            continue
        for rec in data.get("records", []):
            urls = rec.get("url") or []
            url = urls[0].get("value") if urls and isinstance(urls[0], dict) else ""
            art = make_article("Springer Nature", rec.get("title"), rec.get("abstract"),
                               url, parse_loose_date(rec.get("publicationDate")), None)
            if art:
                out.append(art)
    return out


# --------------------------------------------------------------------------
# منبع ۸ (اختیاری): CORE
# --------------
