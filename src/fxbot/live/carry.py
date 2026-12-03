"""Live carry signal from OANDA's actual financing rates.

Backtests used BIS policy rates, which were badly wrong for CNH, SGD, HKD and THB
(docs/results/2026-11-23-fx-xs-results.md). Live, the bot ranks currencies by what the account
would actually earn: OANDA's current long/short financing rates, net of its markup. It goes long
the ``n_long`` currencies that earn most when held long against USD, and short the ``n_short``
that earn most when shorted. A position is only taken if it earns positive financing.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping


def financing_rates(raw_instruments: Iterable[dict]) -> dict[str, tuple[float, float]]:
    """pair -> (longRate, shortRate), annual decimals, as OANDA reports them now."""
    out = {}
    for r in raw_instruments:
        fin = r.get("financing") or {}
        if r.get("type") == "CURRENCY" and "longRate" in fin:
            out[r["name"]] = (float(fin["longRate"]), float(fin["shortRate"]))
    return out


def _currency(pair: str) -> str:
    return pair.replace("USD", "").strip("_")


def carry_targets(
    rates: Mapping[str, tuple[float, float]],
    pairs: Iterable[str],
    *,
    n_long: int = 4,
    n_short: int = 4,
    eligible: set[str] | None = None,
) -> dict[str, int]:
    """Target per USD pair: +1 long the pair, -1 short it, 0 flat."""
    earn_long, earn_short = {}, {}
    pairs = list(pairs)
    for pair in pairs:
        if pair not in rates or (eligible is not None and pair not in eligible):
            continue
        long_rate, short_rate = rates[pair]
        ccy = _currency(pair)
        base_is_ccy = pair.startswith(f"{ccy}_")
        # Holding the currency long = long the pair if it's the base, else short the pair.
        earn_long[ccy] = long_rate if base_is_ccy else short_rate
        earn_short[ccy] = short_rate if base_is_ccy else long_rate
    longs = [c for c, r in sorted(earn_long.items(), key=lambda kv: (-kv[1], kv[0])) if r > 0]
    longs = longs[:n_long]
    shorts = [
        c for c, r in sorted(earn_short.items(), key=lambda kv: (-kv[1], kv[0]))
        if r > 0 and c not in longs
    ][:n_short]  # fmt: skip
    targets = {p: 0 for p in pairs}
    for pair in pairs:
        ccy = _currency(pair)
        sign = 1 if pair.startswith(f"{ccy}_") else -1
        if ccy in longs:
            targets[pair] = sign
        elif ccy in shorts:
            targets[pair] = -sign
    return targets


def cross_carry_targets(
    rates: Mapping[str, tuple[float, float]],
    pairs: Iterable[str],
    *,
    n: int,
    eligible: set[str] | None = None,
) -> dict[str, int]:
    """The ``n`` cross pairs (no USD) that earn the most financing, in their earning direction.

    Owner decision (2026-11-24): fill the slots the USD-pair ranking leaves free, up to 12
    positions, with no per-currency concentration limit.
    """
    pairs = list(pairs)
    scored = []
    for pair in pairs:
        if "USD" in pair.split("_") or pair not in rates:
            continue
        if eligible is not None and pair not in eligible:
            continue
        long_rate, short_rate = rates[pair]
        side, earn = (1, long_rate) if long_rate >= short_rate else (-1, short_rate)
        if earn > 0:
            scored.append((-earn, pair, side))
    targets = {p: 0 for p in pairs if "USD" not in p.split("_")}
    for _, pair, side in sorted(scored)[: max(n, 0)]:
        targets[pair] = side
    return targets


def combined_targets(
    rates: Mapping[str, tuple[float, float]],
    usd_pairs: Iterable[str],
    cross_pairs: Iterable[str],
    *,
    n_long: int,
    n_short: int,
    max_positions: int,
    eligible: set[str] | None = None,
) -> dict[str, int]:
    """USD-pair carry first, then the best-paying crosses fill the remaining slots.

    USD pairs get at most half the slots each way, so their picks never exceed
    ``max_positions`` and the cap drops the lowest-ranked picks, not whichever comes last.
    """
    n_long = min(n_long, (max_positions + 1) // 2)
    n_short = min(n_short, max_positions // 2)
    usd = carry_targets(rates, usd_pairs, n_long=n_long, n_short=n_short, eligible=eligible)
    used = sum(1 for v in usd.values() if v)
    cross = cross_carry_targets(rates, cross_pairs, n=max_positions - used, eligible=eligible)
    return {**usd, **cross}
