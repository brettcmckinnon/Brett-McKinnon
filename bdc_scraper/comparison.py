"""Quarter-over-quarter comparison of Schedule of Investments."""
from typing import Optional
from .models import Investment, QoQChange


def _key(inv: Investment) -> str:
    """Stable identity key for a portfolio company position."""
    return f"{inv.company_name.lower().strip()}|{inv.investment_type.lower().strip()}"


def compare_periods(
    prior: list[Investment],
    current: list[Investment],
    prior_period: str,
    current_period: str,
    ticker: str,
) -> list[QoQChange]:
    """
    Compare two period snapshots and return QoQChange records.

    Categories:
      new       – in current, not in prior
      exited    – in prior, not in current
      increased – fair value grew > 1%
      decreased – fair value fell > 1%
      unchanged – within ±1%
    """
    prior_map = {_key(inv): inv for inv in prior}
    current_map = {_key(inv): inv for inv in current}

    all_keys = set(prior_map) | set(current_map)
    changes: list[QoQChange] = []

    for key in sorted(all_keys):
        p = prior_map.get(key)
        c = current_map.get(key)

        ref = c or p
        fv_prior = p.fair_value if p else None
        fv_current = c.fair_value if c else None

        if fv_prior is None and fv_current is not None:
            status = "new"
        elif fv_prior is not None and fv_current is None:
            status = "exited"
        else:
            assert fv_prior is not None and fv_current is not None
            if fv_prior == 0:
                status = "new" if fv_current > 0 else "unchanged"
            else:
                pct = (fv_current - fv_prior) / abs(fv_prior) * 100
                if pct > 1:
                    status = "increased"
                elif pct < -1:
                    status = "decreased"
                else:
                    status = "unchanged"

        fv_change = None
        fv_change_pct = None
        if fv_prior is not None and fv_current is not None:
            fv_change = fv_current - fv_prior
            if fv_prior != 0:
                fv_change_pct = fv_change / abs(fv_prior) * 100

        changes.append(QoQChange(
            company_name=ref.company_name,
            industry=ref.industry,
            investment_type=ref.investment_type,
            ticker=ticker,
            prior_period=prior_period,
            current_period=current_period,
            prior_fair_value=fv_prior,
            current_fair_value=fv_current,
            fair_value_change=fv_change,
            fair_value_change_pct=fv_change_pct,
            prior_cost=p.cost if p else None,
            current_cost=c.cost if c else None,
            status=status,
        ))

    return changes


def summarize(changes: list[QoQChange]) -> dict:
    """Return high-level summary stats."""
    total_prior = sum(c.prior_fair_value or 0 for c in changes)
    total_current = sum(c.current_fair_value or 0 for c in changes)

    by_status: dict[str, int] = {}
    for c in changes:
        by_status[c.status] = by_status.get(c.status, 0) + 1

    top_gains = sorted(
        [c for c in changes if c.fair_value_change and c.fair_value_change > 0],
        key=lambda c: c.fair_value_change,
        reverse=True,
    )[:5]

    top_losses = sorted(
        [c for c in changes if c.fair_value_change and c.fair_value_change < 0],
        key=lambda c: c.fair_value_change,
    )[:5]

    return {
        "total_prior_fv": total_prior,
        "total_current_fv": total_current,
        "portfolio_change": total_current - total_prior,
        "by_status": by_status,
        "top_gains": top_gains,
        "top_losses": top_losses,
    }
