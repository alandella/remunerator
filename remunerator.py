"""remunerator - stima dei cedolini mese per mese e del trattamento di fine rapporto (Italia).

Tutto il calcolo sta in questo file; index.html è la sua interfaccia grafica. Online la pagina esegue
questo stesso file nel browser, con Pyodide; in locale lo fa il piccolo server qui sotto.
Non servono librerie esterne, basta Python 3.8 o successivo.

Interfaccia nel browser:   python remunerator.py apri     (oppure doppio clic su remunerator.bat)
A interfaccia aperta puoi modificare questo file: salva e ricarica la pagina.

Da terminale, con i valori iniziali presi dagli INPUT qui sotto:
    python remunerator.py cedolini --ral 40000 --mensilita 13 --assunzione 2027-02-15 --vista regime
    python remunerator.py cedolini --irpef 28000:23,55000:33,43 --voci
    python remunerator.py tfr --assunzione 2027-02-01 --fine 2030-06-30
    python remunerator.py esporta cedolini.csv
Tutti i comandi:   python remunerator.py     Le opzioni di uno:   python remunerator.py cedolini -h
Dopo "pip install -e ." basta scrivere remunerator al posto di python remunerator.py.

Ipotesi: dipendente privato a tempo indeterminato e pieno, primo impiego dopo il 1995,
nessun altro reddito nell'anno, nessun familiare a carico né onere detraibile.

Come è organizzato il file:
    INPUT                     valori iniziali, da modificare liberamente
    REGOLE FISCALI            aliquote, soglie e scaglioni: da aggiornare ogni anno
    IPOTESI DEL CALCOLO       scelte modificabili, e il testo mostrato in fondo alla pagina
    TIPI                      forma dei dati che passano da una funzione all'altra
    CALCOLO                   simula() -> calcola_anno() -> un passo per funzione, da crea_cedolini() in poi
    CALCOLO DEL TFR           simula_tfr() -> calcola_tfr() -> liquida_tfr()
    INGRESSO E STAMPA         controllo degli input, voci del cedolino e formato degli importi
    INTERFACCIA NEL BROWSER   piccolo server locale per index.html
    RIGA DI COMANDO           un cmd_...() per comando, elencati in COMANDI

Uso da un altro programma:
    from remunerator import prepara, simula, simula_tfr
    inp = prepara(ral=40000, mensilita=13, fine="2030-06-30")
    simula(inp)["regime"]["netto"], simula_tfr(inp)[-1]["netto"]
"""

from __future__ import annotations

import argparse
import calendar
import csv
import json
import math
import os
import runpy
import threading
import urllib.request
import webbrowser
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, TypedDict, cast

# fmt: off
# Da qui a CALCOLO i commenti sono incolonnati a mano: Black non li tocca.

# Alias usati dalle costanti; le strutture dei dati sono più sotto, in TIPI.
Tabella = List[Tuple[float, float]]                             # scaglioni: [(da euro, aliquota 0-1), ...]
RigheIrpef = Sequence[Tuple[Optional[float], Optional[float]]]  # scaglioni scritti dall'utente: [(fino a euro, %), ...]

# ================================================================ INPUT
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
MESI: List[str] = ["Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno", "Luglio",
                   "Agosto", "Settembre", "Ottobre", "Novembre", "Dicembre"]


# ================================================================ IPOTESI DEL CALCOLO
# 1. Scelte che cambiano i risultati. I testi qui sotto si aggiornano da soli.
GIORNI_RATEO: int = 15                      # giorni minimi perché un mese conti per tredicesima e quattordicesima
MESI_SALDO: Tuple[int, int] = (1, 11)       # primo e ultimo mese delle rate di regionale e saldo comunale
MESI_ACCONTO: Tuple[int, int] = (3, 11)     # primo e ultimo mese delle rate dell'acconto comunale
QUOTA_ACCONTO: float = 0.30                 # parte della comunale dell'anno prima chiesta come acconto


def n_rate(mesi: Tuple[int, int]) -> int:
    """Numero di rate tra il primo e l'ultimo mese, compresi."""
    return mesi[1] - mesi[0] + 1


def periodo(mesi: Tuple[int, int]) -> str:
    """Per esempio (1, 11) -> 'da gennaio a novembre'."""
    return f"da {MESI[mesi[0] - 1].lower()} a {MESI[mesi[1] - 1].lower()}"


def numero(x: float) -> str:
    """Formatta senza decimali inutili: 28000 -> '28.000', 22.5 -> '22,5'."""
    return f"{x:,.10g}".translate(str.maketrans(",.", ".,"))


def eccezioni_irpef() -> List[str]:
    """Una frase per ogni anno presente in IRPEF_PER_ANNO, con i suoi scaglioni."""
    frasi = []
    for anno, tabella in IRPEF_PER_ANNO.items():
        limiti = [f"fino a {numero(da)} €" for da, _ in tabella[1:]] + ["oltre"]
        fasce = [f"{numero(round(100 * al, 4))}% {limite}" for (_, al), limite in zip(tabella, limiti)]
        fonte = f" ({FONTE_IRPEF[anno]})" if anno in FONTE_IRPEF else ""
        frasi.append(f"Fa eccezione il {anno}, solo per gli scaglioni dell'IRPEF{fonte}: {', '.join(fasce)}.")
    return frasi


# 2. Testo mostrato in fondo alla pagina: (titolo, frasi) per ogni sezione, da aggiungere, togliere o riscrivere.
#    Un punto sta su una riga se non supera i 175 caratteri circa.
#    Tra graffe ci sono i valori presi dal programma. Cambiare solo le parole non cambia il calcolo.
IPOTESI: List[Tuple[str, List[str]]] = [
    ("Ipotesi del calcolo", [
        "Dipendente privato a tempo indeterminato e a tempo pieno, primo impiego dopo il 1995, "
        "senza familiari a carico, oneri detraibili, premi, straordinari o benefit.",
        "Nessun altro reddito nell'anno: se hai già lavorato nello stesso anno, "
        "il conguaglio del primo dicembre sarà meno favorevole di quello stimato in questo calcolo.",
        "Il contratto collettivo può cambiare importi e scadenze. Le agevolazioni per i giovani non sono incluse. "
        f"Per ogni anno valgono le regole {ANNO_REGOLE}, soglie INPS comprese.",
        *eccezioni_irpef(),
    ]),
    ("Stipendio", [
        "La RAL resta uguale in tutti gli anni. Il primo e l'ultimo mese sono pagati in proporzione ai giorni di calendario "
        "compresi tra l'assunzione e la fine del rapporto.",
        "La tredicesima matura da gennaio a dicembre, la quattordicesima da luglio a giugno. "
        f"Per entrambe, un mese conta solo se è stato lavorato per almeno {GIORNI_RATEO} giorni.",
        f"La detrazione per lavoro dipendente (art. 13 del TUIR) è di {numero(DETRAZIONE_PIENA)} € fino a 15.000 € di reddito, "
        "poi cala fino a zero a 50.000 €, in proporzione ai giorni lavorati.",
        f"Tra 25.000 e 35.000 € di reddito la detrazione aumenta di {numero(DETRAZIONE_EXTRA)} €, qualunque siano i giorni lavorati. "
        "Dal 2027 queste regole restano uguali nel nuovo Testo unico.",
        f"Le addizionali regionali e comunali si trattengono l'anno dopo: {n_rate(MESI_SALDO)} rate per il saldo "
        f"({periodo(MESI_SALDO)}) e {n_rate(MESI_ACCONTO)} rate per l'acconto comunale ({periodo(MESI_ACCONTO)}).",
        f"Le addizionali regionali sono quelle in vigore nel {ANNO_REGOLE}. "
        "Non sono incluse le agevolazioni previste da alcune regioni per chi ha figli a carico o una disabilità.",
        "Il minimo, il massimo e la media del netto al mese considerano solo i mesi interi, "
        "senza contare la tredicesima, la quattordicesima e i mesi lavorati in parte.",
        "Alla fine del rapporto l'ultimo cedolino comprende ratei, conguagli e addizionali ancora dovute, "
        "ma non ferie e permessi non goduti né l'indennità di preavviso.",
    ]),
    ("Ipotesi del calcolo TFR", [
        "Il TFR resta in azienda o alla Tesoreria INPS fino alla fine del rapporto: "
        "se invece viene versato a un fondo pensione, la stima del TFR e della sua imposta non vale.",
        "Dal 1° luglio 2026 chi è alla prima assunzione passa in automatico a un fondo pensione, "
        "se non rinuncia entro 60 giorni: in quel caso la stima del TFR non vale.",
        "Il fondo TFR si rivaluta ogni anno dell'1,5% fisso più il 75% dell'inflazione. "
        "Sulla rivalutazione l'azienda trattiene ogni anno un'imposta sostitutiva del 17%.",
        "L'imposta sul TFR è quella trattenuta dall'azienda. L'Agenzia delle Entrate la ricalcola "
        "con l'aliquota media dei cinque anni precedenti: può chiedere o rimborsare la differenza.",
    ]),
]
AVVERTENZA: str = (
    "Questo è uno strumento di simulazione a uso personale, fornito così com'è e senza alcuna garanzia. "
    "I risultati sono stime indicative: possono contenere errori o non tener conto della tua situazione, del tuo contratto "
    "o delle norme più recenti. Non sostituiscono il cedolino, la Certificazione Unica o il parere di un consulente del lavoro, "
    "di un commercialista o di un patronato, e non sono una consulenza fiscale, legale o previdenziale. "
    "Il calcolo avviene sul tuo dispositivo: i dati che inserisci non vengono inviati a nessuno.")
# Collegamenti alle norme, sotto le ipotesi: (testo, indirizzo).
RIFERIMENTI: List[Tuple[str, str]] = [
    ("Art. 13 TUIR, detrazioni per lavoro dipendente",
     "https://brocardi.it/testo-unico-imposte-redditi/titolo-i/capo-i/art13.html"),
    ("D.Lgs. 117/2026, nuovo Testo unico dal 2027",
     "https://ance.it/wp-content/uploads/allegati/Testo_Unico_imposte_sui_Redditi.pdf"),
    ("Agenzia delle Entrate, circolare 4/E del 2025 su cuneo fiscale e trattamento integrativo",
     "https://www.agenziaentrate.gov.it/portale/documents/20143/8410823/"
     "Circolare+lavoro+dipendente+LB2025+DD+IRPEF+n.+4+del+16+maggio+2025.pdf/36979eaa-9fc5-a4ec-a7aa-136497c53f91"),
]


# ================================================================ TIPI
class Input(TypedDict):
    """Input già controllati da prepara(): le percentuali sono frazioni (0.8% -> 0.008)."""
    ral: float
    mensilita: int
    mese14: int
    assunzione: date
    fine: Optional[date]
    anni_tfr: int
    inflazione: float
    regione: str
    comunale: float
    esenzione: float
    fondo: float
    irpef: Optional[RigheIrpef]


class Addizionali(TypedDict):
    """Addizionali maturate in un anno, che si trattengono in quello successivo."""
    regionale: float
    comunale: float
    acconto: float              # parte della comunale già trattenuta come acconto


class Benefici(TypedDict):
    """Detrazioni e bonus di un anno intero, più l'IRPEF netta che ne risulta."""
    lavoro: float               # detrazione per lavoro dipendente
    cuneo: float                # ulteriore detrazione, redditi da 20.000 a 40.000 euro
    somma: float                # somma esente, redditi fino a 20.000 euro
    integrativo: float          # trattamento integrativo, redditi fino a 15.000 euro
    netta: float


class Cedolino(TypedDict):
    """Un cedolino. Gli importi sono positivi: il segno di ogni voce sta in VOCI."""
    nome: str                   # "Gennaio", "Tredicesima", ...
    mese: int                   # 1-12, il mese in cui viene pagato
    giorni: int                 # giorni retribuiti; 0 per tredicesima e quattordicesima
    nota: str                   # "14 giorni" o "10/12", vuota se il periodo è intero
    lordo: float
    inps: float
    extra: float                # contributo aggiuntivo dell'1%
    fondo: float
    cong_inps: float            # conguaglio contributi, solo sull'ultimo cedolino
    imponibile: float
    irpef: float                # lorda
    lavoro: float
    cuneo: float
    cong_irpef: float           # conguaglio IRPEF, solo sull'ultimo cedolino
    somma: float
    integrativo: float
    regionale: float
    com_saldo: float
    com_acconto: float
    reg_anno: float             # addizionali dell'anno in corso, solo alla fine del rapporto
    com_anno: float
    netto: float


class Anno(TypedDict):
    """Risultato di un anno."""
    anno: int
    cedolini: List[Cedolino]
    lordo: float
    netto: float
    maturate: Addizionali
    legge: Tabella              # scaglioni IRPEF di legge validi in quell'anno
    anno_irpef: int             # anno a cui quegli scaglioni si riferiscono


class Liquidazione(TypedDict):
    """Imposta e netto del TFR se il rapporto finisse in quel momento."""
    lordo: float                # quote e rivalutazioni, prima di ogni imposta
    riferimento: float          # reddito di riferimento, che determina l'aliquota
    aliquota: float             # aliquota media, da 0 a 1
    clausola_2006: bool         # True se convengono gli scaglioni del 2006
    detrazione: float
    imposta: float              # sulle quote, già tolta la detrazione
    netto: float


class AnnoTfr(Liquidazione):
    """Il TFR alla fine di un anno, o alla data di fine rapporto."""
    anno: int
    mesi: int                   # mesi maturati nell'anno
    retribuzione: float         # retribuzione utile dell'anno, ratei compresi
    quota: float
    rivalutazione: float
    sostitutiva: float          # imposta del 17% sulla rivalutazione
    fondo: float                # accantonato, al netto della sola imposta sostitutiva


# fmt: on
# ================================================================ CALCOLO
def cent(x: float) -> float:
    """Arrotonda al centesimo, con i mezzi centesimi lontano da zero.

    round() di Python arrotonda i mezzi al pari più vicino, un cedolino no.
    Il termine 1e-7 compensa gli errori binari: 1.005 è memorizzato come 1.00499...
    """
    return math.copysign(math.floor(abs(x) * 100 + 1e-7 + 0.5) / 100, x) + 0.0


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


def scaglioni(reddito: float, tabella: Tabella) -> float:
    """Imposta a scaglioni: ogni aliquota colpisce solo la parte di reddito nella sua fascia.

    >>> scaglioni(30000, [(0, 0.23), (28000, 0.33), (50000, 0.43)])
    7100.0
    """
    limiti = [da for da, _ in tabella[1:]] + [math.inf]
    return sum(
        al * max(0, min(reddito, fino) - da) for (da, al), fino in zip(tabella, limiti)
    )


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


# ================================================================ CALCOLO DEL TFR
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


# ================================================================ INGRESSO E STAMPA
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


def eur(x: float) -> str:
    """Formatta all'italiana: 1234.5 -> '1.234,50'."""
    return f"{x:,.2f}".translate(str.maketrans(",.", ".,"))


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


def netto_mensile(r: Anno) -> Tuple[Cedolino, Cedolino, float]:
    """Cedolini con netto minimo e massimo, e media: solo mesi interi, senza mensilità aggiuntive."""
    mesi = [c for c in r["cedolini"] if c["giorni"]]
    interi = [c for c in mesi if c["giorni"] == giorni_mese(r["anno"], c["mese"])]
    interi = interi or mesi

    minimo = min(interi, key=lambda c: c["netto"])
    massimo = max(interi, key=lambda c: c["netto"])
    media = sum(c["netto"] for c in interi) / len(interi)
    return minimo, massimo, media


def leggi_irpef(testo: str) -> RigheIrpef:
    """Legge l'opzione --irpef: '28000:23,55000:33,43' -> [(28000, 23), (55000, 33), (None, 43)]."""
    *prime, ultima = testo.split(",")
    righe: List[Tuple[Optional[float], Optional[float]]] = []
    for p in prime:
        fino, aliquota = p.split(":")
        righe.append((float(fino), float(aliquota)))
    return righe + [(None, float(ultima))]


# ================================================================ INTERFACCIA NEL BROWSER
PORTA: int = 8765  # se è occupata prova le nove successive


def per_pagina(vista: str, r: Anno, unico: bool) -> Dict[str, Any]:
    """Converte un anno nella forma che serve a index.html (vedi disegna() nella pagina).

    vista è la chiave di simula(); unico è True se assunzione e fine cadono nello stesso anno.
    """

    def voci(c: Dict[str, Any], prima: str) -> List[List[Any]]:
        """Righe [nome, importo con segno, stile]; prima è il nome della riga del lordo."""
        tipo = {"imponibile": "info", "netto": "net"}
        return [
            [prima if k == "lordo" else nome, cent(segno * c[k]), tipo.get(k, "")]
            for nome, k, segno in VOCI
        ]

    def nome_lordo(c: Cedolino) -> str:
        """Per esempio "Retribuzione ordinaria (14 giorni)" o "Tredicesima (10/12)"."""
        nome = "Retribuzione ordinaria" if c["giorni"] else c["nome"]
        return f"{nome} ({c['nota']})" if c["nota"] else nome

    ced = r["cedolini"]
    maturate = r["maturate"]["regionale"] + r["maturate"]["comunale"]
    etichetta = {
        "1": f"{r['anno']}, assunzione",
        "2": f"{r['anno']}, secondo anno",
        "regime": "A regime",
        "fine": f"{r['anno']}, {'assunzione e fine' if unico else 'fine rapporto'}",
    }[vista]

    nota = f"In quest'anno maturano {eur(maturate)} € di addizionali" + {
        "regime": ", in linea con quelle trattenute.",
        "fine": ", trattenute per intero nell'ultimo cedolino.",
    }.get(vista, ", trattenute quasi del tutto l'anno successivo.")
    if ced[-1]["netto"] < 0:
        nota += " L'ultimo cedolino è negativo: di solito l'azienda recupera la differenza dal TFR."

    totali = {k: sum(importo(c, k) for c in ced) for _, k, _ in VOCI}
    minimo, massimo, media = netto_mensile(r)

    return dict(
        etichetta=etichetta,
        nota=nota,
        file="a_regime" if vista == "regime" else str(r["anno"]),
        anno_irpef=r["anno_irpef"],
        legge=r["legge"],
        lordo=r["lordo"],
        netto=r["netto"],
        mese=dict(
            min=[minimo["nome"], minimo["netto"]],
            max=[massimo["nome"], massimo["netto"]],
            media=media,
        ),
        cedolini=[
            dict(
                nome=c["nome"],
                nota=c["nota"],
                conguaglio=cent(-c["cong_irpef"]),
                lordo=c["lordo"],
                netto=c["netto"],
                voci=voci(cast(Dict[str, Any], c), nome_lordo(c)),
            )
            for c in ced
        ],
        totali=voci(totali, "Retribuzione lorda"),
    )


def tfr_per_pagina(inp: Input) -> Dict[str, Any]:
    """Il TFR nella forma che serve a index.html: una riga per anno, con il dettaglio."""
    anni = simula_tfr(inp)

    def data(a: AnnoTfr) -> str:
        """Il giorno a cui si riferisce la riga, per esempio "31 dicembre 2027"."""
        giorno = (
            inp["fine"] if inp["fine"] and a is anni[-1] else date(a["anno"], 12, 31)
        )
        return f"{giorno.day} {MESI[giorno.month - 1].lower()} {giorno.year}"

    def nota(a: AnnoTfr) -> str:
        """I mesi maturati, se l'anno non è intero."""
        if a["mesi"] == 12:
            return ""
        return "1 mese" if a["mesi"] == 1 else f"{a['mesi']} mesi"

    def voci(a: AnnoTfr) -> List[List[Any]]:
        """Prima ciò che è maturato nell'anno, poi la liquidazione a quella data."""
        clausola = ", scaglioni 2006" if a["clausola_2006"] else ""
        return [
            ["Retribuzione utile dell'anno", a["retribuzione"], "info"],
            ["Quota dell'anno", a["quota"], ""],
            ["Rivalutazione del fondo precedente", a["rivalutazione"], ""],
            ["Imposta sulla rivalutazione (17%)", -a["sostitutiva"], ""],
            ["Fondo accantonato", a["fondo"], "net"],
            ["Reddito di riferimento", a["riferimento"], "info"],
            [f"Aliquota media{clausola}", a["aliquota"], "perc"],
            ["Imposta sul TFR", -cent(a["imposta"] + a["detrazione"]), ""],
            ["Detrazione", a["detrazione"], ""],
            ["Netto alla fine del rapporto", a["netto"], "net"],
        ]

    return dict(
        fine=inp["fine"] is not None,
        anni=[
            dict(
                nome=data(a),
                nota=nota(a),
                lordo=a["lordo"],
                netto=a["netto"],
                voci=voci(a),
            )
            for a in anni
        ],
    )


def risposta(percorso: str, dati: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Risponde alle due richieste della pagina.

    /config   valori iniziali dei campi, elenco delle regioni, scaglioni di legge, testo delle ipotesi e riferimenti
    /calcola  gli anni da mostrare e il TFR, dati gli input nella forma di prepara()
    """
    if percorso == "/config":
        return dict(
            app="remunerator",
            regioni=list(REGIONI),
            legge=IRPEF_LEGGE,
            ipotesi=IPOTESI,
            avvertenza=AVVERTENZA,
            riferimenti=RIFERIMENTI,
            iniziali=dict(
                ral=RAL,
                mensilita=MENSILITA,
                mese14=MESE_QUATTORDICESIMA,
                assunzione=ASSUNZIONE,
                fine=FINE_RAPPORTO,
                anni_tfr=ANNI_TFR,
                inflazione=INFLAZIONE,
                regione=REGIONE,
                comune=COMUNE,
                comunale=ADD_COMUNALE,
                esenzione=ESENZIONE_COMUNALE,
                fondo=FONDO_BILATERALE,
                irpef=IRPEF,
            ),
        )

    inp = prepara(**(dati or {}))
    viste = simula(inp)
    return dict(
        anni=[per_pagina(v, r, len(viste) == 1) for v, r in viste.items()],
        tfr=tfr_per_pagina(inp),
    )


def rispondi(percorso: str, corpo: str = "") -> str:
    """Come risposta(), ma riceve e restituisce testo JSON; gli errori diventano {"errore": messaggio}.

    È il punto di ingresso comune al server locale e alla pagina online.
    """
    try:
        esito = risposta(percorso, json.loads(corpo) if corpo else None)
    except ValueError as errore:
        esito = dict(errore=str(errore))
    except Exception as errore:
        esito = dict(
            errore=f"Errore in remunerator.py: {type(errore).__name__}: {errore}"
        )
    return json.dumps(esito)


class Pagina(BaseHTTPRequestHandler):
    """Serve index.html e ne esegue i calcoli.

    A ogni richiesta controlla se questo file è cambiato e, se serve, lo rilegge: così una
    modifica alle regole si vede ricaricando la pagina, senza riavviare il server.
    """

    # (ora di modifica, contenuto) di questo file
    letto: Optional[Tuple[float, Dict[str, Any]]] = None

    def do_GET(self) -> None:
        """La pagina e i suoi valori iniziali."""
        if self.path == "/config":
            self.calcola()
        elif self.path == "/":
            try:
                pagina = Path(__file__).with_name("index.html").read_bytes()
                self.invia(200, pagina, "text/html")
            except OSError:
                testo = (
                    "Manca index.html: mettilo nella stessa cartella di remunerator.py."
                )
                self.invia(404, testo.encode(), "text/plain")
        else:
            self.invia(404, b"", "text/plain")

    def do_POST(self) -> None:
        """Una richiesta di calcolo, in JSON."""
        json_ricevuto = self.headers.get_content_type() == "application/json"
        if self.path == "/calcola" and json_ricevuto:
            lunghezza = int(self.headers.get("Content-Length") or 0)
            self.calcola(self.rfile.read(min(lunghezza, 100_000)))
        else:
            self.invia(404, b"", "text/plain")

    def calcola(self, corpo: Optional[bytes] = None) -> None:
        """Esegue rispondi() con la versione più recente del file e invia il risultato in JSON."""
        try:
            ora = os.path.getmtime(__file__)
            if (
                not Pagina.letto or Pagina.letto[0] != ora
            ):  # file modificato: lo rilegge
                Pagina.letto = ora, runpy.run_path(__file__)
            rispondi_aggiornata = Pagina.letto[1]["rispondi"]
            testo = corpo.decode() if corpo else ""
            esito = str(rispondi_aggiornata(self.path, testo))
        except Exception as errore:
            # Per esempio uno sbaglio nel file appena salvato
            messaggio = f"Errore in remunerator.py: {type(errore).__name__}: {errore}"
            esito = json.dumps(dict(errore=messaggio))

        self.invia(200, esito.encode(), "application/json")

    def invia(self, stato: int, corpo: bytes, tipo: str) -> None:
        """Invia una risposta HTTP completa."""
        host = self.headers.get("Host", "").split(":")[0]
        if host not in ("127.0.0.1", "localhost"):  # solo da questo computer
            stato, corpo = 403, b""

        self.send_response(stato)
        self.send_header("Content-Type", f"{tipo}; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, format: str, *args: Any) -> None:
        """Non scrive nel terminale una riga per ogni richiesta."""


def avvia_interfaccia() -> None:
    """Avvia il server e apre la pagina nel browser; se è già attivo riusa quello."""
    # Su Windows questa opzione lascerebbe aprire due server sulla stessa porta
    ThreadingHTTPServer.allow_reuse_address = os.name != "nt"

    for porta in range(PORTA, PORTA + 10):
        indirizzo = f"http://127.0.0.1:{porta}/"
        try:
            server = ThreadingHTTPServer(("127.0.0.1", porta), Pagina)
        except OSError:  # porta occupata: siamo già noi?
            try:
                with urllib.request.urlopen(indirizzo + "config", timeout=2) as f:
                    if json.load(f).get("app") == "remunerator":
                        print(f"remunerator è già aperto: {indirizzo}")
                        webbrowser.open(indirizzo)
                        return
            except (OSError, ValueError, AttributeError):
                pass
            continue

        print(f"remunerator è attivo su {indirizzo}")
        print("Per chiuderlo, chiudi questa finestra.", flush=True)
        threading.Timer(0.3, webbrowser.open, [indirizzo]).start()

        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        return

    raise SystemExit("Nessuna porta libera: chiudi altri programmi e riprova.")


# ================================================================ RIGA DI COMANDO
def scegli_vista(inp: Input, vista: str) -> Anno:
    """L'anno da mostrare. Solleva ValueError se con quelle date non esiste."""
    viste = simula(inp)
    if vista not in viste:
        raise ValueError(
            f"--vista {vista} non esiste con queste date: scegli tra {', '.join(viste)}"
        )
    return viste[vista]


def cmd_cedolini(vista: str, voci: bool, **dati: Any) -> None:
    """Stampa i cedolini di un anno; con voci=True, anche il dettaglio di ognuno."""
    r = scegli_vista(prepara(**dati), vista)
    ced = r["cedolini"]
    titolo = "A regime" if vista == "regime" else r["anno"]
    minimo, massimo, media = netto_mensile(r)
    print(
        f"{titolo}: lordo {eur(r['lordo'])} EUR, "
        f"{len(ced)} mensilità, "
        f"netto {eur(r['netto'])} EUR"
    )
    print(
        f"Netto al mese: min {eur(minimo['netto'])} ({minimo['nome'].lower()}), "
        f"max {eur(massimo['netto'])} ({massimo['nome'].lower()}), "
        f"media {eur(media)}\n"
    )

    print(f"{'Cedolino':<22}{'':<12}{'Lordo':>12}{'Trattenute':>13}{'Netto':>12}")
    for c in ced:
        print(
            f"{c['nome']:<22}"
            f"{c['nota']:<12}"
            f"{eur(c['lordo']):>12}"
            f"{eur(c['netto'] - c['lordo']):>13}"
            f"{eur(c['netto']):>12}"
        )
        if voci:
            for nome, chiave, segno in VOCI[1:-1]:
                valore = importo(c, chiave)
                if valore:
                    print(f"    {nome:<46}{eur(segno * valore):>12}")
    print(
        f"{'Totale anno':<34}"
        f"{eur(r['lordo']):>12}"
        f"{eur(r['netto'] - r['lordo']):>13}"
        f"{eur(r['netto']):>12}"
    )


def cmd_tfr(**dati: Any) -> None:
    """Stampa il TFR alla fine di ogni anno."""
    anni = simula_tfr(prepara(**dati))
    print(
        f"{'TFR a fine':<12}{'Mesi':>5}{'Quota':>12}{'Rivalutaz.':>12}"
        f"{'Lordo':>13}{'Aliquota':>10}{'Netto':>13}"
    )
    for q in anni:
        aliquota = eur(100 * q["aliquota"]) + "%"
        print(
            f"{q['anno']:<12}"
            f"{q['mesi']:>5}"
            f"{eur(q['quota']):>12}"
            f"{eur(q['rivalutazione']):>12}"
            f"{eur(q['lordo']):>13}"
            f"{aliquota:>10}"
            f"{eur(q['netto']):>13}"
        )


def cmd_esporta(file: str, vista: str, **dati: Any) -> None:
    """Salva in CSV le voci dei cedolini di un anno, una colonna per cedolino."""
    ced = scegli_vista(prepara(**dati), vista)["cedolini"]

    # Punto e virgola, virgola decimale e BOM: così Excel in italiano lo apre correttamente
    with open(file, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Voce", *(c["nome"] for c in ced), "Totale"])
        for nome, chiave, segno in VOCI:
            valori = [segno * importo(c, chiave) for c in ced]
            if any(valori):
                colonne = [*valori, sum(valori)]
                w.writerow([nome, *(f"{v:.2f}".replace(".", ",") for v in colonne)])
    print(f"Salvato {file}")


def cmd_ipotesi() -> None:
    """Stampa le ipotesi del calcolo, l'avvertenza e i riferimenti."""
    for titolo, frasi in IPOTESI:
        print(titolo)
        for frase in frasi:
            print(f"- {frase}")
        print()

    print("Riferimenti")
    for testo, indirizzo in RIFERIMENTI:
        print(f"- {testo}: {indirizzo}")
    print(f"\nAvvertenza\n{AVVERTENZA}")


# Un argomento è (nome, parametri di add_argument). I nomi sono quelli di prepara().
Argomento = Tuple[str, Dict[str, Any]]


class Comando(TypedDict):
    """Un comando del terminale: aggiungerne uno a COMANDI basta per renderlo disponibile."""

    esegui: Callable[..., None]  # riceve gli argomenti come parametri con nome
    aiuto: str
    argomenti: List[Argomento]


CONTRATTO: List[Argomento] = [
    (
        "--ral",
        dict(
            type=float,
            default=RAL,
            metavar="EURO",
            help="lordo annuo (%(default)s)",
        ),
    ),
    (
        "--mensilita",
        dict(
            type=int,
            default=MENSILITA,
            choices=(13, 14),
            help="numero di mensilità (%(default)s)",
        ),
    ),
    (
        "--assunzione",
        dict(
            default=ASSUNZIONE,
            metavar="AAAA-MM-GG",
            help="data di assunzione (%(default)s)",
        ),
    ),
    (
        "--fine",
        dict(
            default=FINE_RAPPORTO,
            metavar="AAAA-MM-GG",
            help="fine del rapporto, se prevista",
        ),
    ),
    (
        "--irpef",
        dict(
            type=leggi_irpef,
            default=IRPEF,
            metavar="SCAGLIONI",
            help="per esempio 28000:23,55000:33,43 (valori di legge)",
        ),
    ),
]

CEDOLINO: List[Argomento] = [
    (
        "--mese14",
        dict(
            type=int,
            default=MESE_QUATTORDICESIMA,
            choices=(6, 7),
            help="mese della quattordicesima (%(default)s)",
        ),
    ),
    (
        "--regione",
        dict(
            default=REGIONE,
            help="regione di residenza (%(default)s)",
        ),
    ),
    (
        "--comunale",
        dict(
            type=float,
            default=ADD_COMUNALE,
            metavar="PERC",
            help="addizionale comunale in percento (%(default)s)",
        ),
    ),
    (
        "--esenzione",
        dict(
            type=float,
            default=ESENZIONE_COMUNALE,
            metavar="EURO",
            help="reddito esente dalla comunale (%(default)s)",
        ),
    ),
    (
        "--fondo",
        dict(
            type=float,
            default=FONDO_BILATERALE,
            metavar="PERC",
            help="fondo bilaterale in percento (%(default)s)",
        ),
    ),
    (
        "--vista",
        dict(
            default=VISTA,
            choices=("1", "2", "regime", "fine"),
            help="anno di assunzione, secondo anno, a regime o ultimo anno (%(default)s)",
        ),
    ),
]

STIMA_TFR: List[Argomento] = [
    (
        "--anni",
        dict(
            dest="anni_tfr",
            type=int,
            default=ANNI_TFR,
            metavar="N",
            help="anni da stimare, senza --fine (%(default)s)",
        ),
    ),
    (
        "--inflazione",
        dict(
            type=float,
            default=INFLAZIONE,
            metavar="PERC",
            help="inflazione annua attesa in percento (%(default)s)",
        ),
    ),
]

VOCI_SI: Argomento = (
    "--voci",
    dict(
        action="store_true",
        help="mostra tutte le voci di ogni cedolino",
    ),
)

FILE: Argomento = (
    "file",
    dict(
        nargs="?",
        default="cedolini.csv",
        help="file da scrivere, sostituito se esiste (%(default)s)",
    ),
)

COMANDI: Dict[str, Comando] = {
    "apri": {
        "esegui": avvia_interfaccia,
        "aiuto": "apre l'interfaccia nel browser",
        "argomenti": [],
    },
    "cedolini": {
        "esegui": cmd_cedolini,
        "aiuto": "mostra i cedolini di un anno",
        "argomenti": [*CONTRATTO, *CEDOLINO, VOCI_SI],
    },
    "tfr": {
        "esegui": cmd_tfr,
        "aiuto": "mostra il TFR anno per anno",
        "argomenti": [*CONTRATTO, *STIMA_TFR],
    },
    "esporta": {
        "esegui": cmd_esporta,
        "aiuto": "salva i cedolini di un anno in un file CSV",
        "argomenti": [FILE, *CONTRATTO, *CEDOLINO],
    },
    "ipotesi": {
        "esegui": cmd_ipotesi,
        "aiuto": "mostra le ipotesi del calcolo",
        "argomenti": [],
    },
}


def main() -> None:
    """Riga di comando: costruisce le opzioni da COMANDI ed esegue il comando scelto."""
    parser = argparse.ArgumentParser(
        prog="remunerator",
        usage="%(prog)s <comando> [opzioni]",
        description="Stima dei cedolini e del TFR in Italia.",
        epilog="Usa 'remunerator <comando> -h' per le opzioni di un comando.",
    )
    gruppo = parser.add_subparsers(
        dest="comando", metavar="<comando>", title="comandi", prog="remunerator"
    )

    parser_comandi: Dict[str, argparse.ArgumentParser] = {}
    for nome, comando in COMANDI.items():
        aiuto = comando["aiuto"]
        parser_comandi[nome] = gruppo.add_parser(nome, help=aiuto, description=aiuto)
        for argomento, parametri in comando["argomenti"]:
            parser_comandi[nome].add_argument(argomento, **parametri)

    opzioni = vars(parser.parse_args())
    scelto = opzioni.pop("comando")
    if scelto is None:
        parser.print_help()
        return

    try:
        COMANDI[scelto]["esegui"](**opzioni)
    except (ValueError, OSError) as errore:
        parser_comandi[scelto].error(str(errore))


if __name__ == "__main__":
    main()
