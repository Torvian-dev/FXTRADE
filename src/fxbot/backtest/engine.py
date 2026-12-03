"""Event-driven, bar-by-bar backtester over H1 bid/ask candles.

Execution model (deliberately conservative):
- Signals are decided at a bar's close and filled at the NEXT bar's open.
- Longs buy at the ask and sell at the bid; shorts the reverse, so spread is always paid.
- Slippage is added against us on every fill.
- Stops are checked against the bar's bid low (longs) / ask high (shorts). If price gaps
  through the stop, the fill is at the (worse) open, not the stop.
- A stop can trigger on the same bar as the entry.
- P/L is converted to the account currency using mid prices at the bar's open.

- A strategy may define ``should_exit(direction, bars_held, row)``; if it returns True at a
  bar's close, the position is closed at the next bar's open (reason "exit").
- Overnight financing is charged (never credited) at ``financing_annual`` of position value,
  pro rata for the time held. This is conservative: real swaps are sometimes a credit.
  Alternatively a ``financing_model`` with ``accrual(instrument, direction, t0, t1)`` (fraction
  of position value earned, negative when paid) replaces the flat charge, e.g. FX carry.

- ``max_gross_exposure`` (spot) caps new purchases at the cash available: realised balance x
  the multiple, minus the cost basis of open positions. Unrealised gains can't be spent.
- With instrument specs, sizing respects each market's unit step and minimum size, slippage
  uses its pip size, and margin use is tracked (``exposure``) from its margin rate.

Not modelled yet: margin limits are measured, not enforced; the phase 3 risk limits.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from fxbot.instruments import Instrument, InstrumentSpec, conversion_rate
from fxbot.risk import position_units
from fxbot.strategy import Direction, Strategy


@dataclass(frozen=True)
class BacktestConfig:
    account_ccy: str = "GBP"
    initial_equity: float = 100.0
    risk_fraction: float = 0.005
    slippage_pips: float = 0.5
    max_units: float | None = None
    financing_annual: float = 0.03
    #: Exchange fee as a fraction of trade value, charged on entry AND exit (crypto).
    fee_rate: float = 0.0
    #: Spot trading: total position value capped at this multiple of equity (1.0 = no
    #: leverage). New entries are shrunk to fit, or skipped. None = no cap.
    max_gross_exposure: float | None = None


@dataclass
class _Position:
    instrument: str
    direction: Direction
    units: float
    entry_time: pd.Timestamp
    entry_price: float
    stop: float
    initial_stop: float
    risk_amount: float
    bars_held: int = 0
    entry_fee: float = 0.0


@dataclass
class BacktestResult:
    trades: pd.DataFrame
    equity: pd.Series  # account equity (balance + open P/L) at each bar close
    config: BacktestConfig
    strategy: str
    skipped_signals: int = 0
    notes: list[str] = field(default_factory=list)
    #: Per bar close: open positions, margin used / equity, open risk (to stops) / equity.
    exposure: pd.DataFrame | None = None
    instrument_classes: dict[str, str] | None = None


TRADE_COLUMNS = [
    "instrument", "direction", "units", "entry_time", "entry_price", "initial_stop",
    "exit_time", "exit_price", "exit_reason", "financing", "fees", "pnl", "risk_amount",
    "r_multiple",
]  # fmt: skip


class Backtester:
    def __init__(
        self,
        strategy: Strategy,
        config: BacktestConfig | None = None,
        specs: dict[str, InstrumentSpec] | None = None,
        financing_model=None,
    ) -> None:
        self.strategy = strategy
        self.config = config or BacktestConfig()
        self.specs = specs or {}
        self.financing_model = financing_model

    def run(
        self,
        h1: dict[str, pd.DataFrame],
        h4: dict[str, pd.DataFrame],
        conversion: dict[str, pd.DataFrame] | None = None,
    ) -> BacktestResult:
        cfg, strat = self.config, self.strategy
        instruments = sorted(h1)
        prepared = {}
        for i in instruments:
            frame = h1[i].copy()
            frame.attrs["instrument"] = i  # lets cross-sectional strategies look up targets
            prepared[i] = strat.prepare(frame, h4[i])
        timeline = pd.DatetimeIndex(sorted(set().union(*(df.index for df in h1.values()))))

        # Mid prices at each bar's open/close for every instrument we hold prices for,
        # forward-filled over the common timeline, used for currency conversion.
        price_frames = {**(conversion or {}), **h1}
        open_mids = (
            pd.DataFrame({k: (v["bid_o"] + v["ask_o"]) / 2 for k, v in price_frames.items()})
            .reindex(timeline)
            .ffill()
        )
        close_mids = (
            pd.DataFrame({k: (v["bid_c"] + v["ask_c"]) / 2 for k, v in price_frames.items()})
            .reindex(timeline)
            .ffill()
        )

        def rate(inst: str, mids: pd.Series) -> float:
            return conversion_rate(Instrument(inst).quote, cfg.account_ccy, mids.dropna())

        positions: dict[str, _Position] = {}
        pending: dict[str, tuple[Direction, pd.Series]] = {}
        pending_exit: set[str] = set()
        should_exit = getattr(strat, "should_exit", None)
        trades: list[dict] = []
        balance = cfg.initial_equity
        equity_now = cfg.initial_equity
        equity_curve = np.empty(len(timeline))
        exposure = np.zeros((len(timeline), 3))  # open positions, margin/equity, open risk/equity
        specs = self.specs

        def pip(inst: str) -> float:
            return specs[inst].pip if inst in specs else Instrument(inst).pip

        def sizing_limits(inst: str) -> dict:
            if inst in specs:
                return {"units_step": specs[inst].units_step, "min_units": specs[inst].min_units}
            return {"units_step": 1.0, "min_units": 1.0}

        skipped = 0
        row_pos = {i: prepared[i].index.get_indexer(timeline) for i in instruments}

        def close(pos: _Position, t: pd.Timestamp, price: float, reason: str, fx: float) -> None:
            nonlocal balance
            days_held = (t - pos.entry_time).total_seconds() / 86400
            notional = pos.units * pos.entry_price * fx
            if self.financing_model is not None:
                accrued = self.financing_model.accrual(
                    pos.instrument, int(pos.direction), pos.entry_time, t
                )
                financing = -notional * accrued  # cost: positive when we pay
            else:
                financing = notional * cfg.financing_annual * days_held / 365
            fees = pos.entry_fee + pos.units * price * fx * cfg.fee_rate
            pnl = pos.direction * (price - pos.entry_price) * pos.units * fx - financing - fees
            balance += pnl
            trades.append(
                {
                    "instrument": pos.instrument,
                    "direction": pos.direction.name,
                    "units": pos.units,
                    "entry_time": pos.entry_time,
                    "entry_price": pos.entry_price,
                    "initial_stop": pos.initial_stop,
                    "exit_time": t,
                    "exit_price": price,
                    "exit_reason": reason,
                    "financing": financing,
                    "fees": fees,
                    "pnl": pnl,
                    "risk_amount": pos.risk_amount,
                    "r_multiple": pnl / pos.risk_amount if pos.risk_amount else np.nan,
                }  # fmt: skip
            )

        for k, t in enumerate(timeline):
            omids = open_mids.iloc[k]
            # ---- intrabar: fills at the open, then stop checks
            for inst in instruments:
                j = row_pos[inst][k]
                if j < 0:
                    continue  # no bar for this instrument at t
                bar = prepared[inst].iloc[j]
                slip = cfg.slippage_pips * pip(inst)
                fx = rate(inst, omids)

                if inst in pending:
                    direction, signal_row = pending.pop(inst)
                    fill = (
                        bar["ask_o"] + slip if direction is Direction.LONG else bar["bid_o"] - slip
                    )
                    stop = strat.initial_stop(direction, fill, signal_row)
                    unit_cap = cfg.max_units
                    if cfg.max_gross_exposure is not None:
                        # Spot: you can only spend cash. Cash = realised balance minus what's
                        # already invested (cost basis). Unrealised gains are NOT spendable.
                        cost_basis = sum(
                            p.units * p.entry_price * rate(p.instrument, omids)
                            for p in positions.values()
                        )
                        room = max(0.0, cfg.max_gross_exposure * balance - cost_basis)
                        per_unit = fill * fx * (1 + cfg.fee_rate)  # the fee is paid in cash too
                        room_units = room / per_unit if per_unit > 0 else 0.0
                        unit_cap = room_units if unit_cap is None else min(unit_cap, room_units)
                    units = position_units(
                        equity=equity_now, risk_fraction=cfg.risk_fraction, entry_price=fill,
                        stop_price=stop, quote_to_account=fx, max_units=unit_cap,
                        **sizing_limits(inst),
                    )  # fmt: skip
                    if units > 0:
                        positions[inst] = _Position(
                            inst, direction, units, t, fill, stop, stop,
                            units * abs(fill - stop) * fx,
                            entry_fee=units * fill * fx * cfg.fee_rate,
                        )  # fmt: skip
                    else:
                        skipped += 1

                pos = positions.get(inst)
                if pos is None:
                    continue
                if inst in pending_exit:
                    pending_exit.discard(inst)
                    long = pos.direction is Direction.LONG
                    close(pos, t, bar["bid_o"] - slip if long else bar["ask_o"] + slip, "exit", fx)
                    del positions[inst]
                    continue
                if pos.direction is Direction.LONG and bar["bid_l"] <= pos.stop:
                    close(pos, t, min(pos.stop, bar["bid_o"]) - slip, "stop", fx)
                    del positions[inst]
                elif pos.direction is Direction.SHORT and bar["ask_h"] >= pos.stop:
                    close(pos, t, max(pos.stop, bar["ask_o"]) + slip, "stop", fx)
                    del positions[inst]

            # ---- at the close: trail stops, new signals, mark to market
            cmids = close_mids.iloc[k]
            open_pl = margin = open_risk = 0.0
            for inst in instruments:
                j = row_pos[inst][k]
                if j < 0:
                    continue
                row = prepared[inst].iloc[j]
                pos = positions.get(inst)
                if pos is not None:
                    pos.bars_held += 1
                    pos.stop = strat.update_stop(pos.direction, pos.stop, row)
                    if should_exit is not None and should_exit(pos.direction, pos.bars_held, row):
                        pending_exit.add(inst)
                elif inst not in pending:
                    signal = strat.entry_signal(row)
                    if signal is not None:
                        pending[inst] = (signal, row)
            for inst, pos in positions.items():
                j = row_pos[inst][k]
                frame = prepared[inst]
                last = frame.iloc[j] if j >= 0 else frame.loc[:t].iloc[-1]
                mark = last["bid_c"] if pos.direction is Direction.LONG else last["ask_c"]
                fx_close = rate(inst, cmids)
                open_pl += pos.direction * (mark - pos.entry_price) * pos.units * fx_close
                margin_rate = specs[inst].margin_rate if inst in specs else 0.0
                margin += pos.units * mark * fx_close * margin_rate
                open_risk += max(0.0, pos.direction * (mark - pos.stop)) * pos.units * fx_close
            equity_now = balance + open_pl
            equity_curve[k] = equity_now
            if equity_now > 0:
                exposure[k] = (len(positions), margin / equity_now, open_risk / equity_now)

        # Close anything still open at the final close.
        t_end = timeline[-1]
        for inst, pos in list(positions.items()):
            last = prepared[inst].loc[:t_end].iloc[-1]
            mark = last["bid_c"] if pos.direction is Direction.LONG else last["ask_c"]
            close(pos, t_end, mark, "end_of_data", rate(inst, close_mids.iloc[-1]))

        trades_df = pd.DataFrame(trades, columns=TRADE_COLUMNS)
        equity = pd.Series(equity_curve, index=timeline, name="equity")
        if trades:
            equity.iloc[-1] = balance
        exposure_df = pd.DataFrame(
            exposure, index=timeline, columns=["open_positions", "margin_used", "open_risk"]
        )
        notes = ["financing: rate-differential model"] if self.financing_model else []
        return BacktestResult(
            trades_df,
            equity,
            cfg,
            strat.name,
            skipped_signals=skipped,
            notes=notes,
            exposure=exposure_df,
        )
