"""Valori iniziali, regole fiscali e scelte del calcolo: tutto ciò che si aggiorna sta qui."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from .models import RigheIrpef, Tabella

# fmt: off
# I commenti e i testi sono incolonnati a mano: Black non li tocca.

# ================================================================ INPUT
# Valori iniziali, da modificare liberamente.
RAL: float = 40000
MENSILITA: int = 14                         # 13 o 14
MESE_QUATTORDICESIMA: int = 7               # 6 = giugno, 7 = luglio
ASSUNZIONE: str = "2027-01-01"              # AAAA-MM-GG
FINE_RAPPORTO: Optional[str] = None         # AAAA-MM-GG, oppure None se il rapporto continua
ANNI_TFR: int = 5                           # anni da stimare per il TFR, se non c'è una fine rapporto
INFLAZIONE: float = 2.0                     # % annua attesa, serve solo a rivalutare il TFR
REGIONE: str = "Lombardia"                  # vedi REGIONI
COMUNE: str = "Milano"                      # solo il nome: aliquota ed esenzione sono qui sotto
ADD_COMUNALE: float = 0.8                   # %
ESENZIONE_COMUNALE: float = 23000           # reddito fino al quale non si paga
FONDO_BILATERALE: float = 0.3333            # %, dipende dal contratto
IRPEF: Optional[RigheIrpef] = None          # None = valori di legge; oppure [(28000, 23), (55000, 33), (None, 43)]
VISTA: str = "1"                            # "1" = anno di assunzione, "2" = secondo anno, "regime", "fine" = ultimo anno

# ================================================================ REGOLE FISCALI
# Da aggiornare ogni anno.
ANNO_REGOLE: int = 2026         # anno a cui si riferiscono le regole ordinarie

# INPS a carico del dipendente. Oltre la soglia si aggiunge l'1%; oltre il massimale non si versa più.
INPS: float = 0.0919
INPS_EXTRA: float = 0.01
INPS_SOGLIA: float = 56224      # annua: il controllo mensile usa un dodicesimo
INPS_MASSIMALE: float = 122295

# IRPEF ordinaria, e gli anni in cui una legge la cambia solo temporaneamente.
IRPEF_LEGGE: Tabella = [(0, 0.23), (28000, 0.33), (50000, 0.43)]
IRPEF_PER_ANNO: Dict[int, Tabella] = {
    2027: [(0, 0.23), (28000, 0.33), (55000, 0.43)],
}

# Da dove viene ogni eccezione: compare tra le ipotesi. Facoltativo.
FONTE_IRPEF: Dict[int, str] = {
    2027: "legge di bilancio approvata il 29 dicembre 2026",
}

# Detrazione per lavoro dipendente (art. 13 TUIR), per un anno intero. Le formule sono in detrazione_lavoro().
DETRAZIONE_PIENA: float = 1955              # reddito fino a 15.000 euro
DETRAZIONE_MINIMA: float = 690              # minimo in quella fascia, a tempo indeterminato
DETRAZIONE_BASE: float = 1910               # a 28.000 euro; poi cala fino a zero a 50.000
DETRAZIONE_AGGIUNTA: float = 1190           # si somma alla base a 15.000 euro, e cala fino a zero a 28.000
DETRAZIONE_EXTRA: float = 65                # in più tra 25.000 e 35.000 euro, qualunque siano i giorni

# TFR (art. 2120 del codice civile): quota annua = retribuzione / 13,5 meno lo 0,5% già versato all'INPS.
TFR_DIVISORE: float = 13.5
TFR_CONTRIBUTO: float = 0.005

# Rivalutazione al 31 dicembre del fondo dell'anno prima: 1,5% fisso + 75% dell'inflazione, tassata al 17%.
TFR_TASSO_FISSO: float = 0.015
TFR_QUOTA_INFLAZIONE: float = 0.75
TFR_IMPOSTA_RIVALUTAZIONE: float = 0.17

# Coefficienti di dicembre già pubblicati, in %. Per gli altri anni si usa INFLAZIONE.
RIVALUTAZIONE_PER_ANNO: Dict[int, float] = {
    2020: 1.500000, 2021: 4.359238, 2022: 9.974576, 2023: 1.944162, 2024: 2.320017, 2025: 2.311148,
}

# Scaglioni al 31 dicembre 2006: valgono per il TFR quando costano meno di quelli attuali.
# Il 43% comprende il 4% di solidarietà che si aggiungeva oltre i 100.000 euro.
IRPEF_2006: Tabella = [(0, 0.23), (26000, 0.33), (33500, 0.39), (100000, 0.43)]

# Addizionali regionali 2026: % fino a 15.000, 28.000, 50.000 e oltre.
# piatta = (soglia, %): entro la soglia vale quell'aliquota su tutto il reddito.
# detr = (oltre, fino a, euro): detrazione per quella fascia di reddito.
REGIONI: Dict[str, Dict[str, Tuple[float, ...]]] = {
    "Abruzzo": dict(al=(1.67, 1.67, 2.87, 3.33)),
    "Basilicata": dict(al=(1.23, 1.23, 1.23, 1.23)),
    "Calabria": dict(al=(1.73, 1.73, 1.73, 1.73)),
    "Campania": dict(al=(1.73, 2.96, 3.20, 3.33)),
    "Emilia-Romagna": dict(al=(1.33, 1.93, 2.78, 3.33)),
    "Friuli-Venezia Giulia": dict(al=(1.23, 1.23, 1.23, 1.23), piatta=(15000, 0.70)),
    "Lazio": dict(al=(1.73, 3.33, 3.33, 3.33), piatta=(28000, 1.73), detr=(28000, 30000, 60)),
    "Liguria": dict(al=(1.23, 1.23, 3.18, 3.23)),
    "Lombardia": dict(al=(1.23, 1.58, 1.72, 1.73)),
    "Marche": dict(al=(1.23, 1.53, 1.70, 1.73)),
    "Molise": dict(al=(2.03, 2.23, 3.63, 3.63)),
    "Piemonte": dict(al=(1.62, 2.68, 3.31, 3.33)),
    "Provincia di Bolzano": dict(al=(1.23, 1.23, 1.23, 1.73), detr=(0, 90000, 430.50)),
    "Provincia di Trento": dict(al=(1.23, 1.23, 1.23, 1.73), piatta=(30000, 0)),
    "Puglia": dict(al=(1.33, 2.13, 3.23, 3.33)),
    "Sardegna": dict(al=(1.23, 1.23, 1.23, 1.23)),
    "Sicilia": dict(al=(1.23, 1.23, 1.23, 1.23)),
    "Toscana": dict(al=(1.42, 1.43, 3.32, 3.33)),
    "Umbria": dict(al=(1.73, 3.02, 3.12, 3.33), piatta=(28000, 1.23), detr=(28000, 50000, 150)),
    "Valle d'Aosta": dict(al=(1.23, 1.23, 1.23, 1.23), piatta=(15000, 0)),
    "Veneto": dict(al=(1.23, 1.23, 1.23, 1.23)),
}


# ================================================================ SCELTE DEL CALCOLO
# Cambiano i risultati. I testi in assumptions.py si aggiornano da soli.
GIORNI_RATEO: int = 15                      # giorni minimi perché un mese conti per tredicesima e quattordicesima
MESI_SALDO: Tuple[int, int] = (1, 11)       # primo e ultimo mese delle rate di regionale e saldo comunale
MESI_ACCONTO: Tuple[int, int] = (3, 11)     # primo e ultimo mese delle rate dell'acconto comunale
QUOTA_ACCONTO: float = 0.30                 # parte della comunale dell'anno prima chiesta come acconto

MESI: List[str] = ["Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno", "Luglio",
                   "Agosto", "Settembre", "Ottobre", "Novembre", "Dicembre"]
