"""IRPEF, detrazioni, bonus e addizionale regionale."""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

from .constants import (
    DETRAZIONE_AGGIUNTA,
    DETRAZIONE_BASE,
    DETRAZIONE_EXTRA,
    DETRAZIONE_MINIMA,
    DETRAZIONE_PIENA,
    REGIONI,
)
from .models import Benefici, RigheIrpef, Tabella


def cent(x: float) -> float:
    """Arrotonda al centesimo, con i mezzi centesimi lontano da zero.

    round() di Python arrotonda i mezzi al pari più vicino, un cedolino no.
    Il termine 1e-7 compensa gli errori binari: 1.005 è memorizzato come 1.00499...
    """
    return math.copysign(math.floor(abs(x) * 100 + 1e-7 + 0.5) / 100, x) + 0.0


def scaglioni(reddito: float, tabella: Tabella) -> float:
    """Imposta a scaglioni: ogni aliquota colpisce solo la parte di reddito nella sua fascia.

    >>> scaglioni(30000, [(0, 0.23), (28000, 0.33), (50000, 0.43)])
    7100.0
    """
    limiti = [da for da, _ in tabella[1:]] + [math.inf]
    return sum(
        al * max(0, min(reddito, fino) - da) for (da, al), fino in zip(tabella, limiti)
    )


def tabella_irpef(legge: Tabella, righe: Optional[RigheIrpef]) -> Tabella:
    """Converte gli scaglioni dell'utente nella forma usata dal calcolo.

    Da [(28000, 23), (55000, 33), (None, 43)] (fino a, %) a [(0, 0.23), (28000, 0.33), ...] (da, aliquota).
    Un None prende il valore di legge, se le righe sono tante quante quelle di legge.
    Solleva ValueError se manca un valore o se i limiti non sono crescenti.
    """
    if not righe:
        return legge

    # I campi vuoti prendono il valore di legge
    if len(righe) == len(legge):
        limiti = [da for da, _ in legge[1:]] + [None]
        complete: List[Tuple[Optional[float], Optional[float]]] = []
        for (fino, al), limite, (_, al_legge) in zip(righe, limiti, legge):
            complete.append(
                (
                    limite if fino is None else fino,
                    100 * al_legge if al is None else al,
                )
            )
        righe = complete

    # Ogni scaglione parte dove finisce il precedente
    inizi = [0.0] + [fino for fino, _ in righe[:-1] if fino is not None]
    aliquote = [al for _, al in righe if al is not None]

    if not len(inizi) == len(aliquote) == len(righe):
        raise ValueError(
            "Aliquote IRPEF: se cambi il numero di scaglioni, compila tutti i campi."
        )

    crescenti = all(x < y for x, y in zip(inizi, inizi[1:]))
    if not crescenti or not all(0 <= al <= 100 for al in aliquote):
        raise ValueError(
            "Controlla le aliquote IRPEF: ogni limite deve superare il precedente "
            "e le aliquote vanno da 0 a 100."
        )

    return [(da, al / 100) for da, al in zip(inizi, aliquote)]


def addizionale_regionale(reddito: float, regione: str) -> float:
    """Addizionale regionale annua, con le regole particolari indicate in REGIONI."""
    r = REGIONI[regione]
    if "piatta" in r and reddito <= r["piatta"][0]:
        return reddito * r["piatta"][1] / 100

    limiti = (0, 15000, 28000, 50000)
    tabella: Tabella = [(da, al / 100) for da, al in zip(limiti, r["al"])]
    imposta = scaglioni(reddito, tabella)

    if "detr" in r and r["detr"][0] < reddito <= r["detr"][1]:
        imposta -= r["detr"][2]

    return max(0, imposta)


def detrazione_lavoro(reddito: float, quota: float = 1) -> float:
    """Detrazione per lavoro dipendente (art. 13 TUIR, commi 1 e 1.1).

    quota è la parte di anno lavorata, da 0 a 1. Il comma 6 vuole che i rapporti tra redditi
    si prendano con le prime quattro cifre decimali.

    >>> round(detrazione_lavoro(25000), 2), round(detrazione_lavoro(35000), 2)
    (2184.53, 1367.24)
    """

    def rapporto(numeratore: float, denominatore: float) -> float:
        return math.floor(numeratore / denominatore * 10000) / 10000

    if reddito <= 15000:
        detrazione = max(DETRAZIONE_MINIMA, DETRAZIONE_PIENA * quota)
    elif reddito <= 28000:
        aggiunta = DETRAZIONE_AGGIUNTA * rapporto(28000 - reddito, 13000)
        detrazione = (DETRAZIONE_BASE + aggiunta) * quota
    elif reddito <= 50000:
        detrazione = DETRAZIONE_BASE * rapporto(50000 - reddito, 22000) * quota
    else:
        detrazione = 0

    if 25000 < reddito <= 35000:
        detrazione += DETRAZIONE_EXTRA

    return detrazione


def benefici(reddito: float, quota: float, tabella: Tabella) -> Benefici:
    """Calcola detrazioni, bonus e IRPEF netta dell'anno.

    reddito:  imponibile fiscale dell'anno
    quota:    giorni lavorati / 365, da 0 a 1
    tabella:  scaglioni IRPEF da applicare
    """
    lorda = scaglioni(reddito, tabella)
    lavoro = detrazione_lavoro(reddito, quota)
    cuneo = somma = integrativo = 0.0

    # Taglio del cuneo fiscale: detrazione oltre i 20.000 euro, somma esente fino a 20.000
    if 20000 < reddito <= 32000:
        cuneo = 1000 * quota
    elif 32000 < reddito <= 40000:
        cuneo = 1000 * (40000 - reddito) / 8000 * quota

    if reddito <= 20000:
        annuo = reddito / quota  # serve solo a scegliere la percentuale
        if annuo <= 8500:
            percentuale = 0.071
        elif annuo <= 15000:
            percentuale = 0.053
        else:
            percentuale = 0.048
        somma = reddito * percentuale

    # Trattamento integrativo (ex bonus Renzi): solo se resta IRPEF da pagare
    if reddito <= 15000 and lorda > lavoro - 75 * quota:
        integrativo = 1200 * quota

    return Benefici(
        lavoro=lavoro,
        cuneo=cuneo,
        somma=somma,
        integrativo=integrativo,
        netta=max(0, lorda - lavoro - cuneo),
    )
