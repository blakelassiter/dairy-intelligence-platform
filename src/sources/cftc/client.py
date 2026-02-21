"""CFTC Commitments of Traders data client.

Fetches disaggregated COT report data for dairy futures from the CFTC
using the cot_reports library. No API key required.

The cot_reports library downloads annual ZIP files from the CFTC website
and parses them into pandas DataFrames. We extract dairy-specific rows,
normalize column names and map CFTC market names to CME symbols.

Uses the shared retry utility for transient download failures.
"""

import os
import tempfile
from typing import Any

import structlog

from src.core.retry import retry_sync_call

logger = structlog.get_logger(__name__)

# CFTC market name -> CME symbol mapping (confirmed from live data)
MARKET_TO_SYMBOL: dict[str, str] = {
    "MILK, Class III - CHICAGO MERCANTILE EXCHANGE": "DC",
    "CHEESE (CASH-SETTLED) - CHICAGO MERCANTILE EXCHANGE": "CSC",
    "BUTTER (CASH SETTLED) - CHICAGO MERCANTILE EXCHANGE": "CB",
    "CME MILK IV - CHICAGO MERCANTILE EXCHANGE": "GDK",
    "NON FAT DRY MILK - CHICAGO MERCANTILE EXCHANGE": "GNF",
}

# Friendly commodity names for downstream display
SYMBOL_TO_COMMODITY: dict[str, str] = {
    "DC": "MILK, CLASS III",
    "CSC": "CHEESE, CASH-SETTLED",
    "CB": "BUTTER, CASH-SETTLED",
    "GDK": "MILK, CLASS IV",
    "GNF": "NONFAT DRY MILK",
    "DY": "DRY WHEY",
}

# All dairy market name patterns for filtering
_DAIRY_FILTER = "MILK|CHEESE|BUTTER|WHEY|NONFAT"


def _normalize_row(row: dict[str, Any], market_name: str) -> dict[str, Any]:
    """Normalize a raw cot_reports row into our standard schema.

    Handles the inconsistent column naming in the CFTC disaggregated
    report (e.g. ``Swap_Positions_Long_All`` vs ``Swap__Positions_Short_All``
    with double underscore).
    """
    cme_symbol = MARKET_TO_SYMBOL.get(market_name, "")
    commodity = SYMBOL_TO_COMMODITY.get(cme_symbol, market_name.split(" - ")[0])

    return {
        "report_date": str(row.get("Report_Date_as_YYYY-MM-DD", "")),
        "commodity": commodity,
        "cme_symbol": cme_symbol,
        "open_interest": int(row.get("Open_Interest_All", 0)),
        "producer_merchant_long": int(row.get("Prod_Merc_Positions_Long_All", 0)),
        "producer_merchant_short": int(row.get("Prod_Merc_Positions_Short_All", 0)),
        "swap_dealer_long": int(row.get("Swap_Positions_Long_All", 0)),
        "swap_dealer_short": int(row.get("Swap__Positions_Short_All", 0)),
        "managed_money_long": int(row.get("M_Money_Positions_Long_All", 0)),
        "managed_money_short": int(row.get("M_Money_Positions_Short_All", 0)),
        "other_reportable_long": int(row.get("Other_Rept_Positions_Long_All", 0)),
        "other_reportable_short": int(row.get("Other_Rept_Positions_Short_All", 0)),
        "nonreportable_long": int(row.get("NonRept_Positions_Long_All", 0)),
        "nonreportable_short": int(row.get("NonRept_Positions_Short_All", 0)),
    }


def _download_cot_year(year: int) -> Any:
    """Download and parse a single year of COT data with retry."""
    import cot_reports as cot

    original_cwd = os.getcwd()
    with tempfile.TemporaryDirectory() as tmpdir:
        os.chdir(tmpdir)
        try:
            return cot.cot_year(year=year, cot_report_type="disaggregated_fut")
        finally:
            os.chdir(original_cwd)


class CFTCClient:
    """Fetches CFTC Commitments of Traders data for dairy futures.

    Uses the ``cot_reports`` library to download and parse the CFTC
    disaggregated futures report. Downloads are cached by year.
    """

    async def fetch_cot_data(self, start_year: int, end_year: int) -> list[dict[str, Any]]:
        """Fetch disaggregated COT data for dairy futures.

        Args:
            start_year: First year to fetch (inclusive).
            end_year: Last year to fetch (inclusive).

        Returns:
            List of normalized COT record dicts.
        """
        all_records: list[dict[str, Any]] = []

        for year in range(start_year, end_year + 1):
            logger.info("cftc_fetch_year", year=year)
            try:
                df = retry_sync_call(
                    _download_cot_year,
                    year,
                    base_delay=2.0,
                    source_name="cftc",
                )

                # Filter to dairy contracts
                dairy = df[
                    df["Market_and_Exchange_Names"].str.contains(
                        _DAIRY_FILTER, case=False, na=False
                    )
                ]

                for _, row in dairy.iterrows():
                    market_name = row["Market_and_Exchange_Names"]
                    if market_name not in MARKET_TO_SYMBOL:
                        continue
                    record = _normalize_row(row.to_dict(), market_name)
                    all_records.append(record)

                logger.info(
                    "cftc_year_complete",
                    year=year,
                    record_count=len(dairy),
                )
            except Exception:
                logger.warning(
                    "cftc_year_failed",
                    year=year,
                    exc_info=True,
                )

        logger.info("cftc_fetch_complete", total_records=len(all_records))
        return all_records
