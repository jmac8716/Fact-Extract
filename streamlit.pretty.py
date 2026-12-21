import glob
import json
import os
import re
import streamlit as st

# --- UI CONFIGURATION ---
st.set_page_config(page_title="Fact Extract - 100% Concentrate", page_icon="📡", layout="wide")

st.markdown("""
    <style>
    [data-testid="stMetricValue"] { font-size: 1.5rem; color: #007BFF; }
    .report-card {
        padding: 2rem;
        border-radius: 15px;
        background-color: #ffffff;
        border: 1px solid #e1e4e8;
        margin-bottom: 2rem;
    }
    </style>
    """, unsafe_allow_html=True)

archive_folder = "NewsArchive"


def is_trivia_or_quiz(entry):
    url = (entry.get("url") or "").lower()
    title = (entry.get("title") or "").strip()
    report = (entry.get("report") or entry.get("facts") or "")[:1500]
    path = re.sub(r"\?.*$", "", re.sub(r"^https?://[^/]+", "", url))
    if re.search(
        r"(?:/|-|_)(?:quiz|quizzes|trivia|crossword|crosswords|wordle|sudoku|"
        r"riddles?|brain-?teasers?|personality-?test|polls?)(?:/|-|_|\.|$)",
        path,
    ):
        return True
    if re.search(
        r"\b(?:quiz|quizzes|trivia|crossword|crosswords|wordle|sudoku|brain\s*teaser|riddles?)\b|"
        r"\btest your knowledge\b|\bhow well do you know\b|\b(?:get|score)\s+\d+\s*/\s*\d+\b",
        title,
        re.IGNORECASE,
    ):
        return True
    if re.search(
        r"\ba quiz has been prepared\b|\btrivia quiz\b|\bpersonality quiz\b|\btest your knowledge\b",
        report,
        re.IGNORECASE,
    ):
        return True
    return False


# --- DATA ENGINE ---
def load_data():
    if not os.path.exists(archive_folder):
        return []
    files = glob.glob(os.path.join(archive_folder, "*.json"))
    files.sort(reverse=True)
    return [f for f in files if f is not None]


all_files = load_data()

# --- SIDEBAR ---
st.sidebar.title("Fact Archive")

valid_files = [f for f in all_files if f and isinstance(f, str)]
file_path = None
selected_name = None

if valid_files:
    valid_files.sort(reverse=True)
    file_display_names = [os.path.basename(f) for f in valid_files if f]
    if file_display_names:
        selected_name = st.sidebar.selectbox("Choose Report Time:", file_display_names, index=0)
    if selected_name:
        file_path = os.path.join(archive_folder, selected_name)
else:
    st.sidebar.warning("No archives found. Check your GitHub 'NewsArchive' folder.")

# --- MAIN DASHBOARD ---
st.title("Fact Extract - 100% Concentrate")
st.divider()

data = []

if file_path and os.path.exists(file_path):
    with open(file_path, "r", encoding="utf-8") as f:
        try:
            raw_data = json.load(f)
            data = [entry for entry in raw_data if isinstance(entry, dict) and not is_trivia_or_quiz(entry)]
        except json.JSONDecodeError:
            st.error("⚠️ Selected JSON report appears corrupted or incomplete.")
            data = []

    m1, m2 = st.columns(2)
    if data:
        m1.metric("Current Articles", len(data))
        unique_cats = len(set(entry.get("category", "Unknown") for entry in data))
        m2.metric("Categories", unique_cats)

        st.write(" ")
        expected_audio_path = file_path.replace(".json", ".mp3")
        if os.path.exists(expected_audio_path) and os.path.getsize(expected_audio_path) > 1024:
            st.markdown("### 🔊 Fact Extract Audio Readout")
            with open(expected_audio_path, "rb") as audio_file:
                st.audio(audio_file.read(), format="audio/mp3")
    else:
        st.warning("No data found in this report.")
    st.write("---")
else:
    st.info("💡 Select a valid report from the sidebar archive to begin.")

# --- MAIN DISPLAY AREA ---
if data:
    for entry in data:
        category = entry.get("category", "GENERAL").upper()
        saved_title = entry.get("title")
        article_url = entry.get("url", "")

        if saved_title and "http" not in saved_title.lower():
            display_title = saved_title.upper()
        else:
            raw_slug = article_url.split("/")[-1].split("?")[0] if article_url else "unknown-source"
            display_title = raw_slug.replace(".html", "").replace("-", " ").replace("_", " ").upper()

        st.markdown(f":blue[**{category}**]")
        st.subheader(f"{display_title}")

        veracity = entry.get("veracity")
        if isinstance(veracity, dict):
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Veracity", veracity.get("verdict_label", veracity.get("verdict", "Unverifiable")))
            c2.metric("Accuracy", f"{veracity.get('accuracy_score', 0)}/100")
            c3.metric("Integrity", f"{veracity.get('integrity_score', 0)}/100")
            c4.metric("Sources Checked", f"{veracity.get('sources_count', len(entry.get('sources', [])))} Sources")

        content_to_display = entry.get("report", entry.get("facts", "No content available"))
        st.markdown(content_to_display)

        sources = entry.get("sources")
        if isinstance(sources, list) and sources:
            st.markdown(f"**Sources ({len(sources)}):**")
            for idx, src in enumerate(sources, start=1):
                if not isinstance(src, dict):
                    continue
                src_url = src.get("url", "")
                src_title = src.get("title") or src_url or "Source"
                publisher = src.get("publisher") or ""
                role_or_stance = src.get("stance") or src.get("role") or "Source"
                pub_prefix = f"{publisher} — " if publisher else ""
                if src_url:
                    st.markdown(f"{idx}. **[{role_or_stance}]** {pub_prefix}[{src_title}]({src_url})")
                else:
                    st.markdown(f"{idx}. **[{role_or_stance}]** {pub_prefix}{src_title}")
        elif article_url:
            st.write(f"[Source Link]({article_url})")
        st.divider()
else:
    if not file_path:
        st.warning("Waiting for local Z13 to push data to the archive...")

st.sidebar.divider()
if st.sidebar.button("Clear Cache"):
    st.cache_data.clear()
