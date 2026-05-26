import os
import re
import time
from dataclasses import dataclass
from typing import List, Dict
from urllib.parse import urljoin, urlparse

import pandas as pd
import requests
import streamlit as st
from bs4 import BeautifulSoup
from dotenv import load_dotenv

load_dotenv()

USER_AGENT = "Mozilla/5.0 (compatible; SafeKeywordResearchBot/1.1)"
TIMEOUT = 12
MAX_PAGES_PER_RUN = 50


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


def keyword_matches(text: str, keyword_or_regex: str, use_regex: bool = False) -> Dict[str, str | int]:
    if use_regex:
        pattern = re.compile(keyword_or_regex, flags=re.IGNORECASE)
    else:
        pattern = re.compile(re.escape(keyword_or_regex), flags=re.IGNORECASE)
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


def same_host(url_a: str, url_b: str) -> bool:
    return urlparse(url_a).netloc == urlparse(url_b).netloc


def discover_links(start_url: str, html: str) -> List[str]:
    soup = BeautifulSoup(html, "html.parser")
    links = []
    for a in soup.find_all("a", href=True):
        href = a.get("href", "").strip()
        if not href:
            continue
        full = urljoin(start_url, href)
        if full.startswith("http://") or full.startswith("https://"):
            links.append(full)
    return links


def scrape_urls(
    urls: List[str], keyword: str, source_type: str, use_regex: bool = False, max_pages: int = 25
) -> List[MatchResult]:
    out: List[MatchResult] = []
    checked = 0
    for u in urls:
        if checked >= max_pages:
            break
        u = u.strip()
        if not u:
            continue
        try:
            html = fetch_page(u)
            text = html_to_text(html)
            km = keyword_matches(text, keyword, use_regex=use_regex)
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
            checked += 1
            time.sleep(0.6)
        except Exception:
            continue
    return out


def crawl_domain(start_url: str, keyword: str, use_regex: bool, max_pages: int) -> List[MatchResult]:
    queue = [start_url]
    seen = set()
    hits: List[MatchResult] = []

    while queue and len(seen) < max_pages:
        current = queue.pop(0)
        if current in seen:
            continue
        seen.add(current)
        try:
            html = fetch_page(current)
            text = html_to_text(html)
            km = keyword_matches(text, keyword, use_regex=use_regex)
            if km["occurrences"] > 0:
                hits.append(
                    MatchResult(
                        source_type="domain_crawl",
                        source=start_url,
                        url=current,
                        keyword=keyword,
                        occurrences=int(km["occurrences"]),
                        snippet=str(km["snippet"]),
                    )
                )
            for link in discover_links(current, html):
                if same_host(start_url, link) and link not in seen and len(queue) < max_pages * 2:
                    queue.append(link)
            time.sleep(0.6)
        except Exception:
            continue
    return hits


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
            f"Summarize findings for pattern '{keyword}'. "
            "Highlight themes, likely relevance, and noisy sources.\n\n"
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


st.set_page_config(page_title="Universal Public Web Scraper", layout="wide")
st.title("🔎 Universal Public Web Scraper")
st.caption("Scrape publicly accessible pages you are authorized to process. Private/unauthorized scraping is not supported.")

pattern = st.text_input("Keyword or regex pattern", placeholder="e.g., renewable energy grants OR (?i)pricing")
use_regex = st.checkbox("Treat input as regex", value=False)

web_tab, google_tab, community_tab, crawl_tab, summary_tab = st.tabs(
    ["Websites", "Google-powered", "Public Communities", "Domain Crawl", "AI Summary"]
)

if "results" not in st.session_state:
    st.session_state["results"] = pd.DataFrame(
        columns=["source_type", "source", "url", "keyword", "occurrences", "snippet"]
    )

with web_tab:
    st.subheader("Scrape specific websites")
    raw_urls = st.text_area("One URL per line", height=180)
    max_pages = st.number_input("Max pages this run", min_value=1, max_value=MAX_PAGES_PER_RUN, value=20)
    if st.button("Run Website Scrape"):
        if not pattern.strip():
            st.warning("Enter a keyword/pattern first.")
        else:
            urls = raw_urls.splitlines()
            hits = scrape_urls(urls, pattern.strip(), "website", use_regex=use_regex, max_pages=max_pages)
            df = pd.DataFrame([r.__dict__ for r in hits])
            st.session_state["results"] = pd.concat([st.session_state["results"], df], ignore_index=True)
            st.success(f"Found {len(df)} matching pages.")

with google_tab:
    st.subheader("Google Custom Search + scrape top results")
    n = st.slider("How many Google results", min_value=1, max_value=10, value=5)
    if st.button("Run Google-powered Scrape"):
        if not pattern.strip():
            st.warning("Enter a keyword/pattern first.")
        else:
            urls = google_search(pattern.strip(), n)
            if not urls:
                st.warning("No Google results or missing GOOGLE_API_KEY / GOOGLE_CSE_ID.")
            else:
                hits = scrape_urls(urls, pattern.strip(), "google", use_regex=use_regex, max_pages=n)
                df = pd.DataFrame([r.__dict__ for r in hits])
                st.session_state["results"] = pd.concat([st.session_state["results"], df], ignore_index=True)
                st.success(f"Scraped {len(urls)} URLs, {len(df)} had matches.")

with community_tab:
    st.subheader("Public community/listing pages")
    st.info("Use only public pages (official listing or public invite pages you are allowed to scan).")
    comm_urls = st.text_area("Public Discord/Telegram/community URLs", height=150)
    if st.button("Run Community Page Scrape"):
        if not pattern.strip():
            st.warning("Enter a keyword/pattern first.")
        else:
            hits = scrape_urls(comm_urls.splitlines(), pattern.strip(), "community_public_page", use_regex=use_regex, max_pages=20)
            df = pd.DataFrame([r.__dict__ for r in hits])
            st.session_state["results"] = pd.concat([st.session_state["results"], df], ignore_index=True)
            st.success(f"Found {len(df)} matching pages.")

with crawl_tab:
    st.subheader("Crawl an entire public domain section")
    start_url = st.text_input("Start URL (same-domain crawl only)", placeholder="https://example.com/docs")
    crawl_limit = st.number_input("Max pages to crawl", min_value=1, max_value=MAX_PAGES_PER_RUN, value=25)
    if st.button("Run Domain Crawl"):
        if not pattern.strip() or not start_url.strip():
            st.warning("Enter both a pattern and a start URL.")
        else:
            hits = crawl_domain(start_url.strip(), pattern.strip(), use_regex=use_regex, max_pages=crawl_limit)
            df = pd.DataFrame([r.__dict__ for r in hits])
            st.session_state["results"] = pd.concat([st.session_state["results"], df], ignore_index=True)
            st.success(f"Crawled up to {crawl_limit} pages and found {len(df)} matches.")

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
            summary = ai_summarize(results, pattern)
        st.write(summary)
