# Universal Keyword Research Scraper (Safe)

This project provides a **tabbed web app** for keyword-based public web research.

> ⚠️ Safety/ethics: This tool is intentionally designed **not** to collect secrets (API keys), private account data, or access-restricted communities (private Discord/Telegram groups). It only works with publicly accessible pages you are authorized to access.

## Features

- Tabbed interface for different scraping workflows:
  - **Websites**: crawl a list of sites for keyword matches.
  - **Google Search**: fetch top Google Custom Search results for a keyword.
  - **Public Communities**: scan public invite/listing pages you provide.
- Keyword-based extraction with snippets and match counts.
- Built-in AI summary (optional) for result synthesis.
- Export results to CSV.

## Quickstart

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Environment variables

Create `.env` (optional):

```bash
OPENAI_API_KEY=...
GOOGLE_API_KEY=...
GOOGLE_CSE_ID=...
```

- `GOOGLE_API_KEY` + `GOOGLE_CSE_ID` enable Google-powered tab.
- `OPENAI_API_KEY` enables AI summarization.

## Notes

- Respect each site’s Terms of Service and robots.txt.
- Rate limits are conservative by default.
