"""
Parse Schedule of Investments tables from SEC 10-Q / 10-K HTML filings.

BDC filings contain a "Consolidated Schedule of Investments" (or similar title)
that lists every portfolio company with fair value, cost, principal, etc.

Strategy:
1. Find the section by heading keywords.
2. Locate the HTML <table> immediately following (or containing) that heading.
3. Identify column positions dynamically by reading the header row.
4. Parse each data row into an Investment object.
"""
import re
import logging
from typing import Optional
from bs4 import BeautifulSoup, Tag

from .models import Investment

logger = logging.getLogger(__name__)

# Keywords that indicate a Schedule of Investments heading
SOI_HEADING_PATTERNS = [
    re.compile(r"schedule\s+of\s+investments", re.I),
    re.compile(r"consolidated\s+schedule\s+of\s+investments", re.I),
    re.compile(r"portfolio\s+of\s+investments", re.I),
]

# Column header keyword mappings -> canonical name
COL_MAP = {
    "company": "company",
    "portfolio company": "company",
    "issuer": "company",
    "investment": "company",
    "industry": "industry",
    "sector": "industry",
    "type": "investment_type",
    "investment type": "investment_type",
    "instrument": "investment_type",
    "structure": "investment_type",
    "interest rate": "interest_rate",
    "rate": "interest_rate",
    "coupon": "interest_rate",
    "maturity": "maturity_date",
    "maturity date": "maturity_date",
    "principal": "principal",
    "par": "principal",
    "face value": "principal",
    "par value": "principal",
    "cost": "cost",
    "amortized cost": "cost",
    "fair value": "fair_value",
    "value": "fair_value",
    "fair market value": "fair_value",
    "% of net assets": "pct_net_assets",
    "% net assets": "pct_net_assets",
    "percentage of net assets": "pct_net_assets",
}


def _clean_number(text: str) -> Optional[float]:
    """Convert $1,234.56 / (1,234) / — to float or None."""
    text = text.strip().replace("$", "").replace(",", "").replace(" ", "")
    if not text or text in ("—", "-", "–", "N/A", "n/a"):
        return None
    # parentheses = negative
    if text.startswith("(") and text.endswith(")"):
        text = "-" + text[1:-1]
    try:
        return float(text.rstrip("%"))
    except ValueError:
        return None


def _normalize_col(header: str) -> Optional[str]:
    """Map a raw column header to a canonical field name."""
    h = header.lower().strip()
    # strip footnote markers like (1), *
    h = re.sub(r"\s*[\(\*\†\‡][^\)]*\)?\s*$", "", h).strip()
    for key, canonical in COL_MAP.items():
        if key in h:
            return canonical
    return None


def _find_soi_section(soup: BeautifulSoup) -> Optional[Tag]:
    """
    Find the first element that looks like a Schedule of Investments heading.
    Returns the heading Tag or None.
    """
    # Try headings first
    for tag in soup.find_all(["h1", "h2", "h3", "h4", "p", "div", "td", "th"]):
        text = tag.get_text(" ", strip=True)
        for pat in SOI_HEADING_PATTERNS:
            if pat.search(text):
                return tag
    return None


def _find_table_after(tag: Tag) -> Optional[Tag]:
    """
    Return the first <table> that comes after `tag` in the document.
    Searches siblings first, then parent's siblings.
    """
    node = tag
    for _ in range(10):
        # look for next sibling table
        sibling = node.find_next_sibling("table")
        if sibling:
            return sibling
        # or a table inside the next sibling element
        next_el = node.find_next_sibling()
        if next_el:
            tbl = next_el.find("table")
            if tbl:
                return tbl
        # move up
        if node.parent:
            node = node.parent
        else:
            break

    # Last resort: find the table that CONTAINS the heading
    parent = tag.find_parent("table")
    if parent:
        return parent

    return None


def _parse_header_row(row: Tag) -> dict[int, str]:
    """
    Return {col_index: canonical_field} from a header <tr>.
    Handles colspans by repeating the mapping.
    """
    col_map: dict[int, str] = {}
    idx = 0
    for cell in row.find_all(["th", "td"]):
        text = cell.get_text(" ", strip=True)
        canonical = _normalize_col(text)
        span = int(cell.get("colspan", 1))
        if canonical:
            for i in range(span):
                col_map[idx + i] = canonical
        idx += span
    return col_map


def _row_cells(row: Tag) -> list[str]:
    """Return text content of all cells in a row, expanding colspans."""
    cells = []
    for cell in row.find_all(["td", "th"]):
        text = cell.get_text(" ", strip=True)
        span = int(cell.get("colspan", 1))
        cells.append(text)
        cells.extend([""] * (span - 1))
    return cells


def _is_section_header(cells: list[str]) -> bool:
    """True if this row is a category/section header (e.g. "Debt Investments")."""
    non_empty = [c for c in cells if c.strip()]
    if len(non_empty) <= 2 and non_empty:
        # Check it's not a number
        first = non_empty[0]
        if not re.match(r"^[\$\(\-\d]", first):
            return True
    return False


def parse_schedule_of_investments(
    html: str,
    ticker: str,
    period_of_report: str,
    filing_type: str,
    accession_number: str,
) -> list[Investment]:
    """
    Parse all Schedule of Investments entries from a filing's HTML.

    Returns a list of Investment objects.
    """
    soup = BeautifulSoup(html, "lxml")
    investments: list[Investment] = []

    # Find all SOI sections (there may be more than one table / section)
    soi_headings = []
    for tag in soup.find_all(["h1", "h2", "h3", "h4", "p", "div", "td", "th"]):
        text = tag.get_text(" ", strip=True)
        for pat in SOI_HEADING_PATTERNS:
            if pat.search(text):
                soi_headings.append(tag)
                break

    if not soi_headings:
        logger.warning(f"[{ticker}] No Schedule of Investments section found in {accession_number}")
        return []

    seen_tables: set[int] = set()
    for heading in soi_headings:
        table = _find_table_after(heading)
        if table is None or id(table) in seen_tables:
            continue
        seen_tables.add(id(table))

        parsed = _parse_table(table, ticker, period_of_report, filing_type, accession_number)
        investments.extend(parsed)

    logger.info(f"[{ticker}] Parsed {len(investments)} investments from {accession_number} ({period_of_report})")
    return investments


def _parse_table(
    table: Tag,
    ticker: str,
    period_of_report: str,
    filing_type: str,
    accession_number: str,
) -> list[Investment]:
    """Parse one table and return Investment records."""
    rows = table.find_all("tr")
    if not rows:
        return []

    # Find header row (first row with recognizable column names)
    col_map: dict[int, str] = {}
    data_start = 0
    for i, row in enumerate(rows[:5]):  # header usually in first 5 rows
        col_map = _parse_header_row(row)
        if "company" in col_map.values() or "fair_value" in col_map.values():
            data_start = i + 1
            break

    if not col_map:
        logger.debug("Could not identify column headers in table")
        return []

    investments: list[Investment] = []
    current_industry = ""
    current_investment_type = ""

    for row in rows[data_start:]:
        cells = _row_cells(row)
        if not any(c.strip() for c in cells):
            continue

        # Detect section header rows (industry / investment type category)
        if _is_section_header(cells):
            text = cells[0].strip()
            # Heuristic: if it contains "debt", "equity", "warrant" it's an investment type
            lower = text.lower()
            if any(k in lower for k in ["debt", "equity", "warrant", "preferred", "loan", "bond", "note"]):
                current_investment_type = text
            else:
                current_industry = text
            continue

        # Try to extract fields using column map
        fields: dict[str, str] = {}
        for idx, cell_text in enumerate(cells):
            canonical = col_map.get(idx)
            if canonical and cell_text.strip():
                if canonical not in fields:
                    fields[canonical] = cell_text.strip()

        company = fields.get("company", "").strip()
        fair_value_raw = fields.get("fair_value", "")
        cost_raw = fields.get("cost", "")

        if not company or not fair_value_raw:
            continue
        # Skip total / subtotal rows
        if re.match(r"^(total|subtotal|net assets|aggregate)", company.lower()):
            continue

        fair_value = _clean_number(fair_value_raw)
        cost = _clean_number(cost_raw)

        if fair_value is None:
            continue

        investments.append(Investment(
            company_name=company,
            investment_type=fields.get("investment_type", current_investment_type) or current_investment_type,
            industry=fields.get("industry", current_industry) or current_industry,
            fair_value=fair_value,
            cost=cost if cost is not None else fair_value,
            principal=_clean_number(fields.get("principal", "")),
            interest_rate=fields.get("interest_rate"),
            maturity_date=fields.get("maturity_date"),
            pct_net_assets=_clean_number(fields.get("pct_net_assets", "")),
            ticker=ticker,
            period_of_report=period_of_report,
            filing_type=filing_type,
            accession_number=accession_number,
        ))

    return investments
