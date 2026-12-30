"""Numeri scritti all'italiana."""

from __future__ import annotations


def eur(x: float) -> str:
    """Formatta all'italiana: 1234.5 -> '1.234,50'."""
    return f"{x:,.2f}".translate(str.maketrans(",.", ".,"))


def numero(x: float) -> str:
    """Formatta senza decimali inutili: 28000 -> '28.000', 22.5 -> '22,5'."""
    return f"{x:,.10g}".translate(str.maketrans(",.", ".,"))
