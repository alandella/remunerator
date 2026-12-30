"""Riga di comando: opzioni e comandi, elencati in COMANDI."""

from __future__ import annotations

import argparse
from typing import Any, Callable, Dict, List, Tuple, TypedDict

from .commands import cmd_cedolini, cmd_esporta, cmd_ipotesi, cmd_tfr
from .constants import (
    ADD_COMUNALE,
    ANNI_TFR,
    ASSUNZIONE,
    ESENZIONE_COMUNALE,
    FINE_RAPPORTO,
    FONDO_BILATERALE,
    INFLAZIONE,
    IRPEF,
    MENSILITA,
    MESE_QUATTORDICESIMA,
    RAL,
    REGIONE,
    VISTA,
)
from .inputs import leggi_irpef
from .server import avvia_interfaccia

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
