"""Map Yahoo sector/industry names to Sankar Stock Screener's beginner-friendly sector groups."""
from __future__ import annotations

_INDUSTRY_MAP = [
    # (substring in industry (lower case), group)  -- first match wins
    ("banks", "Banks"),
    ("insurance", "Insurance"),
    ("credit services", "Finance (NBFC)"),
    ("mortgage", "Finance (NBFC)"),
    ("financial conglomerates", "Finance (NBFC)"),
    ("asset management", "Capital Markets"),
    ("capital markets", "Capital Markets"),
    ("financial data", "Capital Markets"),
    ("aerospace", "Defence"),
    ("information technology", "IT & Software"),
    ("software", "IT & Software"),
    ("electronic components", "Capital Goods"),
    ("semiconductor", "Capital Goods"),
    ("scientific & technical instruments", "Capital Goods"),
    ("auto manufacturers", "Auto"),
    ("auto parts", "Auto"),
    ("recreational vehicles", "Auto"),
    ("farm & heavy construction", "Auto"),
    ("steel", "Metals & Mining"),
    ("aluminum", "Metals & Mining"),
    ("copper", "Metals & Mining"),
    ("metals & mining", "Metals & Mining"),
    ("coal", "Metals & Mining"),
    ("gold", "Metals & Mining"),
    ("silver", "Metals & Mining"),
    ("building materials", "Cement & Building"),
    ("building products", "Cement & Building"),
    ("chemicals", "Chemicals"),
    ("agricultural inputs", "Chemicals"),
    ("oil & gas", "Oil & Gas"),
    ("telecom", "Telecom & Media"),
]

_SECTOR_MAP = {
    "consumer defensive": "FMCG",
    "healthcare": "Pharma & Healthcare",
    "industrials": "Capital Goods",
    "utilities": "Power & Utilities",
    "real estate": "Realty",
    "communication services": "Telecom & Media",
    "consumer cyclical": "Consumer Discretionary",
    "energy": "Oil & Gas",
    "technology": "IT & Software",
    "financial services": "Finance (NBFC)",
    "basic materials": "Chemicals",
}


def sector_group(yahoo_sector: str | None, yahoo_industry: str | None) -> str:
    ind = (yahoo_industry or "").lower()
    for needle, group in _INDUSTRY_MAP:
        if needle in ind:
            return group
    return _SECTOR_MAP.get((yahoo_sector or "").lower(), "Others")
