"""TFR: simula_tfr() -> calcola_tfr() -> liquida_tfr()."""

from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from .constants import (
    INFLAZIONE,
    INPS_MASSIMALE,
    IRPEF_2006,
    IRPEF_LEGGE,
    IRPEF_PER_ANNO,
    RIVALUTAZIONE_PER_ANNO,
    TFR_CONTRIBUTO,
    TFR_DIVISORE,
    TFR_IMPOSTA_RIVALUTAZIONE,
    TFR_QUOTA_INFLAZIONE,
    TFR_TASSO_FISSO,
)
from .models import AnnoTfr, Input, Liquidazione, RigheIrpef, Tabella
from .payslips import giorni_lavorati, giorni_mese, ratei
from .taxes import cent, scaglioni, tabella_irpef


def liquida_tfr(
    quote: float,
    rivalutazioni: float,
    sostitutive: float,
    mesi: int,
    tabella: Tabella,
) -> Liquidazione:
    """Calcola imposta e netto del TFR con la tassazione separata.

    quote:          somma delle quote annue, la parte ancora da tassare
    rivalutazioni:  somma delle rivalutazioni lorde, già tassate anno per anno
    sostitutive:    somma delle imposte del 17% sulle rivalutazioni
    mesi:           durata del rapporto in mesi
    tabella:        scaglioni IRPEF dell'anno in cui finisce il rapporto

    L'aliquota è quella media IRPEF su un reddito di riferimento: le quote divise per gli
    anni di servizio (frazioni comprese) e moltiplicate per 12.
    """
    riferimento = quote / (max(1, mesi) / 12) * 12
    attuale = scaglioni(riferimento, tabella)
    vecchia = scaglioni(riferimento, IRPEF_2006)
    aliquota = min(attuale, vecchia) / riferimento if riferimento else 0.0

    # Detrazione del decreto 20 marzo 2008
    detrazione = 0.0
    if riferimento <= 7500:
        detrazione = 70
    elif riferimento <= 28000:
        detrazione = 50 + 20 * (28000 - riferimento) / 20500
    elif riferimento <= 30000:
        detrazione = 50 * (30000 - riferimento) / 2000

    detrazione = cent(min(detrazione, quote * aliquota))
    imposta = cent(quote * aliquota - detrazione)
    lordo = cent(quote + rivalutazioni)

    return Liquidazione(
        lordo=lordo,
        riferimento=cent(riferimento),
        aliquota=aliquota,
        clausola_2006=vecchia < attuale - 0.005,
        detrazione=detrazione,
        imposta=imposta,
        netto=cent(lordo - sostitutive - imposta),
    )


def calcola_tfr(
    periodi: Sequence[Tuple[int, float, int]],
    inflazione: float = INFLAZIONE / 100,
    irpef: Optional[RigheIrpef] = None,
) -> List[AnnoTfr]:
    """Calcola il TFR anno per anno a partire dalle retribuzioni.

    periodi:     (anno, retribuzione utile, mesi maturati) per ogni anno, in ordine
    inflazione:  annua, come frazione; serve solo per gli anni assenti in RIVALUTAZIONE_PER_ANNO

    Si può usare da sola per ricostruire un vecchio rapporto:
        calcola_tfr([(2023, 26026, 11), (2024, 28392, 12), (2025, 28392, 12)])[-1]["netto"]
    """
    fondo = quote = rivalutazioni = sostitutive = 0.0
    mesi_totali = 0
    anni: List[AnnoTfr] = []

    for anno, retribuzione, mesi in periodi:
        # La rivalutazione riguarda il fondo di fine anno precedente, non la quota appena maturata.
        # Se il rapporto finisce durante l'anno, spetta in proporzione ai mesi.
        if anno in RIVALUTAZIONE_PER_ANNO:
            tasso = RIVALUTAZIONE_PER_ANNO[anno] / 100
        else:
            tasso = TFR_TASSO_FISSO + TFR_QUOTA_INFLAZIONE * max(0, inflazione)

        rivalutazione = cent(fondo * tasso * mesi / 12)
        sostitutiva = cent(rivalutazione * TFR_IMPOSTA_RIVALUTAZIONE)
        contributo = TFR_CONTRIBUTO * min(retribuzione, INPS_MASSIMALE)
        quota = cent(retribuzione / TFR_DIVISORE - contributo)

        fondo = cent(fondo + rivalutazione - sostitutiva + quota)
        quote += quota
        rivalutazioni += rivalutazione
        sostitutive += sostitutiva
        mesi_totali += mesi

        tabella = tabella_irpef(IRPEF_PER_ANNO.get(anno, IRPEF_LEGGE), irpef)
        liquidazione = liquida_tfr(
            quote, rivalutazioni, sostitutive, mesi_totali, tabella
        )
        anni.append(
            AnnoTfr(
                anno=anno,
                mesi=mesi,
                retribuzione=retribuzione,
                quota=quota,
                rivalutazione=rivalutazione,
                sostitutiva=sostitutiva,
                fondo=fondo,
                **liquidazione,
            )
        )

    return anni


def simula_tfr(inp: Input) -> List[AnnoTfr]:
    """TFR alla fine di ogni anno, fino alla fine del rapporto oppure per anni_tfr anni.

    La retribuzione utile comprende i ratei di tredicesima e quattordicesima maturati
    nell'anno, anche se pagati dopo: così il totale è lo stesso che si otterrebbe
    chiudendo il rapporto in quel momento.
    """
    mensile = inp["ral"] / inp["mensilita"]
    aggiuntive = inp["mensilita"] - 12

    primo = inp["assunzione"].year
    ultimo = inp["fine"].year if inp["fine"] else primo + inp["anni_tfr"] - 1

    periodi = []
    for anno in range(primo, ultimo + 1):
        stipendi = 0.0
        for m in range(1, 13):
            giorni = giorni_lavorati(inp, anno, m)
            stipendi += cent(mensile * giorni / giorni_mese(anno, m))

        maturati = ratei(inp, anno, 1)
        retribuzione = cent(stipendi + aggiuntive * mensile * maturati / 12)
        periodi.append((anno, retribuzione, maturati))

    return calcola_tfr(periodi, inp["inflazione"], inp["irpef"])
