"""Cedolini: simula() -> calcola_anno() -> un passo per funzione, da crea_cedolini() in poi."""

from __future__ import annotations

import calendar
from datetime import date
from typing import Dict, List, Tuple, cast

from .constants import (
    ANNO_REGOLE,
    GIORNI_RATEO,
    INPS,
    INPS_EXTRA,
    INPS_MASSIMALE,
    INPS_SOGLIA,
    IRPEF_LEGGE,
    IRPEF_PER_ANNO,
    MESI,
    MESI_ACCONTO,
    MESI_SALDO,
    QUOTA_ACCONTO,
)
from .models import Addizionali, Anno, Benefici, Cedolino, Input, Tabella
from .taxes import (
    addizionale_regionale,
    benefici,
    cent,
    scaglioni,
    tabella_irpef,
)

# Voci del cedolino, in ordine: (nome mostrato, chiave in Cedolino, segno con cui entra nel netto).
# "imponibile" è solo informativa: non si somma alle altre.
VOCI: List[Tuple[str, str, int]] = [
    ("Retribuzione lorda", "lordo", 1),
    ("Contributi INPS (9,19%)", "inps", -1),
    ("Contributo INPS aggiuntivo (1%)", "extra", -1),
    ("Fondo bilaterale", "fondo", -1),
    ("Conguaglio contributi", "cong_inps", -1),
    ("Imponibile fiscale", "imponibile", 1),
    ("IRPEF lorda", "irpef", -1),
    ("Detrazione lavoro dipendente (art. 13 TUIR)", "lavoro", 1),
    ("Ulteriore detrazione (cuneo fiscale)", "cuneo", 1),
    ("Conguaglio IRPEF", "cong_irpef", -1),
    ("Somma esente (cuneo fiscale)", "somma", 1),
    ("Trattamento integrativo", "integrativo", 1),
    ("Addizionale regionale, anno precedente", "regionale", -1),
    ("Addizionale comunale, saldo anno precedente", "com_saldo", -1),
    ("Addizionale comunale, acconto", "com_acconto", -1),
    ("Addizionale regionale, anno in corso", "reg_anno", -1),
    ("Addizionale comunale, anno in corso", "com_anno", -1),
    ("Netto in busta", "netto", 1),
]


def n_rate(mesi: Tuple[int, int]) -> int:
    """Numero di rate tra il primo e l'ultimo mese, compresi."""
    return mesi[1] - mesi[0] + 1


def nuovo_cedolino(
    nome: str, mese: int, giorni: int, nota: str, lordo: float
) -> Cedolino:
    """Un cedolino con il solo lordo: le altre voci partono da zero e le riempie calcola_anno()."""
    return Cedolino(
        nome=nome,
        mese=mese,
        giorni=giorni,
        nota=nota,
        lordo=lordo,
        inps=0,
        extra=0,
        fondo=0,
        cong_inps=0,
        imponibile=0,
        irpef=0,
        lavoro=0,
        cuneo=0,
        cong_irpef=0,
        somma=0,
        integrativo=0,
        regionale=0,
        com_saldo=0,
        com_acconto=0,
        reg_anno=0,
        com_anno=0,
        netto=0,
    )


def importo(c: Cedolino, voce: str) -> float:
    """Legge un importo dal cedolino quando il nome della voce è in una variabile."""
    return cast(Dict[str, float], c)[voce]


def giorni_mese(anno: int, mese: int) -> int:
    """Giorni di calendario del mese (1-12)."""
    return calendar.monthrange(anno, mese)[1]


def giorni_lavorati(inp: Input, anno: int, mese: int) -> int:
    """Giorni di calendario coperti dal contratto in quel mese, tra assunzione e fine rapporto."""
    primo = date(anno, mese, 1)
    ultimo = date(anno, mese, giorni_mese(anno, mese))

    inizio = max(primo, inp["assunzione"])
    fine = min(ultimo, inp["fine"]) if inp["fine"] else ultimo
    return max(0, (fine - inizio).days + 1)


def ratei(inp: Input, anno: int, mese: int) -> int:
    """Dodicesimi maturati di una mensilità aggiuntiva.

    Conta quanti dei 12 mesi a partire da (anno, mese) hanno almeno GIORNI_RATEO giorni lavorati.
    La tredicesima parte da gennaio, la quattordicesima dal luglio dell'anno prima.
    """
    maturati = 0
    for k in range(mese - 1, mese + 11):
        anno_k, mese_k = anno + k // 12, k % 12 + 1
        if giorni_lavorati(inp, anno_k, mese_k) >= GIORNI_RATEO:
            maturati += 1
    return maturati


def totale(cedolini: List[Cedolino], voce: str) -> float:
    """Somma di una voce su tutti i cedolini."""
    return cent(sum(importo(c, voce) for c in cedolini))


def crea_cedolini(
    inp: Input, anno: int, giorni: List[int], ultimo_mese: int, chiude: bool
) -> List[Cedolino]:
    """Passo 1: quali cedolini ci sono nell'anno, in ordine, e con quale lordo.

    giorni:       giorni lavorati in ognuno dei 12 mesi
    ultimo_mese:  dicembre, o il mese in cui finisce il rapporto
    chiude:       True se il rapporto finisce in quest'anno
    """
    mensile = inp["ral"] / inp["mensilita"]
    cedolini: List[Cedolino] = []

    def aggiuntiva(nome: str, m: int, n: int) -> None:
        """Aggiunge tredicesima o quattordicesima nel mese m, con n dodicesimi maturati."""
        if n:
            lordo = cent(mensile * n / 12)
            cedolini.append(nuovo_cedolino(nome, m, 0, f"{n}/12", lordo))

    for m, g in enumerate(giorni, 1):
        if not g:
            continue  # prima dell'assunzione o dopo la fine

        if m == ultimo_mese:
            if chiude and inp["mensilita"] == 14:
                if m <= inp["mese14"]:  # quella dell'anno non è ancora stata pagata
                    aggiuntiva("Quattordicesima", m, ratei(inp, anno - 1, 7))
                aggiuntiva("Rateo quattordicesima", m, ratei(inp, anno, 7))
            aggiuntiva("Tredicesima", m, ratei(inp, anno, 1))

        pieno = giorni_mese(anno, m)
        nota = "" if g == pieno else f"{g} giorni"
        lordo = cent(mensile * g / pieno)
        cedolini.append(nuovo_cedolino(MESI[m - 1], m, g, nota, lordo))

        if (
            inp["mensilita"] == 14
            and m == inp["mese14"]
            and not (chiude and m == ultimo_mese)
        ):
            aggiuntiva("Quattordicesima", m, ratei(inp, anno - 1, 7))

    return cedolini


def applica_contributi(
    cedolini: List[Cedolino], fondo: float, mesi_lavorati: int
) -> None:
    """Passo 2: contributi, il loro conguaglio e l'imponibile fiscale di ogni cedolino.

    Il massimale si controlla sul lordo progressivo dell'anno; l'1% aggiuntivo sul totale del
    mese (nei mesi con due cedolini si sommano) e poi si conguaglia sull'anno.
    """
    lordo_finora = extra_anno = base_mese = extra_mese = 0.0
    mese = 0
    for c in cedolini:
        if c["mese"] != mese:
            mese = c["mese"]
            base_mese = extra_mese = 0.0

        base = max(0, min(INPS_MASSIMALE - lordo_finora, c["lordo"]))
        lordo_finora += c["lordo"]
        base_mese += base

        c["inps"] = cent(base * INPS)
        c["fondo"] = cent(c["lordo"] * fondo)
        c["extra"] = cent(
            INPS_EXTRA * max(0, base_mese - INPS_SOGLIA / 12) - extra_mese
        )
        extra_mese += c["extra"]
        extra_anno += c["extra"]

    soglia = INPS_SOGLIA / 12 * mesi_lavorati
    dovuto = INPS_EXTRA * max(0, min(lordo_finora, INPS_MASSIMALE) - soglia)
    cedolini[-1]["cong_inps"] = cent(dovuto - extra_anno)

    for c in cedolini:
        c["imponibile"] = cent(
            c["lordo"] - c["inps"] - c["extra"] - c["fondo"] - c["cong_inps"]
        )


def applica_irpef(cedolini: List[Cedolino], b: Benefici, tabella: Tabella) -> None:
    """Passo 3: IRPEF, detrazioni e bonus di ogni cedolino, con il conguaglio sull'ultimo.

    L'IRPEF usa gli scaglioni divisi per 12; detrazioni e bonus seguono i giorni, quindi non
    spettano su tredicesima e quattordicesima.
    """
    tot_giorni = sum(c["giorni"] for c in cedolini)
    for c in cedolini:
        peso = c["giorni"] / tot_giorni
        c["irpef"] = cent(scaglioni(max(0, c["imponibile"]) * 12, tabella) / 12)
        c["lavoro"] = cent(min(c["irpef"], b["lavoro"] * peso))
        c["cuneo"] = cent(min(c["irpef"] - c["lavoro"], b["cuneo"] * peso))
        c["somma"] = cent(b["somma"] * peso)
        c["integrativo"] = cent(b["integrativo"] * peso)

    trattenuta = sum(c["irpef"] - c["lavoro"] - c["cuneo"] for c in cedolini)
    cedolini[-1]["cong_irpef"] = cent(b["netta"] - trattenuta)


def saldo_comunale(prima: Addizionali) -> float:
    """Comunale dell'anno precedente ancora da trattenere, tolto l'acconto già versato."""
    return max(0, prima["comunale"] - prima["acconto"])


def applica_addizionali(cedolini: List[Cedolino], prima: Addizionali) -> None:
    """Passo 4: addizionali dell'anno precedente, in rate uguali sui cedolini ordinari.

    I mesi delle rate sono in MESI_SALDO e MESI_ACCONTO.
    """
    regionale = cent(prima["regionale"] / n_rate(MESI_SALDO))
    saldo = cent(saldo_comunale(prima) / n_rate(MESI_SALDO))
    acconto = cent(QUOTA_ACCONTO * prima["comunale"] / n_rate(MESI_ACCONTO))

    for c in cedolini:
        if not c["giorni"]:
            continue  # tredicesima o quattordicesima
        if MESI_SALDO[0] <= c["mese"] <= MESI_SALDO[1]:
            c["regionale"] = regionale
            c["com_saldo"] = saldo
        if MESI_ACCONTO[0] <= c["mese"] <= MESI_ACCONTO[1]:
            c["com_acconto"] = acconto


def addizionali_maturate(
    inp: Input, reddito: float, irpef_netta: float, acconto: float
) -> Addizionali:
    """Passo 5: addizionali maturate nell'anno, da trattenere in quello dopo.

    Senza IRPEF non sono dovute. acconto è la parte della comunale già trattenuta.
    """
    regionale = comunale = 0.0
    if irpef_netta > 0:
        regionale = cent(addizionale_regionale(reddito, inp["regione"]))
        if reddito > inp["esenzione"]:
            comunale = cent(reddito * inp["comunale"])
    return Addizionali(regionale=regionale, comunale=comunale, acconto=acconto)


def chiudi_addizionali(
    cedolini: List[Cedolino], prima: Addizionali, maturate: Addizionali
) -> None:
    """Passo 6, solo a fine rapporto: l'ultimo cedolino trattiene tutte le addizionali residue.

    Non c'è un anno dopo: restano da pagare le rate mancanti dell'anno precedente e quelle
    maturate in quello in corso.
    """
    ultimo = cedolini[-1]
    if ultimo["mese"] <= MESI_SALDO[1]:
        ultimo["regionale"] = cent(
            prima["regionale"] - totale(cedolini, "regionale") + ultimo["regionale"]
        )
        ultimo["com_saldo"] = cent(
            saldo_comunale(prima) - totale(cedolini, "com_saldo") + ultimo["com_saldo"]
        )
    ultimo["com_acconto"] = 0
    ultimo["reg_anno"] = maturate["regionale"]
    ultimo["com_anno"] = cent(maturate["comunale"] - totale(cedolini, "com_acconto"))


def netto_cedolino(c: Cedolino) -> float:
    """Passo 7: il netto in busta, quando tutte le altre voci sono pronte."""
    return cent(
        c["imponibile"]
        - c["irpef"]
        + c["lavoro"]
        + c["cuneo"]
        - c["cong_irpef"]
        + c["somma"]
        + c["integrativo"]
        - c["regionale"]
        - c["com_saldo"]
        - c["com_acconto"]
        - c["reg_anno"]
        - c["com_anno"]
    )


def calcola_anno(
    inp: Input,
    anno: int,
    prima: Addizionali,
    legge: Tabella,
    anno_irpef: int,
) -> Anno:
    """Calcola tutti i cedolini di un anno.

    inp:         input controllati da prepara()
    anno:        anno solare da calcolare
    prima:       addizionali maturate l'anno precedente, che si trattengono in questo
    legge:       scaglioni IRPEF di legge, usati dove l'utente non ne ha scritti altri
    anno_irpef:  anno a cui quegli scaglioni si riferiscono

    Ogni voce è arrotondata al centesimo. L'ultimo cedolino, quello di dicembre o del mese in
    cui finisce il rapporto, contiene i conguagli: la differenza tra il dovuto sull'anno intero
    e quanto già trattenuto. Alla fine del rapporto si aggiungono i ratei maturati e tutte le
    addizionali ancora dovute, dell'anno prima e di quello in corso.
    """
    tabella = tabella_irpef(legge, inp["irpef"])

    fine = inp["fine"]
    chiude = fine is not None and fine.year == anno
    ultimo_mese = fine.month if fine is not None and chiude else 12

    giorni = [giorni_lavorati(inp, anno, m) for m in range(1, 13)]
    mesi_lavorati = sum(g > 0 for g in giorni)
    quota = min(365, sum(giorni)) / 365

    # Dal lordo all'imponibile
    cedolini = crea_cedolini(inp, anno, giorni, ultimo_mese, chiude)
    applica_contributi(cedolini, inp["fondo"], mesi_lavorati)

    # Imposte dovute sull'anno intero, poi divise sui cedolini
    reddito = totale(cedolini, "imponibile")
    b = benefici(reddito, quota, tabella)
    applica_irpef(cedolini, b, tabella)

    # Addizionali: si trattengono quelle dell'anno prima e maturano quelle per l'anno dopo
    applica_addizionali(cedolini, prima)
    acconto = totale(cedolini, "com_acconto")
    maturate = addizionali_maturate(inp, reddito, b["netta"], acconto)
    if chiude:
        chiudi_addizionali(cedolini, prima, maturate)

    for c in cedolini:
        c["netto"] = netto_cedolino(c)

    return Anno(
        anno=anno,
        cedolini=cedolini,
        lordo=totale(cedolini, "lordo"),
        netto=totale(cedolini, "netto"),
        maturate=maturate,
        legge=legge,
        anno_irpef=anno_irpef,
    )


def in_sequenza(inp: Input, quanti: int, ordinarie: bool = False) -> List[Anno]:
    """Calcola gli anni dall'assunzione in poi: ognuno serve al successivo, per le addizionali.

    Con ordinarie=True ignora IRPEF_PER_ANNO dal terzo anno, per ottenere un anno "a regime".
    """
    prima = Addizionali(regionale=0, comunale=0, acconto=0)
    anni: List[Anno] = []

    for k in range(quanti):
        anno = inp["assunzione"].year + k
        if anno in IRPEF_PER_ANNO and not (ordinarie and k >= 2):
            legge, anno_irpef = IRPEF_PER_ANNO[anno], anno
        else:
            legge, anno_irpef = IRPEF_LEGGE, ANNO_REGOLE

        risultato = calcola_anno(inp, anno, prima, legge, anno_irpef)
        anni.append(risultato)
        prima = risultato["maturate"]

    return anni


def simula(inp: Input) -> Dict[str, Anno]:
    """Restituisce gli anni da mostrare, in ordine.

    "1" è l'anno di assunzione (senza addizionali), "2" il successivo, "regime" un anno
    abbastanza lontano da avere tutto stabile, con le regole ordinarie. Se c'è una fine
    rapporto, "fine" è l'ultimo anno; gli altri compaiono solo se il rapporto dura abbastanza.
    """
    continua = cast(Input, {**inp, "fine": None})
    regime = in_sequenza(continua, 8, ordinarie=True)
    if inp["fine"] is None:
        return {"1": regime[0], "2": regime[1], "regime": regime[7]}

    anni = in_sequenza(inp, inp["fine"].year - inp["assunzione"].year + 1)
    viste: Dict[str, Anno] = {}
    if len(anni) > 1:
        viste["1"] = anni[0]
    if len(anni) > 2:
        viste["2"] = anni[1]
    if len(anni) > 3:
        viste["regime"] = regime[7]
    viste["fine"] = anni[-1]
    return viste


def netto_mensile(r: Anno) -> Tuple[Cedolino, Cedolino, float]:
    """Cedolini con netto minimo e massimo, e media: solo mesi interi, senza mensilità aggiuntive."""
    mesi = [c for c in r["cedolini"] if c["giorni"]]
    interi = [c for c in mesi if c["giorni"] == giorni_mese(r["anno"], c["mese"])]
    interi = interi or mesi

    minimo = min(interi, key=lambda c: c["netto"])
    massimo = max(interi, key=lambda c: c["netto"])
    media = sum(c["netto"] for c in interi) / len(interi)
    return minimo, massimo, media
