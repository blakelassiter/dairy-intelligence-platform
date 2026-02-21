"""Shared type aliases for the dairy intelligence platform."""

from decimal import Decimal

# All prices use Decimal - never float
type Price = Decimal

# Volume of contracts traded
type Volume = int

# Exchange symbol string (e.g. "DC", "CSC")
type CommoditySymbol = str
