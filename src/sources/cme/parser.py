"""CME settlement CSV parsing.

Parses CSV rows into SettlementPrice Pydantic models, mapping column names
from the CSV format to model fields.
"""

import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

from src.models.pydantic.settlements import SettlementPrice


def parse_settlement_csv(filepath: Path) -> list[SettlementPrice]:
    """Parse a CME settlement CSV file into SettlementPrice models.

    CSV columns: settlement_date,commodity_symbol,contract_month,
                 settlement_price,volume,open_interest

    The Pydantic model uses 'price' instead of 'settlement_price'.
    """
    results: list[SettlementPrice] = []

    with open(filepath, newline="") as f:
        # Skip comment lines
        lines = [line for line in f if not line.startswith("#")]

    reader = csv.DictReader(lines)
    for row in reader:
        results.append(
            SettlementPrice(
                commodity_symbol=row["commodity_symbol"],
                contract_month=date.fromisoformat(row["contract_month"]),
                settlement_date=date.fromisoformat(row["settlement_date"]),
                price=Decimal(row["settlement_price"]),
                volume=int(row["volume"]),
                open_interest=int(row["open_interest"]),
            )
        )

    return results
