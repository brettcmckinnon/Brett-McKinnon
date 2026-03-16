# BDC Earnings Scraper

Scrapes SEC EDGAR 10-Q / 10-K filings for Business Development Companies (BDCs)
and tracks the **Schedule of Investments** quarter over quarter.

## Features

- Pulls filings directly from SEC EDGAR (no API key needed)
- Parses Schedule of Investments HTML tables automatically
- Stores all data locally in SQLite
- Quarter-over-quarter comparison: new positions, exits, fair value changes
- Rich terminal output + CSV export
- Supports 17+ well-known BDCs out of the box; any BDC ticker works

## Install

```bash
pip install -r requirements.txt
pip install -e .
```

## Usage

### Scrape a BDC

```bash
# Scrape last 8 filings (default) for Ares Capital
bdc scrape ARCC

# Scrape only 10-Q filings, last 4 quarters
bdc scrape ARCC --max-filings 4 --filing-type 10-Q

# Any BDC by ticker
bdc scrape MAIN
bdc scrape HTGC
```

### Show portfolio holdings

```bash
# Latest period
bdc show ARCC

# Specific quarter
bdc show ARCC --period 2024-09-30

# Filter by industry
bdc show ARCC --industry "Software"
```

### Quarter-over-quarter comparison

```bash
# Compare the two most-recent periods automatically
bdc compare ARCC

# Compare specific periods
bdc compare ARCC --periods 2024-06-30,2024-09-30

# Show only new positions
bdc compare ARCC --status new

# Show only positions with > $5M change in fair value
bdc compare ARCC --min-change 5000
```

### Export to CSV

```bash
bdc export ARCC                          # all periods
bdc export ARCC --period 2024-09-30      # one period
bdc export ARCC -o arcc_q3_2024.csv
```

### List known BDCs

```bash
bdc list-bdcs
```

## How it works

1. **SEC EDGAR** – The EDGAR submissions API returns filing metadata
   (`data.sec.gov/submissions/CIK{cik}.json`). No authentication required.
2. **Document fetch** – The primary 10-Q/10-K HTML document is downloaded from
   the EDGAR Archives.
3. **Parser** – `BeautifulSoup` locates the "Schedule of Investments" section by
   heading text, then reads the HTML table(s) below it. Column positions are
   detected dynamically from header row text.
4. **Storage** – All investments are saved to `~/.bdc_scraper/investments.db`
   (SQLite). Already-scraped filings are skipped on re-runs.
5. **QoQ** – Positions are matched by (company name + investment type). Changes
   are classified as: `new`, `exited`, `increased`, `decreased`, `unchanged`.

## Known BDCs

| Ticker | Company |
|--------|---------|
| ARCC   | Ares Capital Corporation |
| MAIN   | Main Street Capital Corporation |
| ORCC   | Blue Owl Capital Corporation |
| BXSL   | Blackstone Secured Lending Fund |
| GBDC   | Golub Capital BDC |
| HTGC   | Hercules Capital |
| SLRC   | SLR Investment Corp |
| NMFC   | New Mountain Finance Corporation |
| GSBD   | Goldman Sachs BDC |
| PFLT   | PennantPark Floating Rate Capital |
| PSEC   | Prospect Capital Corporation |
| TPVG   | TriplePoint Venture Growth |
| GAIN   | Gladstone Investment Corporation |

Any other BDC ticker will be resolved automatically via the EDGAR company
ticker map.

## Notes

- Fair values are stored in **thousands of USD** as reported in filings.
- The parser handles the most common table layouts; some heavily formatted
  filings may require manual review of parsed output.
- SEC EDGAR rate-limits requests to ~10/sec; the client adds a 150ms delay
  between calls automatically.
