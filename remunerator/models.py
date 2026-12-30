"""Forma dei dati che passano da una funzione all'altra."""

from __future__ import annotations

from datetime import date
from typing import List, Optional, Sequence, Tuple, TypedDict

# fmt: off
# I commenti e i testi sono incolonnati a mano: Black non li tocca.

# Alias usati dalle costanti
Tabella = List[Tuple[float, float]]                             # scaglioni: [(da euro, aliquota 0-1), ...]
RigheIrpef = Sequence[Tuple[Optional[float], Optional[float]]]  # scaglioni scritti dall'utente: [(fino a euro, %), ...]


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
