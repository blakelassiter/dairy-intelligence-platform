"""Seed file source adapters that read CSVs and return Pydantic models.

Each adapter implements the corresponding Protocol from src/sources/protocol.py.
CSV files in data/seed/ have a comment header line starting with # that must be
skipped before reading the actual CSV data.
"""

import csv
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from src.models.pydantic.fred import FREDObservation
from src.models.pydantic.settlements import SettlementPrice
from src.models.pydantic.usda import USDARecord


def _read_csv_skip_comments(filepath: Path) -> list[dict[str, str]]:
    """Read a CSV file, skipping lines that start with #."""
    rows: list[dict[str, str]] = []
    with open(filepath, newline="") as f:
        # Skip comment lines at the top
        lines = [line for line in f if not line.startswith("#")]
    reader = csv.DictReader(lines)
    for row in reader:
        rows.append(row)
    return rows


class SeedSettlementSource:
    """Reads CME settlement data from seed CSV files.

    CSV format (per instrument file):
        settlement_date,commodity_symbol,contract_month,settlement_price,volume,open_interest

    The Pydantic SettlementPrice model uses 'price' not 'settlement_price',
    so we map the column name explicitly.
    """

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = data_dir or Path("data/seed")

    async def fetch_settlements(
        self, commodity_symbol: str, start_date: date, end_date: date
    ) -> list[SettlementPrice]:
        filename = f"cme_{commodity_symbol.lower()}_settlements.csv"
        filepath = self.data_dir / filename
        if not filepath.exists():
            return []

        rows = _read_csv_skip_comments(filepath)
        results: list[SettlementPrice] = []

        for row in rows:
            settlement_date = date.fromisoformat(row["settlement_date"])
            if settlement_date < start_date or settlement_date > end_date:
                continue

            results.append(
                SettlementPrice(
                    commodity_symbol=row["commodity_symbol"],
                    contract_month=date.fromisoformat(row["contract_month"]),
                    settlement_date=settlement_date,
                    price=Decimal(row["settlement_price"]),
                    volume=int(row["volume"]),
                    open_interest=int(row["open_interest"]),
                )
            )

        return results


class SeedUSDASource:
    """Reads USDA dairy data from seed CSV files.

    CSV format:
        commodity_desc,statisticcat_desc,unit_desc,state_name,year,freq_desc,
        reference_period_desc,value
    """

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = data_dir or Path("data/seed")

    def _read_usda_csv(self, filename: str, stat_category: str) -> list[USDARecord]:
        filepath = self.data_dir / filename
        if not filepath.exists():
            return []

        rows = _read_csv_skip_comments(filepath)
        results: list[USDARecord] = []

        for row in rows:
            if row["statisticcat_desc"] != stat_category:
                continue

            results.append(
                USDARecord(
                    commodity_desc=row["commodity_desc"],
                    statisticcat_desc=row["statisticcat_desc"],
                    unit_desc=row.get("unit_desc", ""),
                    state_name=row.get("state_name"),
                    year=int(row["year"]),
                    freq_desc=row["freq_desc"],
                    reference_period_desc=row["reference_period_desc"],
                    raw_value=row["value"],
                )
            )

        return results

    async def fetch_dairy_production(self, start_year: int, end_year: int) -> list[USDARecord]:
        results: list[USDARecord] = []
        for record in self._read_usda_csv("usda_dairy_production.csv", "PRODUCTION"):
            if start_year <= record.year <= end_year:
                results.append(record)
        return results

    async def fetch_dairy_prices(self, start_year: int, end_year: int) -> list[USDARecord]:
        results: list[USDARecord] = []
        for record in self._read_usda_csv("usda_dairy_prices.csv", "PRICE RECEIVED"):
            if start_year <= record.year <= end_year:
                results.append(record)
        return results

    async def fetch_cold_storage(self, start_year: int, end_year: int) -> list[USDARecord]:
        results: list[USDARecord] = []
        for record in self._read_usda_csv("usda_cold_storage.csv", "STOCKS IN COLD STORAGE"):
            if start_year <= record.year <= end_year:
                results.append(record)
        return results

    async def fetch_ndpsr_prices(self, start_year: int, end_year: int) -> list[USDARecord]:
        results: list[USDARecord] = []
        for record in self._read_usda_csv("usda_ndpsr_prices.csv", "PRICE RECEIVED"):
            if start_year <= record.year <= end_year:
                results.append(record)
        return results


class SeedAMSSource:
    """Reads AMS DataMart-format NDPSR and FMMO data from seed CSV.

    CSV format matches the normalized AMS schema:
        source_report,report_id,product,report_date,price,sales_volume,unit,frequency
    """

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = data_dir or Path("data/seed")

    def _read_records(self) -> list[dict[str, str]]:
        filepath = self.data_dir / "usda_ndpsr_prices.csv"
        if not filepath.exists():
            return []
        return _read_csv_skip_comments(filepath)

    async def fetch_ndpsr_prices(self, start_date: date, end_date: date) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for row in self._read_records():
            if row["source_report"] != "ndpsr":
                continue
            report_date = date.fromisoformat(row["report_date"])
            if report_date < start_date or report_date > end_date:
                continue
            results.append(
                {
                    "source_report": row["source_report"],
                    "report_id": row["report_id"],
                    "product": row["product"],
                    "report_date": row["report_date"],
                    "price": row["price"],
                    "sales_volume": int(row["sales_volume"]) if row["sales_volume"] else None,
                    "unit": row["unit"],
                    "frequency": row["frequency"],
                }
            )
        return results

    async def fetch_fmmo_prices(self, start_date: date, end_date: date) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for row in self._read_records():
            if row["source_report"] != "fmmo":
                continue
            report_date = date.fromisoformat(row["report_date"])
            if report_date < start_date or report_date > end_date:
                continue
            results.append(
                {
                    "source_report": row["source_report"],
                    "report_id": row["report_id"],
                    "product": row["product"],
                    "report_date": row["report_date"],
                    "price": row["price"],
                    "sales_volume": None,
                    "unit": row["unit"],
                    "frequency": row["frequency"],
                }
            )
        return results

    async def fetch_all_prices(self, start_date: date, end_date: date) -> list[dict[str, Any]]:
        ndpsr = await self.fetch_ndpsr_prices(start_date, end_date)
        fmmo = await self.fetch_fmmo_prices(start_date, end_date)
        return ndpsr + fmmo


class SeedFREDSource:
    """Reads FRED economic data from seed CSV files.

    CSV format:
        series_id,observation_date,value

    Multiple seed files are checked so that treasury rates and feed cost
    series can live in separate CSVs.
    """

    FRED_SEED_FILES = ["fred_treasury_rates.csv", "fred_feed_costs.csv"]

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = data_dir or Path("data/seed")

    async def fetch_series(
        self, series_id: str, start_date: date, end_date: date
    ) -> list[FREDObservation]:
        results: list[FREDObservation] = []

        for filename in self.FRED_SEED_FILES:
            filepath = self.data_dir / filename
            if not filepath.exists():
                continue

            rows = _read_csv_skip_comments(filepath)

            for row in rows:
                if row["series_id"] != series_id:
                    continue

                obs_date = date.fromisoformat(row["observation_date"])
                if obs_date < start_date or obs_date > end_date:
                    continue

                # FRED uses "." for missing values
                raw_value = row["value"].strip()
                value = None if raw_value == "." else Decimal(raw_value)

                results.append(
                    FREDObservation(
                        series_id=row["series_id"],
                        observation_date=obs_date,
                        value=value,
                    )
                )

        return results


class SeedCFTCSource:
    """Reads CFTC COT data from seed CSV file.

    CSV format:
        report_date,commodity,cme_symbol,open_interest,
        producer_merchant_long,producer_merchant_short,
        swap_dealer_long,swap_dealer_short,
        managed_money_long,managed_money_short,
        other_reportable_long,other_reportable_short,
        nonreportable_long,nonreportable_short
    """

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = data_dir or Path("data/seed")

    async def fetch_cot_data(self, start_year: int, end_year: int) -> list[dict[str, Any]]:
        filepath = self.data_dir / "cftc_cot_dairy.csv"
        if not filepath.exists():
            return []

        rows = _read_csv_skip_comments(filepath)
        results: list[dict[str, Any]] = []

        for row in rows:
            report_date = date.fromisoformat(row["report_date"])
            if report_date.year < start_year or report_date.year > end_year:
                continue

            results.append(
                {
                    "report_date": row["report_date"],
                    "commodity": row["commodity"],
                    "cme_symbol": row["cme_symbol"],
                    "open_interest": int(row["open_interest"]),
                    "producer_merchant_long": int(row["producer_merchant_long"]),
                    "producer_merchant_short": int(row["producer_merchant_short"]),
                    "swap_dealer_long": int(row["swap_dealer_long"]),
                    "swap_dealer_short": int(row["swap_dealer_short"]),
                    "managed_money_long": int(row["managed_money_long"]),
                    "managed_money_short": int(row["managed_money_short"]),
                    "other_reportable_long": int(row["other_reportable_long"]),
                    "other_reportable_short": int(row["other_reportable_short"]),
                    "nonreportable_long": int(row["nonreportable_long"]),
                    "nonreportable_short": int(row["nonreportable_short"]),
                }
            )

        return results
