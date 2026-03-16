"""
CLI for the BDC scraper.

Commands:
  bdc scrape TICKER          – scrape latest filings
  bdc show TICKER            – show latest portfolio
  bdc compare TICKER         – QoQ comparison (last 2 periods)
  bdc compare TICKER --periods Q1,Q2  – compare specific periods
  bdc export TICKER          – export to CSV
  bdc list-bdcs              – show known BDCs
"""
import csv
import logging
import sys
from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.table import Table
from rich import box

from . import scraper, storage, comparison
from .models import KNOWN_BDCS, QoQChange

console = Console()
STATUS_COLORS = {
    "new": "green",
    "exited": "red",
    "increased": "bright_green",
    "decreased": "bright_red",
    "unchanged": "dim",
}
STATUS_ICONS = {
    "new": "✚",
    "exited": "✖",
    "increased": "▲",
    "decreased": "▼",
    "unchanged": "─",
}


def _fmt_fv(val: Optional[float]) -> str:
    if val is None:
        return "—"
    return f"${val:,.0f}k"


def _fmt_pct(val: Optional[float]) -> str:
    if val is None:
        return "—"
    sign = "+" if val > 0 else ""
    return f"{sign}{val:.1f}%"


@click.group()
@click.option("--db", default=None, help="Path to SQLite database file")
@click.option("--verbose", "-v", is_flag=True, help="Enable debug logging")
@click.pass_context
def cli(ctx: click.Context, db: Optional[str], verbose: bool) -> None:
    """BDC Earnings Scraper – track Schedule of Investments QoQ."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    ctx.ensure_object(dict)
    ctx.obj["db"] = Path(db) if db else storage.DEFAULT_DB


@cli.command()
@click.argument("ticker")
@click.option("--max-filings", "-n", default=8, show_default=True, help="Max filings to scrape")
@click.option("--filing-type", "-t", multiple=True, default=["10-Q", "10-K"], show_default=True)
@click.pass_context
def scrape(ctx: click.Context, ticker: str, max_filings: int, filing_type: tuple) -> None:
    """Scrape Schedule of Investments for TICKER from SEC EDGAR."""
    db = ctx.obj["db"]
    console.print(f"[bold]Scraping {ticker.upper()}...[/bold]")
    try:
        filings = scraper.scrape_bdc(
            ticker,
            max_filings=max_filings,
            db_path=db,
            filing_types=list(filing_type),
        )
    except ValueError as e:
        console.print(f"[red]Error:[/red] {e}")
        sys.exit(1)

    console.print(f"[green]Done.[/green] Processed {len(filings)} filing(s).")
    for f in filings:
        console.print(f"  {f.filing_type}  {f.period_of_report}  {f.accession_number}")


@cli.command()
@click.argument("ticker")
@click.option("--period", "-p", default=None, help="Period to show (e.g. 2024-09-30)")
@click.option("--industry", "-i", default=None, help="Filter by industry")
@click.pass_context
def show(ctx: click.Context, ticker: str, period: Optional[str], industry: Optional[str]) -> None:
    """Show portfolio holdings for TICKER."""
    db = ctx.obj["db"]
    ticker = ticker.upper()

    if not period:
        periods = storage.get_periods(ticker, db)
        if not periods:
            console.print(f"[red]No data for {ticker}. Run: bdc scrape {ticker}[/red]")
            sys.exit(1)
        period = periods[0]

    investments = storage.get_investments(ticker, period, db)
    if not investments:
        console.print(f"[red]No investments found for {ticker} period={period}[/red]")
        sys.exit(1)

    if industry:
        investments = [inv for inv in investments if industry.lower() in inv.industry.lower()]

    table = Table(
        title=f"{ticker} – Schedule of Investments ({period})",
        box=box.SIMPLE_HEAVY,
        show_lines=False,
    )
    table.add_column("Company", style="bold", no_wrap=True, max_width=40)
    table.add_column("Industry", max_width=25)
    table.add_column("Type", max_width=20)
    table.add_column("Rate", justify="right")
    table.add_column("Maturity", justify="right")
    table.add_column("Principal", justify="right")
    table.add_column("Cost", justify="right")
    table.add_column("Fair Value", justify="right")
    table.add_column("% NAV", justify="right")

    total_fv = 0.0
    for inv in investments:
        fv = inv.fair_value or 0
        total_fv += fv
        table.add_row(
            inv.company_name,
            inv.industry or "—",
            inv.investment_type or "—",
            inv.interest_rate or "—",
            inv.maturity_date or "—",
            _fmt_fv(inv.principal),
            _fmt_fv(inv.cost),
            _fmt_fv(inv.fair_value),
            _fmt_pct(inv.pct_net_assets),
        )

    console.print(table)
    console.print(f"  [bold]Total fair value:[/bold] {_fmt_fv(total_fv)}  |  {len(investments)} positions")


@cli.command()
@click.argument("ticker")
@click.option("--periods", "-p", default=None, help="Two comma-separated periods, e.g. 2024-06-30,2024-09-30")
@click.option("--status", "-s", default=None,
              type=click.Choice(["new", "exited", "increased", "decreased", "unchanged"]),
              help="Filter by change status")
@click.option("--min-change", default=None, type=float, help="Min absolute fair value change (in $k)")
@click.pass_context
def compare(
    ctx: click.Context,
    ticker: str,
    periods: Optional[str],
    status: Optional[str],
    min_change: Optional[float],
) -> None:
    """Compare Schedule of Investments QoQ for TICKER."""
    db = ctx.obj["db"]
    ticker = ticker.upper()

    available = storage.get_periods(ticker, db)
    if len(available) < 2:
        console.print(f"[red]Need at least 2 periods for {ticker}. Run: bdc scrape {ticker}[/red]")
        sys.exit(1)

    if periods:
        parts = [p.strip() for p in periods.split(",")]
        if len(parts) != 2:
            console.print("[red]--periods expects two comma-separated dates[/red]")
            sys.exit(1)
        prior_period, current_period = parts
    else:
        current_period = available[0]
        prior_period = available[1]

    prior_invs = storage.get_investments(ticker, prior_period, db)
    current_invs = storage.get_investments(ticker, current_period, db)

    if not prior_invs or not current_invs:
        console.print(f"[red]Missing data for one or both periods.[/red]")
        sys.exit(1)

    changes = comparison.compare_periods(prior_invs, current_invs, prior_period, current_period, ticker)
    summary = comparison.summarize(changes)

    # Apply filters
    if status:
        changes = [c for c in changes if c.status == status]
    if min_change is not None:
        changes = [c for c in changes if c.fair_value_change is not None and abs(c.fair_value_change) >= min_change]

    # Summary panel
    console.print(f"\n[bold]{ticker}  {prior_period} → {current_period}[/bold]\n")
    by_s = summary["by_status"]
    console.print(
        f"  Portfolio FV:  {_fmt_fv(summary['total_prior_fv'])} → {_fmt_fv(summary['total_current_fv'])}"
        f"  ([bold]{_fmt_fv(summary['portfolio_change'])}[/bold])"
    )
    console.print(
        f"  Positions:  "
        f"[green]+{by_s.get('new',0)} new[/green]  "
        f"[red]{by_s.get('exited',0)} exited[/red]  "
        f"[bright_green]▲{by_s.get('increased',0)}[/bright_green]  "
        f"[bright_red]▼{by_s.get('decreased',0)}[/bright_red]  "
        f"─{by_s.get('unchanged',0)}\n"
    )

    table = Table(
        title=f"QoQ Changes ({len(changes)} positions)",
        box=box.SIMPLE_HEAVY,
        show_lines=False,
    )
    table.add_column("", width=2)
    table.add_column("Company", style="bold", no_wrap=True, max_width=40)
    table.add_column("Industry", max_width=22)
    table.add_column("Type", max_width=20)
    table.add_column(f"FV {prior_period}", justify="right")
    table.add_column(f"FV {current_period}", justify="right")
    table.add_column("Change ($k)", justify="right")
    table.add_column("Change %", justify="right")

    for c in sorted(changes, key=lambda x: (x.status != "new", x.status != "exited", -(abs(x.fair_value_change or 0)))):
        color = STATUS_COLORS.get(c.status, "")
        icon = STATUS_ICONS.get(c.status, "")
        chg = _fmt_fv(c.fair_value_change) if c.fair_value_change else "—"
        chg_pct = _fmt_pct(c.fair_value_change_pct) if c.fair_value_change_pct else "—"
        table.add_row(
            f"[{color}]{icon}[/{color}]",
            f"[{color}]{c.company_name}[/{color}]",
            c.industry or "—",
            c.investment_type or "—",
            _fmt_fv(c.prior_fair_value),
            _fmt_fv(c.current_fair_value),
            f"[{color}]{chg}[/{color}]",
            f"[{color}]{chg_pct}[/{color}]",
        )

    console.print(table)


@cli.command()
@click.argument("ticker")
@click.option("--output", "-o", default=None, help="Output CSV file path")
@click.option("--period", "-p", default=None)
@click.pass_context
def export(ctx: click.Context, ticker: str, output: Optional[str], period: Optional[str]) -> None:
    """Export investments to CSV."""
    db = ctx.obj["db"]
    ticker = ticker.upper()

    investments = storage.get_investments(ticker, period, db)
    if not investments:
        console.print(f"[red]No data for {ticker}[/red]")
        sys.exit(1)

    out_path = output or f"{ticker}_investments.csv"
    fieldnames = [
        "ticker", "period_of_report", "filing_type", "company_name",
        "industry", "investment_type", "interest_rate", "maturity_date",
        "principal", "cost", "fair_value", "pct_net_assets",
    ]
    with open(out_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for inv in investments:
            writer.writerow({k: getattr(inv, k, "") for k in fieldnames})

    console.print(f"[green]Exported {len(investments)} rows to {out_path}[/green]")


@cli.command("list-bdcs")
def list_bdcs() -> None:
    """Show known BDC tickers."""
    table = Table(title="Known BDCs", box=box.SIMPLE)
    table.add_column("Ticker", style="bold cyan")
    table.add_column("Company Name")
    table.add_column("CIK")
    for ticker, info in sorted(KNOWN_BDCS.items()):
        table.add_row(ticker, info["name"], info["cik"])
    console.print(table)


def main() -> None:
    cli(obj={})


if __name__ == "__main__":
    main()
