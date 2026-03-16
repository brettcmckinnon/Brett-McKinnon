"""SEC EDGAR API client for fetching BDC filings."""
import time
import requests
from typing import Optional
from .models import Filing

EDGAR_BASE = "https://data.sec.gov"
EDGAR_SEARCH = "https://efts.sec.gov/LATEST/search-index"
EDGAR_ARCHIVES = "https://www.sec.gov/Archives/edgar/data"

HEADERS = {
    "User-Agent": "BDC-Scraper research@example.com",
    "Accept-Encoding": "gzip, deflate",
}


def _get(url: str, params: dict = None) -> dict | str:
    """GET with rate limiting (SEC allows 10 req/s)."""
    time.sleep(0.15)
    resp = requests.get(url, headers=HEADERS, params=params, timeout=30)
    resp.raise_for_status()
    ct = resp.headers.get("content-type", "")
    return resp.json() if "json" in ct else resp.text


def get_cik(ticker: str) -> Optional[str]:
    """Resolve a ticker to a zero-padded 10-digit CIK."""
    data = _get(f"{EDGAR_BASE}/submissions/CIK{ticker.upper()}.json")
    if isinstance(data, dict):
        return data.get("cik", "").zfill(10)
    # Fall back to company search
    data = _get(
        "https://www.sec.gov/cgi-bin/browse-edgar",
        params={"company": ticker, "action": "getcompany", "output": "atom", "type": "10-Q", "dateb": "", "owner": "include", "count": "1"},
    )
    return None


def lookup_cik(ticker: str, known_cik: Optional[str] = None) -> Optional[str]:
    """Look up CIK by ticker using the EDGAR ticker->CIK mapping."""
    try:
        data = _get("https://www.sec.gov/files/company_tickers.json")
        if isinstance(data, dict):
            for entry in data.values():
                if entry.get("ticker", "").upper() == ticker.upper():
                    return str(entry["cik_str"]).zfill(10)
    except Exception:
        pass
    return known_cik


def get_filings(cik: str, ticker: str, filing_types: list[str] = None, max_filings: int = 8) -> list[Filing]:
    """
    Fetch recent 10-Q / 10-K filing metadata for a BDC.

    Returns a list of Filing objects sorted newest-first.
    """
    if filing_types is None:
        filing_types = ["10-Q", "10-K"]

    cik_padded = cik.zfill(10)
    data = _get(f"{EDGAR_BASE}/submissions/CIK{cik_padded}.json")

    if not isinstance(data, dict):
        return []

    filings_raw = data.get("filings", {}).get("recent", {})
    forms = filings_raw.get("form", [])
    accessions = filings_raw.get("accessionNumber", [])
    filed_dates = filings_raw.get("filingDate", [])
    periods = filings_raw.get("reportDate", [])
    primary_docs = filings_raw.get("primaryDocument", [])

    results: list[Filing] = []
    for form, acc, filed, period, doc in zip(forms, accessions, filed_dates, periods, primary_docs):
        if form not in filing_types:
            continue
        acc_clean = acc.replace("-", "")
        doc_url = f"{EDGAR_ARCHIVES}/{cik.lstrip('0')}/{acc_clean}/{doc}"
        results.append(Filing(
            ticker=ticker.upper(),
            cik=cik_padded,
            company_name=data.get("name", ticker),
            filing_type=form,
            period_of_report=period,
            filed_date=filed,
            accession_number=acc,
            document_url=doc_url,
        ))
        if len(results) >= max_filings:
            break

    return results


def fetch_filing_document(url: str) -> str:
    """Download the raw HTML of a filing document."""
    return _get(url)


def get_filing_index(cik: str, accession_number: str) -> list[dict]:
    """
    Return all documents in a filing's index as a list of
    {"description", "document", "type", "url"} dicts.
    """
    acc_clean = accession_number.replace("-", "")
    cik_stripped = cik.lstrip("0")
    index_url = f"{EDGAR_ARCHIVES}/{cik_stripped}/{acc_clean}/{accession_number}-index.json"
    try:
        data = _get(index_url)
        if isinstance(data, dict):
            docs = []
            for item in data.get("directory", {}).get("item", []):
                docs.append({
                    "name": item.get("name", ""),
                    "type": item.get("type", ""),
                    "description": item.get("name", ""),
                    "url": f"{EDGAR_ARCHIVES}/{cik_stripped}/{acc_clean}/{item.get('name', '')}",
                })
            return docs
    except Exception:
        pass

    # Fallback: try the -index.htm page
    index_htm = f"{EDGAR_ARCHIVES}/{cik_stripped}/{acc_clean}/{accession_number}-index.htm"
    try:
        html = _get(index_htm)
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "lxml")
        rows = soup.select("table.tableFile tr")
        docs = []
        for row in rows[1:]:
            cols = row.find_all("td")
            if len(cols) >= 3:
                link = cols[2].find("a")
                href = link["href"] if link else ""
                full_url = f"https://www.sec.gov{href}" if href.startswith("/") else href
                docs.append({
                    "name": cols[2].get_text(strip=True),
                    "type": cols[3].get_text(strip=True) if len(cols) > 3 else "",
                    "description": cols[1].get_text(strip=True),
                    "url": full_url,
                })
        return docs
    except Exception:
        return []
