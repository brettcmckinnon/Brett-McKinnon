"""
High-level scrape orchestrator.

Usage:
    scrape_bdc("ARCC")                 # fetch + store latest N filings
    scrape_bdc("ARCC", max_filings=4)  # limit to 4 quarters
"""
import logging
from pathlib import Path
from typing import Optional

from . import sec_client, parser, storage
from .models import KNOWN_BDCS, Filing, Investment

logger = logging.getLogger(__name__)


def scrape_bdc(
    ticker: str,
    max_filings: int = 8,
    db_path: Path = storage.DEFAULT_DB,
    filing_types: list[str] = None,
) -> list[Filing]:
    """
    Fetch filings for `ticker`, parse Schedule of Investments, and persist.

    Returns the list of Filing objects processed.
    """
    ticker = ticker.upper()
    if filing_types is None:
        filing_types = ["10-Q", "10-K"]

    # Resolve CIK
    known = KNOWN_BDCS.get(ticker, {})
    # initialize db schema
    storage._conn(db_path).close()
    cik = lookup_cik_for(ticker, known.get("cik"))
    if not cik:
        raise ValueError(f"Cannot resolve CIK for ticker {ticker}")

    logger.info(f"[{ticker}] CIK={cik}")

    # Get filing list from EDGAR
    filings = sec_client.get_filings(cik, ticker, filing_types, max_filings)
    if not filings:
        logger.warning(f"[{ticker}] No filings found")
        return []

    processed = []
    for filing in filings:
        if storage.is_filing_scraped(filing.accession_number, db_path):
            logger.info(f"[{ticker}] Already scraped {filing.accession_number} ({filing.period_of_report}), skipping")
            processed.append(filing)
            continue

        logger.info(f"[{ticker}] Scraping {filing.filing_type} {filing.period_of_report} ({filing.accession_number})")

        # Find the best document URL (prefer 10-Q/10-K htm, not XBRL)
        doc_url = _resolve_document_url(filing, cik)
        if not doc_url:
            logger.warning(f"[{ticker}] Could not resolve document URL for {filing.accession_number}")
            continue

        try:
            html = sec_client.fetch_filing_document(doc_url)
        except Exception as e:
            logger.error(f"[{ticker}] Failed to fetch {doc_url}: {e}")
            continue

        investments = parser.parse_schedule_of_investments(
            html,
            ticker=ticker,
            period_of_report=filing.period_of_report,
            filing_type=filing.filing_type,
            accession_number=filing.accession_number,
        )

        count = storage.save_investments(investments, db_path)
        storage.save_filing(filing, db_path)
        logger.info(f"[{ticker}] Saved {count} investments for {filing.period_of_report}")
        processed.append(filing)

    return processed


def lookup_cik_for(ticker: str, fallback_cik: Optional[str] = None) -> Optional[str]:
    """Resolve CIK with EDGAR ticker map, falling back to known CIK."""
    cik = sec_client.lookup_cik(ticker, fallback_cik)
    if cik:
        return cik.zfill(10)
    return fallback_cik.zfill(10) if fallback_cik else None


def _resolve_document_url(filing: Filing, cik: str) -> Optional[str]:
    """
    Return the URL of the primary 10-Q or 10-K HTML document.
    Prefers the main htm file; falls back to filing.document_url.
    """
    try:
        docs = sec_client.get_filing_index(cik, filing.accession_number)
        # Prefer the main filing document (not R-files, not XBRL)
        for doc in docs:
            name = doc.get("name", "").lower()
            dtype = doc.get("type", "").lower()
            if filing.filing_type.lower() in dtype and name.endswith(".htm"):
                return doc["url"]
        # fallback: first htm
        for doc in docs:
            if doc.get("name", "").lower().endswith(".htm"):
                return doc["url"]
    except Exception as e:
        logger.debug(f"Index lookup failed: {e}")

    return filing.document_url
