"""fxbot: automated forex trading on OANDA, practice account first."""

__version__ = "0.1.0"

#: The currency pairs the bot trades (OANDA instrument names).
DEFAULT_INSTRUMENTS: tuple[str, ...] = ("EUR_USD", "GBP_USD", "USD_JPY", "AUD_USD")
