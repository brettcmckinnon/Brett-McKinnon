"""SQLite storage for investments and filings."""
import sqlite3
import json
from pathlib import Path
from typing import Optional
from .models import Investment, Filing

DEFAULT_DB = Path.home() / ".bdc_scraper" / "investments.db"


def _conn(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    _init_schema(conn)
    return conn


def _init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS filings (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker          TEXT NOT NULL,
            cik             TEXT NOT NULL,
            company_name    TEXT,
            filing_type     TEXT NOT NULL,
            period_of_report TEXT NOT NULL,
            filed_date      TEXT,
            accession_number TEXT UNIQUE NOT NULL,
            document_url    TEXT,
            scraped_at      TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS investments (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker           TEXT NOT NULL,
            period_of_report TEXT NOT NULL,
            filing_type      TEXT NOT NULL,
            accession_number TEXT NOT NULL,
            company_name     TEXT NOT NULL,
            investment_type  TEXT,
            industry         TEXT,
            fair_value       REAL,
            cost             REAL,
            principal        REAL,
            interest_rate    TEXT,
            maturity_date    TEXT,
            pct_net_assets   REAL,
            UNIQUE(accession_number, company_name, investment_type)
        );

        CREATE INDEX IF NOT EXISTS idx_inv_ticker_period
            ON investments(ticker, period_of_report);
        CREATE INDEX IF NOT EXISTS idx_inv_company
            ON investments(company_name);
    """)
    conn.commit()


# ── Filings ──────────────────────────────────────────────────────────────────

def save_filing(filing: Filing, db_path: Path = DEFAULT_DB) -> None:
    with _conn(db_path) as conn:
        conn.execute("""
            INSERT OR IGNORE INTO filings
                (ticker, cik, company_name, filing_type, period_of_report,
                 filed_date, accession_number, document_url)
            VALUES (?,?,?,?,?,?,?,?)
        """, (
            filing.ticker, filing.cik, filing.company_name, filing.filing_type,
            filing.period_of_report, filing.filed_date, filing.accession_number,
            filing.document_url,
        ))


def get_filings(ticker: str, db_path: Path = DEFAULT_DB) -> list[Filing]:
    with _conn(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM filings WHERE ticker=? ORDER BY period_of_report DESC",
            (ticker.upper(),)
        ).fetchall()
    return [Filing(**{k: row[k] for k in row.keys()}) for row in rows]


def is_filing_scraped(accession_number: str, db_path: Path = DEFAULT_DB) -> bool:
    with _conn(db_path) as conn:
        row = conn.execute(
            "SELECT id FROM filings WHERE accession_number=?", (accession_number,)
        ).fetchone()
    return row is not None


# ── Investments ───────────────────────────────────────────────────────────────

def save_investments(investments: list[Investment], db_path: Path = DEFAULT_DB) -> int:
    """Insert investments, skip duplicates. Returns count inserted."""
    if not investments:
        return 0
    rows = [(
        inv.ticker, inv.period_of_report, inv.filing_type, inv.accession_number,
        inv.company_name, inv.investment_type, inv.industry,
        inv.fair_value, inv.cost, inv.principal,
        inv.interest_rate, inv.maturity_date, inv.pct_net_assets,
    ) for inv in investments]

    with _conn(db_path) as conn:
        result = conn.executemany("""
            INSERT OR IGNORE INTO investments
                (ticker, period_of_report, filing_type, accession_number,
                 company_name, investment_type, industry,
                 fair_value, cost, principal,
                 interest_rate, maturity_date, pct_net_assets)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, rows)
        return result.rowcount


def get_investments(
    ticker: str,
    period: Optional[str] = None,
    db_path: Path = DEFAULT_DB,
) -> list[Investment]:
    """Fetch all investments for a BDC, optionally filtered by period."""
    with _conn(db_path) as conn:
        if period:
            rows = conn.execute(
                "SELECT * FROM investments WHERE ticker=? AND period_of_report=? ORDER BY company_name",
                (ticker.upper(), period),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM investments WHERE ticker=? ORDER BY period_of_report DESC, company_name",
                (ticker.upper(),),
            ).fetchall()
    return [_row_to_investment(r) for r in rows]


def get_periods(ticker: str, db_path: Path = DEFAULT_DB) -> list[str]:
    """Return distinct periods for a ticker, newest first."""
    with _conn(db_path) as conn:
        rows = conn.execute(
            "SELECT DISTINCT period_of_report FROM investments WHERE ticker=? ORDER BY period_of_report DESC",
            (ticker.upper(),),
        ).fetchall()
    return [r[0] for r in rows]


def _row_to_investment(row: sqlite3.Row) -> Investment:
    return Investment(
        company_name=row["company_name"],
        investment_type=row["investment_type"] or "",
        industry=row["industry"] or "",
        fair_value=row["fair_value"],
        cost=row["cost"],
        principal=row["principal"],
        interest_rate=row["interest_rate"],
        maturity_date=row["maturity_date"],
        pct_net_assets=row["pct_net_assets"],
        ticker=row["ticker"],
        period_of_report=row["period_of_report"],
        filing_type=row["filing_type"],
        accession_number=row["accession_number"],
    )
