import os
import re
import time
from dataclasses import dataclass
from typing import List, Dict

import pandas as pd
import requests
import streamlit as st
from bs4 import BeautifulSoup
from dotenv import load_dotenv

load_dotenv()

USER_AGENT = "Mozilla/5.0 (compatible; SafeKeywordResearchBot/1.0)"
TIMEOUT = 12


@dataclass
class MatchResult:
    source_type: str
    source: str
    url: str
    keyword: str
    occurrences: int
    snippet: str


def fetch_page(url: str) -> str:
    headers = {"User-Agent": USER_AGENT}
    resp = requests.get(url, headers=headers, timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.text


def html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for script in soup(["script", "style", "noscript"]):
        script.extract()
    return " ".join(soup.get_text(separator=" ").split())


def keyword_matches(text: str, keyword: str) -> Dict[str, str | int]:
    pattern = re.compile(re.escape(keyword), flags=re.IGNORECASE)
    matches = list(pattern.finditer(text))
    if not matches:
        return {"occurrences": 0, "snippet": ""}
    m = matches[0]
    start = max(0, m.start() - 120)
    end = min(len(text), m.end() + 120)
    return {
        "occurrences": len(matches),
        "snippet": text[start:end].strip(),
    }


def scrape_urls(urls: List[str], keyword: str, source_type: str) -> List[MatchResult]:
    out: List[MatchResult] = []
    for u in urls:
        u = u.strip()
        if not u:
            continue
        try:
            html = fetch_page(u)
            text = html_to_text(html)
            km = keyword_matches(text, keyword)
            if km["occurrences"] > 0:
                out.append(
                    MatchResult(
                        source_type=source_type,
                        source=u,
                        url=u,
                        keyword=keyword,
                        occurrences=int(km["occurrences"]),
                        snippet=str(km["snippet"]),
                    )
                )
            time.sleep(0.6)
        except Exception:
            continue
    return out


def google_search(keyword: str, num_results: int = 10) -> List[str]:
    api_key = os.getenv("GOOGLE_API_KEY")
    cse_id = os.getenv("GOOGLE_CSE_ID")
    if not api_key or not cse_id:
        return []

    results = []
    params = {
        "key": api_key,
        "cx": cse_id,
        "q": keyword,
        "num": min(max(1, num_results), 10),
    }
    r = requests.get("https://www.googleapis.com/customsearch/v1", params=params, timeout=TIMEOUT)
    r.raise_for_status()
    payload = r.json()
    for item in payload.get("items", []):
        link = item.get("link")
        if link:
            results.append(link)
    return results


def ai_summarize(df: pd.DataFrame, keyword: str) -> str:
    if df.empty:
        return "No results to summarize."
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return "Set OPENAI_API_KEY to enable AI summary."
    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        rows = df[["source_type", "url", "occurrences", "snippet"]].head(25).to_dict("records")
        prompt = (
            f"Summarize findings for keyword '{keyword}'. "
            "Highlight themes, likely relevance, and any noisy sources.\n\n"
            f"Data: {rows}"
        )
        resp = client.responses.create(
            model="gpt-4.1-mini",
            input=prompt,
            max_output_tokens=350,
        )
        return resp.output_text
    except Exception as e:
        return f"AI summary failed: {e}"


st.set_page_config(page_title="Keyword Research Scraper", layout="wide")
st.title("🔎 Keyword Research Scraper (Safe/Public Data)")
st.caption("Only scrape publicly accessible data you are authorized to process.")

keyword = st.text_input("Keyword", placeholder="e.g., renewable energy grants")

web_tab, google_tab, community_tab, summary_tab = st.tabs(
    ["Websites", "Google-powered", "Public Communities", "AI Summary"]
)

if "results" not in st.session_state:
    st.session_state["results"] = pd.DataFrame(
        columns=["source_type", "source", "url", "keyword", "occurrences", "snippet"]
    )

with web_tab:
    st.subheader("Scrape specific websites")
    raw_urls = st.text_area("One URL per line", height=180)
    if st.button("Run Website Scrape"):
        if not keyword.strip():
            st.warning("Enter a keyword first.")
        else:
            urls = raw_urls.splitlines()
            hits = scrape_urls(urls, keyword.strip(), "website")
            df = pd.DataFrame([r.__dict__ for r in hits])
            st.session_state["results"] = pd.concat([st.session_state["results"], df], ignore_index=True)
            st.success(f"Found {len(df)} matching pages.")

with google_tab:
    st.subheader("Google Custom Search + scrape top results")
    n = st.slider("How many Google results", min_value=1, max_value=10, value=5)
    if st.button("Run Google-powered Scrape"):
        if not keyword.strip():
            st.warning("Enter a keyword first.")
        else:
            urls = google_search(keyword.strip(), n)
            if not urls:
                st.warning("No Google results or missing GOOGLE_API_KEY / GOOGLE_CSE_ID.")
            else:
                hits = scrape_urls(urls, keyword.strip(), "google")
                df = pd.DataFrame([r.__dict__ for r in hits])
                st.session_state["results"] = pd.concat([st.session_state["results"], df], ignore_index=True)
                st.success(f"Scraped {len(urls)} URLs, {len(df)} had keyword matches.")

with community_tab:
    st.subheader("Public community/listing pages")
    st.info("Use only public pages (e.g., official invite/listing pages you are allowed to scan).")
    comm_urls = st.text_area("Public Discord/Telegram/community URLs", height=150)
    if st.button("Run Community Page Scrape"):
        if not keyword.strip():
            st.warning("Enter a keyword first.")
        else:
            hits = scrape_urls(comm_urls.splitlines(), keyword.strip(), "community_public_page")
            df = pd.DataFrame([r.__dict__ for r in hits])
            st.session_state["results"] = pd.concat([st.session_state["results"], df], ignore_index=True)
            st.success(f"Found {len(df)} matching pages.")

with summary_tab:
    st.subheader("Results")
    results = st.session_state["results"].drop_duplicates(subset=["url", "keyword"])
    st.dataframe(results, use_container_width=True)
    st.download_button(
        "Download CSV",
        data=results.to_csv(index=False).encode("utf-8"),
        file_name="keyword_results.csv",
        mime="text/csv",
    )
    if st.button("Generate AI Summary"):
        with st.spinner("Thinking..."):
            summary = ai_summarize(results, keyword)
        st.write(summary)
