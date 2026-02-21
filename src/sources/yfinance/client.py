"""Yahoo Finance client for CME dairy futures settlement data.

Fetches individual contract month settlement prices for all dairy instruments.
Yahoo Finance "Close" price for futures IS the daily settlement price.

Includes per-contract retry with adaptive rate limiting: on consecutive
failures the inter-request delay increases automatically to avoid 429s.
"""

import time
from datetime import date
from decimal import Decimal, InvalidOperation

import structlog
import yfinance as yf
from dateutil.relativedelta import relativedelta

from src.core.retry import calculate_backoff
from src.models.pydantic.settlements import SettlementPrice

logger = structlog.get_logger(__name__)

MONTH_CODES: dict[int, str] = {
    1: "F",
    2: "G",
    3: "H",
    4: "J",
    5: "K",
    6: "M",
    7: "N",
    8: "Q",
    9: "U",
    10: "V",
    11: "X",
    12: "Z",
}

# Primary instruments available on Yahoo Finance
CME_INSTRUMENTS: dict[str, str] = {
    "DC": "Class III Milk",
    "CSC": "Cash-Settled Cheese",
    "CB": "Cash-Settled Butter",
    "DY": "Dry Whey",
    "GDK": "Class IV Milk",
    "GNF": "Nonfat Dry Milk",
}

# BLK may not be available on Yahoo Finance
OPTIONAL_INSTRUMENTS: dict[str, str] = {
    "BLK": "Block Cheese",
}

# Retry configuration for yfinance (higher volume, more risk of rate limiting)
MAX_RETRIES_PER_CONTRACT = 3
CONSECUTIVE_FAILURE_PAUSE = 30.0
CONSECUTIVE_FAILURE_THRESHOLD = 3


def generate_contract_symbols(
    cme_symbol: str,
    months_back: int = 24,
    months_forward: int = 18,
) -> list[tuple[str, date]]:
    """Generate Yahoo Finance ticker symbols for contract months.

    Returns (yahoo_symbol, contract_month_date) pairs covering the
    range from months_back before today to months_forward after today.
    """
    symbols: list[tuple[str, date]] = []
    today = date.today()
    start = today - relativedelta(months=months_back)
    end = today + relativedelta(months=months_forward)

    current = date(start.year, start.month, 1)
    while current <= end:
        month_code = MONTH_CODES[current.month]
        year_code = str(current.year)[-2:]
        yahoo_symbol = f"{cme_symbol}{month_code}{year_code}.CME"
        symbols.append((yahoo_symbol, current))
        current += relativedelta(months=1)

    return symbols


class YFinanceSettlementSource:
    """Fetches CME dairy futures settlement prices from Yahoo Finance.

    Conforms to the SettlementSource protocol. Fetches individual contract
    months and returns SettlementPrice models with Decimal prices.

    Implements adaptive rate limiting: the delay between requests starts
    at delay_seconds and doubles on each consecutive failure, resetting
    after a successful fetch. After CONSECUTIVE_FAILURE_THRESHOLD
    consecutive failures, pauses for 30 seconds before continuing.
    """

    def __init__(
        self,
        delay_seconds: float = 0.5,
        months_back: int = 24,
        months_forward: int = 18,
    ) -> None:
        self.base_delay = delay_seconds
        self.months_back = months_back
        self.months_forward = months_forward

    async def fetch_settlements(
        self,
        commodity_symbol: str,
        start_date: date,
        end_date: date,
    ) -> list[SettlementPrice]:
        """Fetch settlement prices for a single commodity across all contract months.

        Generates contract month symbols, fetches each from Yahoo Finance,
        filters to the requested date range and returns SettlementPrice models.
        """
        all_instruments = {**CME_INSTRUMENTS, **OPTIONAL_INSTRUMENTS}
        if commodity_symbol not in all_instruments:
            logger.warning("unknown_symbol", symbol=commodity_symbol)
            return []

        contracts = generate_contract_symbols(
            commodity_symbol, self.months_back, self.months_forward
        )

        results: list[SettlementPrice] = []
        fetched = 0
        empty = 0
        consecutive_failures = 0
        current_delay = self.base_delay

        for yahoo_symbol, contract_date in contracts:
            records = self._fetch_contract_with_retry(
                yahoo_symbol, commodity_symbol, contract_date, start_date, end_date
            )
            if records:
                results.extend(records)
                fetched += 1
                consecutive_failures = 0
                current_delay = self.base_delay
            elif records is not None:
                # Empty list means no data (expired/nonexistent contract)
                empty += 1
                consecutive_failures = 0
                current_delay = self.base_delay
            else:
                # None means fetch failed after retries
                empty += 1
                consecutive_failures += 1
                if consecutive_failures >= CONSECUTIVE_FAILURE_THRESHOLD:
                    logger.warning(
                        "yfinance_consecutive_failures",
                        count=consecutive_failures,
                        pause_seconds=CONSECUTIVE_FAILURE_PAUSE,
                        commodity=commodity_symbol,
                    )
                    time.sleep(CONSECUTIVE_FAILURE_PAUSE)
                    consecutive_failures = 0
                    current_delay = self.base_delay * 4
                else:
                    current_delay = min(current_delay * 2, 10.0)

            time.sleep(current_delay)

        logger.info(
            "yfinance_symbol_complete",
            commodity=commodity_symbol,
            contracts_with_data=fetched,
            contracts_empty=empty,
            total_records=len(results),
        )
        return results

    def _fetch_contract_with_retry(
        self,
        yahoo_symbol: str,
        cme_symbol: str,
        contract_date: date,
        start_date: date,
        end_date: date,
    ) -> list[SettlementPrice] | None:
        """Fetch a single contract with retry on transient errors.

        Returns:
            list of SettlementPrice on success (may be empty for expired contracts)
            None if all retries failed (indicates possible rate limiting)
        """
        for attempt in range(MAX_RETRIES_PER_CONTRACT):
            result = self._fetch_contract(
                yahoo_symbol, cme_symbol, contract_date, start_date, end_date
            )
            if result is not None:
                return result

            # None from _fetch_contract means an exception occurred
            if attempt < MAX_RETRIES_PER_CONTRACT - 1:
                delay = calculate_backoff(attempt, base_delay=1.0, max_delay=10.0)
                logger.warning(
                    "yfinance_contract_retry",
                    symbol=yahoo_symbol,
                    attempt=attempt + 1,
                    wait_seconds=round(delay, 1),
                )
                time.sleep(delay)

        logger.warning(
            "yfinance_contract_failed",
            symbol=yahoo_symbol,
            attempts=MAX_RETRIES_PER_CONTRACT,
        )
        return None

    def _fetch_contract(
        self,
        yahoo_symbol: str,
        cme_symbol: str,
        contract_date: date,
        start_date: date,
        end_date: date,
    ) -> list[SettlementPrice] | None:
        """Fetch history for a single contract month from Yahoo Finance.

        Returns:
            list of SettlementPrice on success (may be empty)
            None on exception (signals caller to retry)
        """
        try:
            ticker = yf.Ticker(yahoo_symbol)
            hist = ticker.history(period="max")

            if hist.empty:
                logger.debug("yfinance_no_data", symbol=yahoo_symbol)
                return []

            records: list[SettlementPrice] = []
            for idx, row in hist.iterrows():
                settlement_date = idx.date()

                # Filter to requested date range
                if settlement_date < start_date or settlement_date > end_date:
                    continue

                close_price = row["Close"]
                if close_price is None or close_price <= 0:
                    continue

                try:
                    price = Decimal(str(close_price))
                except (InvalidOperation, ValueError):
                    logger.warning(
                        "invalid_price",
                        symbol=yahoo_symbol,
                        date=settlement_date.isoformat(),
                        raw_value=close_price,
                    )
                    continue

                volume_raw = row.get("Volume", 0)
                volume = int(volume_raw) if volume_raw is not None else 0

                records.append(
                    SettlementPrice(
                        commodity_symbol=cme_symbol,
                        contract_month=contract_date,
                        settlement_date=settlement_date,
                        price=price,
                        volume=volume,
                        open_interest=None,
                    )
                )

            logger.debug(
                "contract_fetched",
                symbol=yahoo_symbol,
                records=len(records),
            )
            return records

        except Exception as e:
            # Return None to signal a retryable failure
            logger.debug("yfinance_fetch_error", symbol=yahoo_symbol, error=str(e))
            return None
