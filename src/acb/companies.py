"""The modern company panel (decided 2026-12-05, see CLAUDE.md)."""
from __future__ import annotations

# ticker -> (display name, group, fiscal-year-end month)
COMPANIES: dict[str, tuple[str, str, int]] = {
    "MSFT": ("Microsoft", "Hyperscaler", 6),
    "GOOGL": ("Alphabet", "Hyperscaler", 12),
    "AMZN": ("Amazon", "Hyperscaler", 12),
    "META": ("Meta", "Hyperscaler", 12),
    "ORCL": ("Oracle", "Hyperscaler", 5),
    "CRWV": ("CoreWeave", "Neocloud", 12),
    "NBIS": ("Nebius", "Neocloud", 12),
    "NVDA": ("Nvidia", "Chips & servers", 1),
    "AMD": ("AMD", "Chips & servers", 12),
    "AVGO": ("Broadcom", "Chips & servers", 10),
    "SMCI": ("Super Micro", "Chips & servers", 6),
    "EQIX": ("Equinix", "DC landlord", 12),
    "DLR": ("Digital Realty", "DC landlord", 12),
    "AAPL": ("Apple", "Control", 9),
}

GROUP_ORDER = ["Hyperscaler", "Neocloud", "Chips & servers", "DC landlord", "Control"]
