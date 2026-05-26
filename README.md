# Universal Public Web Scraper

A tabbed Streamlit app for scraping **public web pages** for any keyword or regex pattern.

> This app is intentionally for authorized, public-data workflows only.

## What it can scrape

- Any public website URLs you provide
- Google Custom Search results (optional, API-powered)
- Public community listing/invite pages
- Same-domain crawl from a start URL (up to configurable page limit)

## Capabilities

- Keyword or regex matching
- Match count + snippet extraction
- Separate tabs for each scraping mode
- AI summary of findings (optional)
- CSV export

## Quickstart

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Environment variables

```bash
OPENAI_API_KEY=...
GOOGLE_API_KEY=...
GOOGLE_CSE_ID=...
```

- `GOOGLE_API_KEY` + `GOOGLE_CSE_ID`: enables Google-powered tab.
- `OPENAI_API_KEY`: enables in-app AI summary.

## Important limits

- Respect site Terms of Service and robots.txt.
- Do not use it for unauthorized/private/restricted access scraping.
- Includes conservative request pacing and per-run page limits.
