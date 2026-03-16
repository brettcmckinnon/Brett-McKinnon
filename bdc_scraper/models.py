"""Data models for BDC Schedule of Investments."""
from dataclasses import dataclass, field
from typing import Optional
from datetime import date


@dataclass
class Investment:
    """A single portfolio company investment entry."""
    company_name: str
    investment_type: str          # e.g. "Senior Secured Debt", "Equity", "Warrant"
    industry: str
    fair_value: float             # in thousands USD
    cost: float                   # in thousands USD
    principal: Optional[float]    # face value for debt instruments
    interest_rate: Optional[str]  # e.g. "SOFR + 5.50%"
    maturity_date: Optional[str]
    pct_net_assets: Optional[float]

    # Filing metadata
    ticker: str                   # BDC ticker, e.g. "ARCC"
    period_of_report: str         # "2024-09-30"
    filing_type: str              # "10-Q" or "10-K"
    accession_number: str


@dataclass
class Filing:
    """Metadata for a single SEC filing."""
    ticker: str
    cik: str
    company_name: str
    filing_type: str              # "10-Q" or "10-K"
    period_of_report: str         # "2024-09-30"
    filed_date: str               # "2024-11-12"
    accession_number: str
    document_url: str


@dataclass
class QoQChange:
    """Quarter-over-quarter change for a single portfolio company."""
    company_name: str
    industry: str
    investment_type: str
    ticker: str                   # BDC ticker

    prior_period: str
    current_period: str

    prior_fair_value: Optional[float]
    current_fair_value: Optional[float]
    fair_value_change: Optional[float]
    fair_value_change_pct: Optional[float]

    prior_cost: Optional[float]
    current_cost: Optional[float]

    status: str                   # "new", "exited", "unchanged", "increased", "decreased"


# Well-known BDCs with their CIK numbers
KNOWN_BDCS = {
    "ARCC": {"cik": "1278752", "name": "Ares Capital Corporation"},
    "MAIN": {"cik": "1325702", "name": "Main Street Capital Corporation"},
    "ORCC": {"cik": "1655888", "name": "Blue Owl Capital Corporation"},
    "BXSL": {"cik": "1818502", "name": "Blackstone Secured Lending Fund"},
    "GBDC": {"cik": "1476765", "name": "Golub Capital BDC Inc"},
    "HTGC": {"cik": "1370755", "name": "Hercules Capital Inc"},
    "SLRC": {"cik": "1360901", "name": "SLR Investment Corp"},
    "TPVG": {"cik": "1580345", "name": "TriplePoint Venture Growth BDC Corp"},
    "PSEC": {"cik": "1287032", "name": "Prospect Capital Corporation"},
    "CGBD": {"cik": "1655050", "name": "TCG BDC Inc"},
    "OBDC": {"cik": "1655888", "name": "Blue Owl Capital Corporation"},
    "FSCO": {"cik": "1655050", "name": "FS KKR Capital Corp"},
    "BBDC": {"cik": "1655050", "name": "Barings BDC Inc"},
    "NMFC": {"cik": "1498547", "name": "New Mountain Finance Corporation"},
    "GSBD": {"cik": "1572694", "name": "Goldman Sachs BDC Inc"},
    "PFLT": {"cik": "1490349", "name": "PennantPark Floating Rate Capital"},
    "GAIN": {"cik": "1273931", "name": "Gladstone Investment Corporation"},
    "GLAD": {"cik": "1273931", "name": "Gladstone Capital Corporation"},
}
