"""CME DataMine settlement data source.

Reads settlement data from local CSV files (seed or downloaded DataMine files).
The interface supports future extension to fetch from the CME DataMine API.
"""

from datetime import date
from pathlib import Path

from src.models.pydantic.settlements import SettlementPrice
from src.sources.cme.parser import parse_settlement_csv


class CMESettlementSource:
    """Settlement source that reads from local CSV files.

    In seed mode, reads from data/seed/cme_{symbol}_settlements.csv.
    In live mode (future), would download from DataMine first, then read.
    """

    def __init__(self, data_directory: Path | None = None) -> None:
        self.data_directory = data_directory or Path("data/seed")

    async def fetch_settlements(
        self, commodity_symbol: str, start_date: date, end_date: date
    ) -> list[SettlementPrice]:
        filename = f"cme_{commodity_symbol.lower()}_settlements.csv"
        filepath = self.data_directory / filename
        if not filepath.exists():
            return []

        all_settlements = parse_settlement_csv(filepath)

        return [s for s in all_settlements if start_date <= s.settlement_date <= end_date]
