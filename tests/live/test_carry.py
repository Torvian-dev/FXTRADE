from fxbot.live.carry import (
    carry_targets,
    combined_targets,
    cross_carry_targets,
    financing_rates,
)
from tests.conftest import load_fixture

PAIRS = ["AUD_USD", "EUR_USD", "USD_JPY", "USD_TRY", "USD_MXN", "USD_CHF", "USD_THB"]
# (longRate, shortRate) as OANDA reports them: long earns diff - markup, short -diff - markup.
RATES = {
    "AUD_USD": (0.0008, -0.0208),   # AUD slightly above USD
    "EUR_USD": (-0.0246, 0.0042),   # EUR below USD
    "USD_JPY": (0.0182, -0.0390),   # JPY far below USD
    "USD_TRY": (-0.3759, 0.2843),   # TRY far above USD
    "USD_MXN": (-0.0418, 0.0158),   # MXN above USD
    "USD_CHF": (0.0302, -0.0531),   # CHF far below USD
    "USD_THB": (-0.1144, -0.1032),  # huge markup: neither side earns
}  # fmt: skip


def test_longs_high_yielders_shorts_low_yielders_with_pair_direction():
    t = carry_targets(RATES, PAIRS, n_long=2, n_short=2)
    assert t["USD_TRY"] == -1  # long TRY = short USD_TRY
    assert t["USD_MXN"] == -1  # long MXN
    assert t["USD_CHF"] == 1  # short CHF = long USD_CHF
    assert t["USD_JPY"] == 1  # short JPY
    assert t["AUD_USD"] == 0 and t["EUR_USD"] == 0


def test_only_positions_that_earn_financing():
    t = carry_targets(RATES, PAIRS, n_long=4, n_short=4)
    assert t["USD_THB"] == 0  # pays financing either way
    assert t["AUD_USD"] == 1  # earns 0.08% long: included when there's room
    assert t["EUR_USD"] == -1  # short EUR earns 0.42%


def test_ineligible_pairs_excluded():
    t = carry_targets(RATES, PAIRS, n_long=2, n_short=2, eligible=set(PAIRS) - {"USD_TRY"})
    assert t["USD_TRY"] == 0 and t["USD_MXN"] == -1


def test_financing_rates_parsed_from_real_oanda_fields():
    rates = financing_rates(load_fixture("oanda_instruments.json")["instruments"])
    assert set(rates) == {"EUR_USD"}
    long_rate, short_rate = rates["EUR_USD"]
    assert isinstance(long_rate, float) and isinstance(short_rate, float)


CROSS = {
    "ZAR_JPY": (0.0379, -0.0757),   # long earns
    "CHF_ZAR": (-0.0900, 0.0500),   # short earns
    "AUD_CHF": (0.0381, -0.0600),
    "EUR_GBP": (-0.0200, 0.0033),
    "CHF_JPY": (-0.0200, -0.0150),  # neither side earns
}  # fmt: skip


def test_cross_carry_picks_best_earning_side_and_skips_payers():
    t = cross_carry_targets(CROSS, list(CROSS), n=3)
    assert t == {"ZAR_JPY": 1, "CHF_ZAR": -1, "AUD_CHF": 1, "EUR_GBP": 0, "CHF_JPY": 0}
    assert sum(1 for v in cross_carry_targets(CROSS, list(CROSS), n=10).values() if v) == 4


def test_cross_carry_ignores_usd_pairs_and_ineligible():
    t = cross_carry_targets({**CROSS, **RATES}, list(CROSS) + PAIRS, n=10,
                            eligible=set(CROSS) - {"ZAR_JPY"})  # fmt: skip
    assert "USD_TRY" not in t and t["ZAR_JPY"] == 0


def test_combined_fills_slots_left_by_usd_pairs_up_to_max():
    t = combined_targets({**RATES, **CROSS}, PAIRS, list(CROSS), n_long=2, n_short=2,
                         max_positions=6)  # fmt: skip
    usd = [p for p in PAIRS if t[p]]
    cross = [p for p in CROSS if t[p]]
    assert len(usd) == 4 and len(cross) == 2  # 4 USD positions, crosses fill the other 2
    assert set(cross) == {"CHF_ZAR", "AUD_CHF"}  # the two best-paying crosses


def test_combined_never_exceeds_max_positions_even_with_more_usd_picks():
    # Default 4 long + 4 short USD picks into 6 slots: USD gets 3 + 3, the lowest-ranked drop.
    t = combined_targets({**RATES, **CROSS}, PAIRS, list(CROSS), n_long=4, n_short=4,
                         max_positions=6)  # fmt: skip
    assert sum(1 for v in t.values() if v) <= 6
    expected = carry_targets(RATES, PAIRS, n_long=3, n_short=3)
    assert {p: t[p] for p in PAIRS} == expected


def test_combined_unchanged_when_max_positions_has_room():
    t = combined_targets({**RATES, **CROSS}, PAIRS, list(CROSS), n_long=4, n_short=4,
                         max_positions=16)  # fmt: skip
    assert {p: t[p] for p in PAIRS} == carry_targets(RATES, PAIRS, n_long=4, n_short=4)
