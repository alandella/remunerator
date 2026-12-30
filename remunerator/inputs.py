"""Controllo degli input, dalla pagina, dal terminale o da un altro programma."""

from __future__ import annotations

from datetime import date
from typing import List, Optional, Tuple

from .constants import (
    ADD_COMUNALE,
    ANNI_TFR,
    ASSUNZIONE,
    ESENZIONE_COMUNALE,
    FINE_RAPPORTO,
    FONDO_BILATERALE,
    INFLAZIONE,
    IRPEF,
    IRPEF_LEGGE,
    IRPEF_PER_ANNO,
    MENSILITA,
    MESE_QUATTORDICESIMA,
    RAL,
    REGIONE,
    REGIONI,
)
from .models import Input, RigheIrpef
from .taxes import tabella_irpef


def prepara(
    ral: Optional[float] = RAL,
    mensilita: int = MENSILITA,
    mese14: int = MESE_QUATTORDICESIMA,
    assunzione: str = ASSUNZIONE,
    regione: str = REGIONE,
    comunale: Optional[float] = ADD_COMUNALE,
    esenzione: Optional[float] = ESENZIONE_COMUNALE,
    fondo: Optional[float] = FONDO_BILATERALE,
    irpef: Optional[RigheIrpef] = IRPEF,
    fine: Optional[str] = FINE_RAPPORTO,
    anni_tfr: Optional[int] = ANNI_TFR,
    inflazione: Optional[float] = INFLAZIONE,
) -> Input:
    """Controlla gli input e li converte nella forma usata dal calcolo.

    comunale, fondo e inflazione sono in percento; assunzione e fine sono "AAAA-MM-GG", con fine
    vuota o None se il rapporto continua. Un numero None indica un campo vuoto o non valido
    nella pagina. Solleva ValueError con un messaggio per l'utente.
    """
    # Numeri e scelte
    if (
        ral is None
        or comunale is None
        or esenzione is None
        or fondo is None
        or inflazione is None
    ):
        raise ValueError("Controlla i numeri: un campo è vuoto o non valido.")
    if not 1000 <= ral <= 1_000_000:
        raise ValueError("Inserisci una RAL tra 1.000 e 1.000.000 €.")
    if mensilita not in (13, 14) or mese14 not in (6, 7):
        raise ValueError(
            "Le mensilità sono 13 o 14, il mese della quattordicesima 6 o 7."
        )
    if regione not in REGIONI:
        raise ValueError(
            f"Regione sconosciuta: {regione}. Scegli tra: {', '.join(REGIONI)}."
        )
    if not (0 <= comunale <= 10 and 0 <= fondo <= 10 and esenzione >= 0):
        raise ValueError(
            "Controlla addizionale comunale, esenzione e fondo bilaterale."
        )
    if anni_tfr is None or not 1 <= anni_tfr <= 50 or anni_tfr != int(anni_tfr):
        raise ValueError("Gli anni per la stima del TFR vanno da 1 a 50.")
    if not 0 <= inflazione <= 30:
        raise ValueError("L'inflazione attesa va da 0 a 30%.")

    # Date
    try:
        giorno = date.fromisoformat(assunzione)
    except ValueError:
        raise ValueError("Inserisci una data di assunzione valida.") from None
    if not 1996 <= giorno.year <= 2100:
        raise ValueError("Inserisci una data di assunzione dal 1996 in poi.")

    termine = None
    if fine:
        try:
            termine = date.fromisoformat(fine)
        except ValueError:
            raise ValueError(
                "Inserisci una data di fine rapporto valida, o lasciala vuota."
            ) from None
        if not giorno <= termine or termine.year - giorno.year > 50:
            raise ValueError(
                "La fine del rapporto deve seguire l'assunzione, al massimo di 50 anni."
            )

    # Scaglioni IRPEF: i None dipendono dall'anno, quindi li prova tutti
    for legge in (IRPEF_LEGGE, *IRPEF_PER_ANNO.values()):
        tabella_irpef(legge, irpef)

    return Input(
        ral=ral,
        mensilita=mensilita,
        mese14=mese14,
        assunzione=giorno,
        fine=termine,
        anni_tfr=int(anni_tfr),
        inflazione=inflazione / 100,
        regione=regione,
        comunale=comunale / 100,
        esenzione=esenzione,
        fondo=fondo / 100,
        irpef=irpef,
    )


def leggi_irpef(testo: str) -> RigheIrpef:
    """Legge l'opzione --irpef: '28000:23,55000:33,43' -> [(28000, 23), (55000, 33), (None, 43)]."""
    *prime, ultima = testo.split(",")
    righe: List[Tuple[Optional[float], Optional[float]]] = []
    for p in prime:
        fino, aliquota = p.split(":")
        righe.append((float(fino), float(aliquota)))
    return righe + [(None, float(ultima))]
