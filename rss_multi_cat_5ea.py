import json, urllib.request, trafilatura, datetime, time, os, feedparser, re, subprocess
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

def clean_text_for_speech(text):
    if not text:
        return ""
    cleaned = re.sub(r'https?://\S+', '', text)
    cleaned = re.sub(r'(?im)^here is .*?:\s*', '', cleaned)
    cleaned = re.sub(r'\*{1,3}|#{1,6}|`+', '', cleaned)
    cleaned = re.sub(r'(?m)^\s*[-*•]\s+', '', cleaned)
    cleaned = re.sub(r'\s+', ' ', cleaned)
    return cleaned.strip()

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
            for link in links[:1]:
                if link in seen_urls or "bbc.co.uk/iplayer" in link.lower():
                    continue
                
                print(f"      🕵️ Analyzing: {link[:60]}...")
                
                raw_html, content_raw, dom_title = get_content_with_browser(link)
                
                if content_raw and raw_html:
                    metadata = trafilatura.extract_metadata(raw_html)
                    prelim_title = clean_publisher_suffix(
                        dom_title or getattr(metadata, 'title', None) or rss_titles.get(link, '')
                    )
                    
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
                            
                    report = extract_pro_intel(content_raw, category)
                    print(f" wait 5 sec")
                    time.sleep(5)
                    
                    if not report or "Analysis Error" in report or len(report.strip()) < 50:
                        print(f"   ❌ Skipping: AI failed to generate a report for {prelim_title or link}")
                        continue

                    article_title = get_safe_title(
                        metadata=metadata,
                        url=link,
                        dom_title=dom_title,
                        rss_title=rss_titles.get(link, ''),
                        report=report,
                        article_text=content_raw,
                        category=category,
                    )

                    all_results.append({
                        "title": article_title,
                        "category": category,
                        "url": link,
                        "report": report,
                        "time": timestamp
                    })
                    
                    with open(SEEN_URLS_FILE, 'a') as f:
                        f.write(link + '\n')
                    seen_urls.add(link)

                    articles_found_for_this_category += 1
                    print(f"   ... Saved to {category} (Total for this category: {articles_found_for_this_category})")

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
            
            report = extract_pro_intel(doc_text, display_category)
            
            if report and "Analysis Error" not in report:
                all_results.append({
                    "title": cleaned_title,
                    "category": display_category,
                    "url": tracking_key,
                    "report": report,
                    "time": timestamp
                })
                
                with open(SEEN_URLS_FILE, 'a') as f:
                    f.write(tracking_key + '\n')
                seen_urls.add(tracking_key)
                print(f"   ✅ Processed document [{display_category}]: {cleaned_title}")
            else:
                print(f"   ❌ AI extraction failed for document content inside {file_name}")
else:
    print("   ⚠️ SourceDocs directory path not accessible.")


# --- PART C: SAVE AND SYNC HUB ---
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
        
        audio_script += f" New Update in Category: {category}. Headline: {title}. Details: {facts}. "
    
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