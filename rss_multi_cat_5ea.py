import json, urllib.request, urllib.parse, xml.etree.ElementTree as ET, html as html_lib, trafilatura, datetime, time, os, feedparser, re, subprocess
from trafilatura.feeds import find_feed_urls
from playwright.sync_api import sync_playwright
from gtts import gTTS
from docx import Document

SEEN_URLS_FILE = r"C:\Users\jmac8\OneDrive\Documents\GitHub\Fact Extract\seen_urls.txt"
if not os.path.exists(SEEN_URLS_FILE):
    with open(SEEN_URLS_FILE, 'w') as f: f.write("")

# --- 1. DEFINE YOUR FEEDS & CATEGORIES ---
NEWS_SOURCES = {
    "Headlines": [
        "https://feeds.npr.org/1003/rss.xml",
        "https://rss.nytimes.com/services/xml/rss/nyt/World.xml",
        "http://www.politico.com/rss/politicopicks.xml",
        "http://feeds.bbci.co.uk/news/world/rss.xml",
        "https://www.cbsnews.com/latest/rss/main"
    ],
    "Tech": [
       "https://techcrunch.com/feed/",
        "http://www.engadget.com/rss-full.xml",
        "https://feeds.arstechnica.com/arstechnica/technology-lab",
        "https://feeds.feedburner.com/thenextweb",
        "https://rss.slashdot.org/Slashdot/slashdotMain"
    ],
    "Business and Finance": [
        "https://feeds.marketwatch.com/marketwatch/topstories",
        "https://www.investing.com/rss/121899.rss",
        "https://feeds.content.dowjones.io/public/rss/mw_realtimeheadlines",
        "https://feeds.finance.yahoo.com/rss/2.0/headline?s=yhoo,goog&region=US&lang=en-US",
        "https://investing.com/rss/news.rss",
        "https://cnbc.com/id/10000115/device/rss/rss.html"
    ],
    "Sports": [
        "https://www.espn.com/espn/rss/news",
        "http://feeds.bbci.co.uk/sport/rss.xml",
        "https://www.cbssports.com/rss/headlines/",
        "https://sports.yahoo.com/general/news/rss/",
        "https://feeds.feedburner.com/sportzwire/IlZkQmMNRf7"
    ],
    "Entertainment": [
        "https://variety.com/feed",
        "https://www.tmz.com/rss.xml",
        "https://screenrant.com/feed",
        "https://deadline.com/feed",
        "https://www.buzzfeed.com/tvandmovies.xml",
        "https://hollywoodreporter.com/feed"
    ],
    "Gaming": [
        "https://www.gamespot.com/feeds/mashup",
        "https://feeds.ign.com/ign/news",
        "https://www.pcgamer.com/rss/",
        "https://www.polygon.com/rss/index.xml",
        "https://www.gameinformer.com/news.xml"
    ]
}

ARCHIVE_FOLDER = r"C:\Users\jmac8\OneDrive\Documents\GitHub\Fact Extract\NewsArchive"
if not os.path.exists(ARCHIVE_FOLDER): os.makedirs(ARCHIVE_FOLDER)

SOURCE_DOCS_FOLDER = r"C:\Users\jmac8\OneDrive\Documents\GitHub\Fact Extract\SourceDocs"
if not os.path.exists(SOURCE_DOCS_FOLDER): os.makedirs(SOURCE_DOCS_FOLDER)


# --- 2. AI, BROWSER, & WORD FUNCTIONS ---
def extract_pro_intel(article_text, category):
    url = "http://127.0.0.1:11434/api/generate"
    prompt = f"Category: {category}. Analyze this news and provide a 4-sentence summary and 5 key facts:\n\n{article_text[:3000]}"
    payload = {"model": "llama3.1:70b-instruct-q8_0", "prompt": prompt, "stream": False}
    try:
        req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=900) as res:
            return json.loads(res.read().decode('utf-8'))['response']
    except: return "Analysis Error"

def get_content_with_browser(url):
    """Returns (raw_html, extracted_text, dom_title) for a URL."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            dom_title = page.evaluate("""() => {
                const pick = (sel, attr='content') => {
                    const el = document.querySelector(sel);
                    if (!el) return '';
                    return (attr ? el.getAttribute(attr) : el.textContent || '').trim();
                };
                try {
                    const scripts = document.querySelectorAll('script[type="application/ld+json"]');
                    for (const s of scripts) {
                        const raw = s.textContent || '';
                        const data = JSON.parse(raw);
                        const stack = Array.isArray(data) ? [...data] : [data];
                        while (stack.length) {
                            const node = stack.shift();
                            if (!node || typeof node !== 'object') continue;
                            if (typeof node.headline === 'string' && node.headline.trim().length > 10) {
                                return node.headline.trim();
                            }
                            if (Array.isArray(node['@graph'])) stack.push(...node['@graph']);
                        }
                    }
                } catch (_) {}
                return pick('meta[property="og:title"]')
                    || pick('meta[name="twitter:title"]')
                    || pick('article h1', null)
                    || pick('main h1', null)
                    || pick('h1', null)
                    || (document.title || '').trim();
            }""")
            raw_html = page.content()
            text = trafilatura.extract(raw_html)
            browser.close()
            return raw_html, text, (dom_title or "").strip()
    except Exception:
        return None, None, ""

PUBLISHER_SUFFIX_RE = re.compile(
    r'\s+(?:\||—|–|-|:)\s+(?:BBC News|BBC|CBS News|NPR|The New York Times|NYTimes|'
    r'Politico|TechCrunch|Engadget|Ars Technica|The Next Web|Slashdot|MarketWatch|'
    r'Investing\.com|CNBC|Yahoo Finance|Yahoo Sports|ESPN|CBS Sports|Variety|TMZ|'
    r'Screen ?Rant|Deadline|BuzzFeed|The Hollywood Reporter|Hollywood Reporter|'
    r'GameSpot|IGN|PC Gamer|Polygon|Game Informer)\s*$',
    re.IGNORECASE,
)

COMMON_CONNECTOR_WORDS = {
    "a", "an", "the", "of", "to", "in", "on", "at", "for", "with", "from", "by",
    "as", "is", "are", "was", "were", "be", "has", "have", "had", "after", "before",
    "over", "under", "about", "into", "that", "this", "its", "their", "his", "her",
    "not", "no", "but", "and", "or", "if", "will", "may", "can", "could", "would",
    "how", "why", "what", "when", "who",
}

SITE_ONLY_TITLES = {
    "bbc", "bbc news", "cbs news", "npr", "politico", "techcrunch", "engadget",
    "variety", "tmz", "screenrant", "screen rant", "deadline", "espn", "ign",
    "gamespot", "pc gamer", "polygon", "home", "news", "latest news", "breaking news",
}

def clean_publisher_suffix(title):
    if not title:
        return ""
    cleaned = re.sub(r'\s+', ' ', title).strip()
    cleaned = PUBLISHER_SUFFIX_RE.sub('', cleaned).strip()
    cleaned = cleaned.strip('"\'“” ')
    return cleaned

def is_bad_or_seo_title(title, url=""):
    if not title:
        return True
    cleaned = clean_publisher_suffix(title)
    lower = cleaned.lower()
    if len(cleaned) < 12 or lower in SITE_ONLY_TITLES:
        return True
    if lower.startswith(("http://", "https://", "http:", "https:")):
        return True
    if "?" in cleaned or "=" in cleaned or "&" in cleaned:
        return True
    if re.search(r'[A-Za-z0-9]{18,}', cleaned) and " " not in cleaned:
        return True
    words = [re.sub(r'[^a-z0-9]', '', w.lower()) for w in cleaned.split()]
    words = [w for w in words if w]
    if len(words) < 3:
        return True

    # Detect URL-slug style SEO keyword dumps (matching path tokens, no sentence glue).
    slug_tokens = set()
    if url:
        path = re.sub(r'\?.*$', '', re.sub(r'^https?://[^/]+', '', url))
        for seg in path.split('/'):
            seg = seg.replace('.html', '')
            if '-' in seg:
                for tok in re.split(r'[-_]+', seg):
                    if tok and not tok.isdigit() and len(tok) > 1:
                        slug_tokens.add(tok.lower())
    connector_count = sum(1 for w in words if w in COMMON_CONNECTOR_WORDS)
    title_case_ratio = sum(1 for w in cleaned.split() if w[:1].isupper()) / max(len(cleaned.split()), 1)
    if slug_tokens:
        overlap = sum(1 for w in words if w in slug_tokens) / max(len(words), 1)
        if overlap >= 0.85 and connector_count == 0 and len(words) >= 5:
            return True
    if len(words) >= 7 and connector_count == 0 and title_case_ratio >= 0.85:
        return True
    return False

def generate_clean_headline(article_text, report, category):
    url = "http://127.0.0.1:11434/api/generate"
    context = (report or article_text or "")[:1800]
    prompt = (
        f"Category: {category}. Write ONE normal, objective, AP-style news headline "
        "(6 to 14 words) summarizing this report. Do NOT include quotes, markdown, "
        "publisher names, colons at the end, URLs, or SEO keyword lists. Output ONLY the headline.\n\n"
        f"{context}"
    )
    payload = {"model": "llama3.1:70b-instruct-q8_0", "prompt": prompt, "stream": False}
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode('utf-8'),
            headers={'Content-Type': 'application/json'},
        )
        with urllib.request.urlopen(req, timeout=180) as res:
            raw = json.loads(res.read().decode('utf-8')).get('response', '')
            line = next((ln.strip() for ln in raw.splitlines() if ln.strip()), "")
            line = re.sub(r'^[*#"\'`\s]+|[*#"\'`\s]+$', '', line)
            line = clean_publisher_suffix(line)
            if 12 <= len(line) <= 130 and not line.lower().startswith(("http", "here is", "headline:")):
                return line
    except Exception:
        pass
    return ""

def derive_headline_from_report(report):
    if not report:
        return ""
    cleaned = re.sub(r'(?im)^here is .*?:\s*', '', report.strip())
    cleaned = re.sub(r'(?im)^\*{0,2}summary(?:\s*\([^)]*\))?\*{0,2}\s*:?\s*', '', cleaned.strip())
    cleaned = re.sub(r'\*\*|\*|#+', '', cleaned).strip()
    first_sentence = re.split(r'(?<=[.!?])\s+', cleaned, maxsplit=1)[0].strip()
    first_sentence = first_sentence.rstrip('. ')
    if len(first_sentence) > 95:
        first_sentence = first_sentence[:95].rsplit(' ', 1)[0].rstrip(' ,;:')
    return first_sentence

def get_safe_title(metadata, url, dom_title="", rss_title="", report="", article_text="", category=""):
    for candidate in (dom_title, getattr(metadata, 'title', None), rss_title):
        cleaned = clean_publisher_suffix(candidate or "")
        if cleaned and not is_bad_or_seo_title(cleaned, url):
            return cleaned

    generated = generate_clean_headline(article_text, report, category)
    if generated and not is_bad_or_seo_title(generated, url):
        return generated

    derived = derive_headline_from_report(report)
    if len(derived) >= 12:
        return derived

    return f"{category.title()} Update" if category else "News Update"

def is_trivia_or_quiz_article(url="", title="", text="", raw_html=""):
    """Returns True for trivia, quiz, crossword, Wordle, sudoku, riddle, or poll pages."""
    url_lower = (url or "").lower()
    if url_lower:
        path = re.sub(r'\?.*$', '', re.sub(r'^https?://[^/]+', '', url_lower))
        if re.search(
            r'(?:/|-|_)(?:quiz|quizzes|trivia|crossword|crosswords|wordle|sudoku|'
            r'riddles?|brain-?teasers?|personality-?test|polls?)(?:/|-|_|\.|$)',
            path,
        ):
            return True
        if any(
            phrase in path
            for phrase in (
                "test-your-knowledge",
                "how-well-do-you-know",
                "can-you-guess",
                "can-you-name",
            )
        ):
            return True

    title_str = (title or "").strip()
    if title_str:
        title_patterns = (
            r'\b(?:quiz|quizzes|trivia|crossword|crosswords|wordle|sudoku|brain\s*teaser|riddles?)\b',
            r'\btest your knowledge\b',
            r'\bhow well do you know\b',
            r'\bcan you (?:pass|score|get|name|guess|identify|beat)\b',
            r'\b(?:get|score)\s+\d+\s*/\s*\d+\b',
            r'\bonly true fans\b',
            r'\bwhich\s+.{2,40}\s+are you\b',
            r'\btake this (?:quiz|test)\b',
            r'\b(?:connections|wordle|strands)\s+hint\b',
        )
        if any(re.search(pat, title_str, re.IGNORECASE) for pat in title_patterns):
            return True

    if raw_html:
        html_sample = raw_html[:120000]
        html_patterns = (
            r'"@type"\s*:\s*"Quiz"',
            r'property="article:section"\s+content="(?:Quizzes|Trivia|Games)"',
            r'data-buzz-type="quiz"',
            r'>Quizzes<',
        )
        if any(re.search(pat, html_sample, re.IGNORECASE) for pat in html_patterns):
            return True

    if text:
        body_sample = text[:1500]
        body_patterns = (
            r'\btest your knowledge\b',
            r'\btake (?:this|the|our) (?:quiz|trivia)\b',
            r'\ba quiz has been prepared\b',
            r'\bassess (?:their|your) expertise in .{0,40}trivia\b',
            r'\binteractive quiz\b',
            r'\btrivia quiz\b',
            r'\bpersonality quiz\b',
        )
        if any(re.search(pat, body_sample, re.IGNORECASE) for pat in body_patterns):
            return True
        if len(re.findall(r'\b(?:quiz|trivia)\b', text[:800], re.IGNORECASE)) >= 2:
            return True

    return False

def clean_text_for_speech(text):
    if not text:
        return ""
    cleaned = text.replace("\\r\\n", " ").replace("\\n", " ")
    cleaned = re.sub(r'https?://\S+', '', cleaned)
    cleaned = re.sub(r'(?im)^here is .*?:\s*', '', cleaned)
    cleaned = re.sub(r'\*{1,3}|#{1,6}|`+', '', cleaned)
    cleaned = re.sub(r'(?m)^\s*[-*•]\s+', '', cleaned)
    cleaned = re.sub(r'\s+', ' ', cleaned)
    return cleaned.strip()

# --- 2B. AUTOMATIC 4-SOURCE "EXTRACT MORE FACTS" PIPELINE ---
DESKTOP_CHROME_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

SEARCH_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "has", "have",
    "had", "will", "would", "could", "should", "about", "into", "over", "under", "after",
    "before", "between", "through", "during", "without", "within", "along", "against", "among",
    "been", "being", "their", "there", "they", "them", "these", "those", "its", "his", "her",
    "she", "him", "who", "whom", "whose", "which", "what", "when", "where", "why", "how",
    "not", "but", "yet", "nor", "also", "more", "most", "some", "such", "only", "very", "just",
    "new", "says", "said", "report", "reports", "reported", "reportedly", "article", "news",
    "update", "fact", "extract", "summary", "check", "verify", "out", "off", "all", "any",
    "can", "may", "might", "did", "does", "done", "still", "than", "then", "now", "one", "two",
}

BLOCKED_SOCIAL_DOMAINS = {
    "youtube.com", "youtu.be", "tiktok.com", "instagram.com", "facebook.com",
    "x.com", "twitter.com", "reddit.com", "pinterest.com", "linkedin.com",
}

TRACKING_PARAM_PREFIXES = ("utm_", "fbclid", "gclid", "msclkid", "ref", "at_", "ocid")

VERDICT_LABELS = {
    "VERIFIED": "Verified",
    "MOSTLY_TRUE": "Mostly True",
    "MIXED_OR_MISLEADING": "Mixed / Misleading",
    "LIKELY_FALSE": "Likely False",
    "FALSE_OR_FABRICATED": "False / Fabricated",
    "UNVERIFIABLE": "Unverifiable",
}

STANCE_LABELS = {
    "PRIMARY": "Primary",
    "CONFIRMS": "Confirms",
    "CORROBORATES_WITH_NEW_DETAILS": "Corroborates + Adds Details",
    "PARTIALLY_AGREES": "Partially Agrees",
    "CONTRADICTS": "Contradicts / Denies",
    "INCONCLUSIVE": "Inconclusive",
    "UNRELATED_OR_INCONCLUSIVE": "Inconclusive",
}

def extract_direct_url(raw_link):
    trimmed = (raw_link or "").strip()
    try:
        parsed = urllib.parse.urlparse(trimmed)
        if "bing.com" in (parsed.hostname or "").lower() and parsed.query:
            qs = urllib.parse.parse_qs(parsed.query)
            target = (qs.get("url") or [""])[0]
            if target.startswith(("http://", "https://")):
                return target
    except Exception:
        pass
    return trimmed

def normalize_url_for_dedup(raw_url):
    direct = extract_direct_url(raw_url)
    try:
        parsed = urllib.parse.urlparse(direct)
        host = (parsed.hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        path = (parsed.path or "").lower().rstrip("/")
        kept = []
        if parsed.query:
            for pair in parsed.query.split("&"):
                key = pair.split("=", 1)[0].lower()
                if key and not any(key.startswith(pref) for pref in TRACKING_PARAM_PREFIXES):
                    kept.append(pair)
        kept.sort()
        base = f"{host}{path}" if host else direct.lower().rstrip("/")
        return f"{base}?{'&'.join(kept)}" if kept else base
    except Exception:
        return direct.lower().rstrip("/")

def extract_publisher(url, rss_source=""):
    if rss_source and rss_source.strip():
        return rss_source.strip()
    try:
        host = (urllib.parse.urlparse(url).hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        if host:
            return host.split(".")[0].capitalize()
    except Exception:
        pass
    return "Web Source"

def tokenize_topic_terms(text):
    cleaned = re.sub(r"['’]s\b", "", (text or "").lower())
    cleaned = re.sub(r"[^a-z0-9\s]", " ", cleaned)
    seen = set()
    out = []
    for tok in cleaned.split():
        if len(tok) >= 3 and tok not in SEARCH_STOPWORDS and tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out

def _parse_bing_rss_xml(xml_text, topic_tokens, exclude_norm):
    candidates = []
    try:
        root = ET.fromstring(xml_text)
    except Exception:
        return candidates
    topic_set = set(topic_tokens)
    required = 1 if len(topic_set) <= 2 else 2
    seen_local = set()

    for item in root.findall(".//item"):
        raw_title = (item.findtext("title") or "").strip()
        raw_link = (item.findtext("link") or "").strip()
        if not raw_title or not raw_link:
            continue
        direct_url = extract_direct_url(raw_link)
        if not direct_url.startswith(("http://", "https://")):
            continue
        dedup_key = normalize_url_for_dedup(direct_url)
        if dedup_key in exclude_norm or dedup_key in seen_local:
            continue
        host = (urllib.parse.urlparse(direct_url).hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        if any(host == d or host.endswith(f".{d}") for d in BLOCKED_SOCIAL_DOMAINS):
            continue

        raw_desc = item.findtext("description") or ""
        snippet = re.sub(r"<[^>]+>", " ", html_lib.unescape(raw_desc))
        snippet = re.sub(r"\s+", " ", snippet).strip()
        clean_title = clean_publisher_suffix(raw_title)

        if is_trivia_or_quiz_article(url=direct_url, title=clean_title, text=snippet):
            continue

        hay_tokens = set(tokenize_topic_terms(f"{clean_title} {snippet}"))
        matched = len(topic_set & hay_tokens)
        if matched < required:
            continue

        title_matches = len(topic_set & set(tokenize_topic_terms(clean_title)))
        ratio = matched / max(min(len(topic_set), 8), 1)
        agg_penalty = -0.35 if (host == "msn.com" or host.endswith(".msn.com")) else 0.25
        score = (ratio * 2.0) + (title_matches * 0.45) + agg_penalty

        rss_source = ""
        for child in item:
            tag = child.tag.lower()
            if tag.endswith("source") and child.text:
                rss_source = child.text.strip()
                break
        pub_date = (item.findtext("pubDate") or "").strip()

        seen_local.add(dedup_key)
        candidates.append({
            "title": clean_title or raw_title,
            "url": direct_url,
            "publisher": extract_publisher(direct_url, rss_source),
            "snippet": snippet,
            "published_date": pub_date,
            "relevance_score": score,
        })
    return candidates

def _fetch_rss_xml(url):
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": DESKTOP_CHROME_UA,
                "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except Exception:
        return ""

def search_related_articles(headline, article_text, exclude_urls, max_candidates=15):
    primary_terms = tokenize_topic_terms(headline)[:8]
    if not primary_terms:
        primary_terms = tokenize_topic_terms((article_text or "")[:500])[:8]
    if not primary_terms:
        return []

    secondary_terms = tokenize_topic_terms(f"{headline} {(article_text or '')[:400]}")[:7]
    queries = [" ".join(primary_terms)]
    sec_q = " ".join(secondary_terms)
    if sec_q and sec_q.lower() != queries[0].lower():
        queries.append(sec_q)

    exclude_norm = {normalize_url_for_dedup(u) for u in (exclude_urls or []) if u}
    topic_tokens = tokenize_topic_terms(f"{headline} {(article_text or '')[:300]}")[:14]
    collected = {}

    for q in queries:
        for offset in (1, 11):
            rss_url = f"https://www.bing.com/news/search?q={urllib.parse.quote(q)}&format=rss&count=25&first={offset}"
            xml_text = _fetch_rss_xml(rss_url)
            if not xml_text:
                continue
            for cand in _parse_bing_rss_xml(xml_text, topic_tokens, exclude_norm):
                key = normalize_url_for_dedup(cand["url"])
                if key not in collected:
                    collected[key] = cand
            if len(collected) >= max_candidates:
                break
        if len(collected) >= max_candidates:
            break

    if len(collected) < 6:
        for q in queries:
            web_url = f"https://www.bing.com/search?q={urllib.parse.quote(q)}&format=rss&count=20"
            xml_text = _fetch_rss_xml(web_url)
            if not xml_text:
                continue
            for cand in _parse_bing_rss_xml(xml_text, topic_tokens, exclude_norm):
                key = normalize_url_for_dedup(cand["url"])
                if key not in collected:
                    collected[key] = cand
            if len(collected) >= max_candidates:
                break

    sorted_cands = sorted(collected.values(), key=lambda c: c["relevance_score"], reverse=True)
    first_per_domain = []
    overflow = []
    used_hosts = set()
    for c in sorted_cands:
        host = (urllib.parse.urlparse(c["url"]).hostname or "").lower().removeprefix("www.")
        if host not in used_hosts:
            used_hosts.add(host)
            first_per_domain.append(c)
        else:
            overflow.append(c)
    return (first_per_domain + overflow)[:max_candidates]

def _extract_html_title(raw_html):
    if not raw_html:
        return ""
    for pat in (
        r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+name=["\']twitter:title["\'][^>]+content=["\']([^"\']+)["\']',
        r'<title[^>]*>([\s\S]*?)</title>',
    ):
        m = re.search(pat, raw_html[:100000], re.IGNORECASE)
        if m:
            val = re.sub(r"\s+", " ", html_lib.unescape(m.group(1))).strip()
            if val:
                return val
    return ""

def fetch_related_article(url):
    final_url = url
    raw_html = ""
    text = ""
    meta_title = ""
    meta_date = ""

    try:
        req = urllib.request.Request(url, headers={"User-Agent": DESKTOP_CHROME_UA})
        with urllib.request.urlopen(req, timeout=12) as resp:
            final_url = resp.geturl() or url
            raw_html = resp.read(1_500_000).decode("utf-8", errors="replace")
        text = trafilatura.extract(raw_html) or ""
        meta = trafilatura.extract_metadata(raw_html)
        if meta:
            meta_title = getattr(meta, "title", None) or ""
            meta_date = getattr(meta, "date", None) or ""
    except Exception:
        pass

    if len(text.strip()) < 250:
        b_html, b_text, b_title = get_content_with_browser(url)
        if b_text and len(b_text.strip()) >= 250:
            raw_html = b_html or raw_html
            text = b_text
            if b_title:
                meta_title = b_title

    text = text.strip()
    if len(text) < 250:
        return None

    title = clean_publisher_suffix(meta_title or _extract_html_title(raw_html))
    if is_trivia_or_quiz_article(url=final_url, title=title, text=text, raw_html=raw_html):
        return None

    return {
        "title": title,
        "publisher": extract_publisher(final_url),
        "url": final_url,
        "text": text,
        "published_date": meta_date,
    }

def gather_additional_sources(primary_url, primary_title, primary_text, target_count=3):
    candidates = search_related_articles(
        headline=primary_title,
        article_text=primary_text,
        exclude_urls=[primary_url] if primary_url else [],
        max_candidates=15,
    )
    exclude_norm = {normalize_url_for_dedup(primary_url)} if primary_url else set()
    gathered = []
    for cand in candidates[:10]:
        if len(gathered) >= target_count:
            break
        cand_key = normalize_url_for_dedup(cand["url"])
        if cand_key in exclude_norm:
            continue
        exclude_norm.add(cand_key)
        fetched = fetch_related_article(cand["url"])
        if not fetched:
            continue
        final_key = normalize_url_for_dedup(fetched["url"])
        if final_key != cand_key and final_key in exclude_norm:
            continue
        exclude_norm.add(final_key)
        if not fetched["title"] or is_bad_or_seo_title(fetched["title"], fetched["url"]):
            fetched["title"] = cand["title"]
        if cand.get("publisher"):
            fetched["publisher"] = cand["publisher"]
        if not fetched.get("published_date") and cand.get("published_date"):
            fetched["published_date"] = cand["published_date"]
        gathered.append(fetched)
    return gathered

def _clean_fact_line(item):
    txt = str(item or "").replace("\\r\\n", " ").replace("\\n", " ").strip()
    txt = re.sub(r"^\*{0,2}\s*(?:[-*•]|\d+[.)])\s+\*{0,2}", "", txt).strip()
    return txt

def _normalize_verdict_key(raw):
    norm = str(raw or "").strip().upper().replace(" ", "_")
    if norm in VERDICT_LABELS:
        return norm
    if "VERIFIED" in norm or norm == "TRUE":
        return "VERIFIED"
    if "MOSTLY_TRUE" in norm:
        return "MOSTLY_TRUE"
    if "MIXED" in norm or "MISLEADING" in norm:
        return "MIXED_OR_MISLEADING"
    if "FALSE_OR_FABRICATED" in norm or "FABRICATED" in norm:
        return "FALSE_OR_FABRICATED"
    if "FALSE" in norm:
        return "LIKELY_FALSE"
    return "UNVERIFIABLE"

def _normalize_stance_label(raw, is_primary=False):
    if is_primary:
        return "Primary"
    norm = str(raw or "").strip().upper().replace(" ", "_").replace("-", "_")
    if norm in STANCE_LABELS:
        return STANCE_LABELS[norm]
    if "CONTRADICT" in norm or "DEN" in norm or "FALSE" in norm:
        return "Contradicts / Denies"
    if "PARTIAL" in norm or "MIXED" in norm:
        return "Partially Agrees"
    if "NEW" in norm or "CORROBORAT" in norm:
        return "Corroborates + Adds Details"
    if "CONFIRM" in norm or "AGREE" in norm or "SUPPORT" in norm:
        return "Confirms"
    return "Corroborates + Adds Details"

def parse_combined_intel_response(raw_json_str, primary_source, additional_sources, fallback_title, category):
    all_raw_sources = [primary_source] + list(additional_sources or [])
    total_sources = len(all_raw_sources)
    data = None
    if raw_json_str:
        txt = raw_json_str.strip()
        try:
            data = json.loads(txt)
        except Exception:
            m = re.search(r"\{[\s\S]*\}", txt)
            if m:
                try:
                    data = json.loads(m.group(0))
                except Exception:
                    data = None

    if not isinstance(data, dict):
        return None

    verdict_key = _normalize_verdict_key(data.get("veracity_verdict"))
    verdict_label = VERDICT_LABELS[verdict_key]
    try:
        accuracy = max(0, min(100, int(data.get("accuracy_score", 75))))
    except Exception:
        accuracy = 75
    try:
        integrity = max(0, min(100, int(data.get("integrity_score", 75))))
    except Exception:
        integrity = 75

    combined_summary = str(data.get("combined_summary") or "").replace("\\r\\n", "\n").replace("\\n", " ").strip()
    corr_summary = str(data.get("corroboration_summary") or "").replace("\\r\\n", "\n").replace("\\n", " ").strip()
    key_facts = [_clean_fact_line(x) for x in (data.get("key_facts") or [])]
    key_facts = [f for f in key_facts if f][:8]
    contradictions = [_clean_fact_line(x) for x in (data.get("contradictions") or [])]
    contradictions = [
        c for c in contradictions
        if c and c.lower().rstrip(".") not in ("none", "none detected", "n/a", "no contradictions")
    ]

    if not combined_summary and not key_facts:
        return None

    stance_by_index = {}
    for entry in (data.get("source_stances") or []):
        if isinstance(entry, dict):
            try:
                idx = int(entry.get("index", 0))
                stance_by_index[idx] = _normalize_stance_label(entry.get("stance"), is_primary=(idx == 1))
            except Exception:
                pass

    sources_out = []
    for i, src in enumerate(all_raw_sources, start=1):
        is_primary = i == 1
        src_title = clean_publisher_suffix(src.get("title") or fallback_title or src.get("url") or "Source")
        if not src_title or is_bad_or_seo_title(src_title, src.get("url", "")):
            src_title = fallback_title if is_primary and fallback_title else src.get("publisher") or src.get("url") or "Source"
        sources_out.append({
            "title": src_title,
            "publisher": src.get("publisher") or extract_publisher(src.get("url", "")),
            "url": src.get("url", ""),
            "role": "Primary" if is_primary else "Corroborating",
            "stance": "Primary" if is_primary else stance_by_index.get(i, "Corroborates + Adds Details"),
        })

    raw_headline = clean_publisher_suffix(str(data.get("headline") or "").strip())
    if raw_headline and not is_bad_or_seo_title(raw_headline, primary_source.get("url", "")):
        headline = raw_headline
    elif fallback_title and not is_bad_or_seo_title(fallback_title, primary_source.get("url", "")):
        headline = clean_publisher_suffix(fallback_title)
    else:
        headline = derive_headline_from_report(combined_summary) or f"{category.title()} Update"

    lines = []
    if combined_summary:
        lines.append("**Summary:**")
        lines.append(combined_summary)
        lines.append("")
    if key_facts:
        lines.append("**Key Facts:**")
        for idx, fact in enumerate(key_facts, start=1):
            lines.append(f"{idx}. {fact}")
        lines.append("")
    lines.append(f"**Cross-Source Veracity & Integrity ({total_sources} Source{'s' if total_sources != 1 else ''}):**")
    lines.append(f"Veracity: {verdict_label} | Accuracy: {accuracy}/100 | Integrity: {integrity}/100")
    if corr_summary:
        lines.append(corr_summary)
    if contradictions:
        lines.append("")
        lines.append("**Contradictions / Discrepancies:**")
        for idx, c in enumerate(contradictions, start=1):
            lines.append(f"{idx}. {c}")

    report = "\n".join(lines).strip()
    veracity = {
        "verdict": verdict_key,
        "verdict_label": verdict_label,
        "accuracy_score": accuracy,
        "integrity_score": integrity,
        "sources_count": total_sources,
        "corroboration_summary": corr_summary,
        "contradictions": contradictions,
    }
    return headline, report, sources_out, veracity

def extract_combined_verified_intel(primary_source, additional_sources, category):
    all_raw = [primary_source] + list(additional_sources or [])
    total = len(all_raw)
    blocks = []
    for idx, src in enumerate(all_raw, start=1):
        role = "PRIMARY" if idx == 1 else "CORROBORATING"
        limit = 2400 if idx == 1 else 1800
        blocks.append(
            f"=== SOURCE {idx} ({role}): {src.get('publisher', 'Source')} ===\n"
            f"Title: {src.get('title', '')}\n"
            f"URL: {src.get('url', '')}\n"
            f"Text: {(src.get('text') or '')[:limit]}"
        )
    sources_blob = "\n\n".join(blocks)
    prompt = (
        f"Category: {category}. You are Fact Extract ('100% Concentrate'). "
        f"Compare the PRIMARY article (Source 1) against the {len(additional_sources)} additional corroborating article(s) "
        f"({total} total sources). Strip spin and opinion, never invent facts, and return ONLY valid JSON matching:\n"
        "{\n"
        '  "headline": "Normal 6-14 word objective AP-style news headline",\n'
        '  "veracity_verdict": "VERIFIED | MOSTLY_TRUE | MIXED_OR_MISLEADING | LIKELY_FALSE | FALSE_OR_FABRICATED | UNVERIFIABLE",\n'
        '  "accuracy_score": 0,\n'
        '  "integrity_score": 0,\n'
        '  "corroboration_summary": "2-3 neutral sentences stating what the additional sources confirm, deny, or add",\n'
        '  "combined_summary": "4 neutral factual sentences combining all verified details across sources",\n'
        '  "key_facts": ["Fact 1", "Fact 2", "Fact 3", "Fact 4", "Fact 5", "Fact 6"],\n'
        '  "contradictions": ["Any contradiction or discrepancy, or empty list if none"],\n'
        '  "source_stances": [\n'
        '    {"index": 1, "stance": "PRIMARY"},\n'
        '    {"index": 2, "stance": "CONFIRMS | CORROBORATES_WITH_NEW_DETAILS | PARTIALLY_AGREES | CONTRADICTS | INCONCLUSIVE"}\n'
        "  ]\n"
        "}\n\n"
        f"{sources_blob}"
    )

    ollama_url = "http://127.0.0.1:11434/api/generate"
    payload = {
        "model": "llama3.1:70b-instruct-q8_0",
        "prompt": prompt,
        "format": "json",
        "stream": False,
    }
    try:
        req = urllib.request.Request(
            ollama_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=900) as res:
            raw_response = json.loads(res.read().decode("utf-8")).get("response", "")
        parsed = parse_combined_intel_response(
            raw_json_str=raw_response,
            primary_source=primary_source,
            additional_sources=additional_sources,
            fallback_title=primary_source.get("title", ""),
            category=category,
        )
        if parsed:
            return parsed
    except Exception as e:
        print(f"   ⚠️ Combined JSON extraction failed ({e}); falling back to single-article extract.")

    # Safe fallback if Ollama JSON fails
    report = extract_pro_intel(primary_source.get("text", ""), category)
    if not report or "Analysis Error" in report or len(report.strip()) < 50:
        return None
    sources_out = [
        {
            "title": primary_source.get("title") or primary_source.get("url") or "Primary Source",
            "publisher": primary_source.get("publisher") or extract_publisher(primary_source.get("url", "")),
            "url": primary_source.get("url", ""),
            "role": "Primary",
            "stance": "Primary",
        }
    ]
    for src in additional_sources or []:
        sources_out.append({
            "title": src.get("title") or src.get("url") or "Corroborating Source",
            "publisher": src.get("publisher") or extract_publisher(src.get("url", "")),
            "url": src.get("url", ""),
            "role": "Corroborating",
            "stance": "Corroborates + Adds Details",
        })
    headline = primary_source.get("title") or derive_headline_from_report(report) or f"{category.title()} Update"
    veracity = {
        "verdict": "UNVERIFIABLE",
        "verdict_label": "Unverifiable",
        "accuracy_score": 50,
        "integrity_score": 60,
        "sources_count": len(sources_out),
        "corroboration_summary": "Cross-source comparison fell back to single-article summary.",
        "contradictions": [],
    }
    return headline, report, sources_out, veracity

def extract_metadata_and_body_from_docx(file_path):
    """Extracts text from Word file, parsing out an optional URL (Line 1) and optional Category (Line 2)."""
    try:
        doc = Document(file_path)
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        
        if not paragraphs:
            return None, None, None
            
        source_url = None
        category = None
        start_index = 0
        
        # 1. Look for a URL on Line 1
        if paragraphs[start_index].startswith(("http://", "https://")):
            source_url = paragraphs[start_index]
            start_index += 1
            
            # 2. Check if Line 2 contains a short string (likely a category)
            if start_index < len(paragraphs) and len(paragraphs[start_index]) < 40 and not paragraphs[start_index].startswith(("http://", "https://")):
                category = paragraphs[start_index]
                start_index += 1
        
        # 3. Compile the remaining paragraphs as the body text for the AI
        body_text = "\n".join(paragraphs[start_index:])
        return body_text, source_url, category
    except Exception as e:
        print(f"   ❌ Error reading document file layout: {e}")
        return None, None, None


# --- 3. THE MULTI-LOOP ---
def wake_streamlit_dashboard():
    # 🎯 STEP 1: CHANGE THIS TO YOUR EXACT LIVE STREAMLIT WEBSITE URL
    streamlit_url = "https://fact-extract-pgd2aegjjzb8thwozbtzfm.streamlit.app/" 
    
    print(f"📡 Playwright checking if dashboard is awake at: {streamlit_url}")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(streamlit_url, timeout=60000)
            
            # Attempt to click the wake-up button if it is on screen (5-second quick check)
            try:
                page.click("button:has-text('Yes, get this app back up!')", timeout=5000)
                print("💤 App was sleeping! Automatic wake-up sequence triggered successfully.")
                print("⏳ Allowing container 10 seconds to spin up...")
                time.sleep(10)
            except:
                print("🚀 App is already wide awake and serving traffic cleanly.")
                
            browser.close()
    except Exception as e:
        print(f"⚠️ Playwright auto-wake routine encountered an option check gap: {e}")

def push_to_github():
    print("🚀 Syncing new intelligence to GitHub...")
    try:
        os.chdir(r"C:\Users\jmac8\OneDrive\Documents\GitHub\Fact Extract") 
        subprocess.run(["git", "add", "."], check=True)
        subprocess.run(["git", "commit", "-m", "Auto-update News Archive with Audio Broadcast & Auto-Wake"], check=True)
        subprocess.run(["git", "push"], check=True)
        print("✅ Cloud Update Complete!")
        
        # 🎙️ Kickoff the auto-waker right after the files are safely on the cloud
        wake_streamlit_dashboard()
        
    except Exception as e:
        print(f"⚠️ GitHub sync failed: {e}")

def main():
    all_results = []
    timestamp = datetime.datetime.now().strftime("%Y%m%d-%H%M")

    # Load seen URLs into memory
    with open(SEEN_URLS_FILE, 'r') as f:
        seen_urls = set(f.read().splitlines())

    # --- PART A: PROCESS LIVE RSS FEEDS ---
    for category, rss_list in NEWS_SOURCES.items():
        print(f"📡 Processing Category: {category}")
        articles_found_for_this_category = 0
        
        for rss_url in rss_list:
            print(f"   📥 Opening Feed: {rss_url}")
            
            rss_titles = {}
            if "npr.org" in rss_url:
                feed = feedparser.parse(rss_url)
                links = []
                for entry in feed.entries:
                    links.append(entry.link)
                    rss_titles[entry.link] = getattr(entry, 'title', '')
            else:
                links = find_feed_urls(rss_url)
                try:
                    parsed_feed = feedparser.parse(rss_url)
                    for entry in parsed_feed.entries:
                        if hasattr(entry, 'link') and hasattr(entry, 'title'):
                            rss_titles[entry.link] = entry.title
                except Exception:
                    pass

            if links:
                saved_from_feed = False
                for link in links[:8]:
                    if saved_from_feed:
                        break
                    if link in seen_urls or "bbc.co.uk/iplayer" in link.lower():
                        continue
                    rss_title = rss_titles.get(link, '')
                    if is_trivia_or_quiz_article(url=link, title=rss_title):
                        print(f"   ⏭️ Skipping trivia/quiz article: {rss_title or link}")
                        continue
                    
                    print(f"      🕵️ Analyzing: {link[:60]}...")
                    
                    raw_html, content_raw, dom_title = get_content_with_browser(link)
                    
                    if content_raw and raw_html:
                        metadata = trafilatura.extract_metadata(raw_html)
                        prelim_title = clean_publisher_suffix(
                            dom_title or getattr(metadata, 'title', None) or rss_title
                        )
                        if is_trivia_or_quiz_article(url=link, title=prelim_title, text=content_raw, raw_html=raw_html):
                            print(f"   ⏭️ Skipping trivia/quiz article: {prelim_title or link}")
                            continue
                        
                        if len(content_raw.strip()) < 100:
                            print(f"   ❌ Skipping: No readable content found for {prelim_title or link}")
                            continue

                        if metadata and metadata.date:
                            try:
                                article_date = datetime.datetime.fromisoformat(metadata.date.replace('Z', '+00:00'))
                                if article_date.tzinfo is None:
                                    article_date = article_date.replace(tzinfo=datetime.timezone.utc)
                                    
                                cutoff_time = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=48)
                                
                                if article_date < cutoff_time and articles_found_for_this_category > 0:
                                    print(f"   ⏳ Skipping: Article is older than 48 hours ({metadata.date})")
                                    continue
                                elif article_date < cutoff_time:
                                    print(f"   ⚠️ Taking older article to ensure {category} isn't empty.")
                            except:
                                print(f"   ⚠️ Date parse failed for {link}, proceeding anyway.")

                        search_title = prelim_title
                        if not search_title or is_bad_or_seo_title(search_title, link):
                            search_title = generate_clean_headline(content_raw, "", category) or derive_headline_from_report(content_raw)

                        additional_sources = gather_additional_sources(link, search_title, content_raw, target_count=3)
                        print(f"   🔎 Gathered {len(additional_sources)} additional source(s) ({1 + len(additional_sources)} total)")

                        primary_source = {
                            "title": search_title or prelim_title or link,
                            "publisher": extract_publisher(link),
                            "url": link,
                            "text": content_raw,
                            "published_date": getattr(metadata, 'date', '') if metadata else '',
                        }
                        combined = extract_combined_verified_intel(primary_source, additional_sources, category)
                        print(f" wait 5 sec")
                        time.sleep(5)
                        
                        if not combined:
                            print(f"   ❌ Skipping: AI failed to generate a report for {prelim_title or link}")
                            continue

                        article_title, report, sources, veracity = combined
                        article_title = get_safe_title(
                            metadata=metadata,
                            url=link,
                            dom_title=article_title,
                            rss_title=rss_title,
                            report=report,
                            article_text=content_raw,
                            category=category,
                        )

                        all_results.append({
                            "title": article_title,
                            "category": category,
                            "url": link,
                            "report": report,
                            "time": timestamp,
                            "sources": sources,
                            "veracity": veracity,
                        })
                        
                        with open(SEEN_URLS_FILE, 'a') as f:
                            f.write(link + '\n')
                        seen_urls.add(link)

                        articles_found_for_this_category += 1
                        saved_from_feed = True
                        print(f"   ... Saved to {category} ({len(sources)} sources, veracity={veracity['verdict_label']} {veracity['accuracy_score']}/100)")

                        if articles_found_for_this_category >= 2:
                            print(f"   🏁 Reached max articles for {category}. Moving to next category.")
                            break


    # --- PART B: PROCESS LOCAL WORD DOCUMENTS ---
    print("📄 Sweeping SourceDocs folder for Word Assets...")
    if os.path.exists(SOURCE_DOCS_FOLDER):
        docx_files = [f for f in os.listdir(SOURCE_DOCS_FOLDER) if f.endswith('.docx')]
        
        for file_name in docx_files:
            doc_path = os.path.join(SOURCE_DOCS_FOLDER, file_name)
            print(f"   🕵️ Reading Asset Document: {file_name}")
            
            doc_text, embedded_url, custom_category = extract_metadata_and_body_from_docx(doc_path)
            
            # Fallback default assignments (Now defaulting to HEADLINES)
            tracking_key = embedded_url if embedded_url else f"local-file://{file_name}"
            display_category = custom_category if custom_category else "HEADLINES"
            
            if tracking_key in seen_urls:
                print(f"   ⏭️ Skipping {file_name}: Source URL or filename already processed.")
                continue

            if doc_text and len(doc_text.strip()) > 50:
                cleaned_title = file_name.replace(".docx", "").replace("-", " ").replace("_", " ").strip().title()
                additional_sources = gather_additional_sources(embedded_url or "", cleaned_title, doc_text, target_count=3)
                print(f"   🔎 Gathered {len(additional_sources)} additional source(s) for Word doc ({1 + len(additional_sources)} total)")

                primary_source = {
                    "title": cleaned_title,
                    "publisher": extract_publisher(embedded_url) if embedded_url else "Source Document",
                    "url": tracking_key,
                    "text": doc_text,
                    "published_date": "",
                }
                combined = extract_combined_verified_intel(primary_source, additional_sources, display_category)
                
                if combined:
                    final_title, report, sources, veracity = combined
                    all_results.append({
                        "title": final_title or cleaned_title,
                        "category": display_category,
                        "url": tracking_key,
                        "report": report,
                        "time": timestamp,
                        "sources": sources,
                        "veracity": veracity,
                    })
                    
                    with open(SEEN_URLS_FILE, 'a') as f:
                        f.write(tracking_key + '\n')
                    seen_urls.add(tracking_key)
                    print(f"   ✅ Processed document [{display_category}]: {cleaned_title} ({len(sources)} sources)")
                else:
                    print(f"   ❌ AI extraction failed for document content inside {file_name}")
    else:
        print("   ⚠️ SourceDocs directory path not accessible.")


    # --- PART C: SAVE AND SYNC HUB ---
    if len(all_results) > 0:
        save_path = os.path.join(ARCHIVE_FOLDER, f"{timestamp}.json")
        
        with open(save_path, 'w', encoding='utf-8') as f:
            json.dump(all_results, f, indent=4, ensure_ascii=False)

        print(f"✅ Successfully saved {len(all_results)} total combined reports to {save_path}")

        # ========================================================
        # 🎙️ NEURAL AUDIO GENERATION ENGINE (UPGRADED)
        # ========================================================
        print("🔊 Generating NEURAL audio broadcast from scraped intel...")
        
        audio_script = "Here are your updates on current events from Fact Extract. "
        for entry in all_results:
            category = entry.get('category', 'General').upper()
            title = clean_text_for_speech(entry.get('title', 'Untitled Report'))
            facts = clean_text_for_speech(entry.get('report', entry.get('facts', 'No content summary available.')))
            veracity = entry.get('veracity') or {}
            verdict_note = ""
            if veracity:
                verdict_note = (
                    f" Verified across {veracity.get('sources_count', 1)} sources. "
                    f"Veracity: {veracity.get('verdict_label', 'Unverifiable')}. "
                    f"Accuracy: {veracity.get('accuracy_score', 0)} out of 100. "
                    f"Integrity: {veracity.get('integrity_score', 0)} out of 100. "
                )
            audio_script += f" New Update in Category: {category}. Headline: {title}. Details: {facts}.{verdict_note} "
        
        audio_tmp_filepath = None
        try:
            import asyncio
            import edge_tts
            
            audio_filename = f"{timestamp}.mp3"
            audio_filepath = os.path.join(ARCHIVE_FOLDER, audio_filename)
            audio_tmp_filepath = os.path.join(ARCHIVE_FOLDER, f"{timestamp}.tmp.mp3")
            
            async def voice_compile():
                communicate = edge_tts.Communicate(audio_script, "en-US-EmmaNeural")
                await communicate.save(audio_tmp_filepath)
                
            asyncio.run(voice_compile())
            if os.path.exists(audio_tmp_filepath) and os.path.getsize(audio_tmp_filepath) > 10_000:
                os.replace(audio_tmp_filepath, audio_filepath)
                print(f"🔊 Neural audio file successfully compiled: {audio_filepath} ({os.path.getsize(audio_filepath)} bytes)")
            else:
                if os.path.exists(audio_tmp_filepath):
                    os.remove(audio_tmp_filepath)
                print("⚠️ Neural audio output was empty or too small; skipped saving broken MP3.")
            
        except Exception as e:
            if audio_tmp_filepath and os.path.exists(audio_tmp_filepath):
                os.remove(audio_tmp_filepath)
            print(f"⚠️ Neural audio generation failed: {e}")
        # ========================================================

        print("⏳ Waiting 5 seconds for system file locks to clear...")
        time.sleep(5)

        # Fire the GitHub routine to push BOTH files smoothly
        push_to_github()
    else:
        print("⚠️ No new updates found or compiled from any source arrays. Sync skipped.")

if __name__ == "__main__":
    main()