"""Ipotesi, avvertenza e riferimenti, mostrati in fondo alla pagina e da remunerator ipotesi."""

from __future__ import annotations

from typing import List, Tuple

from .constants import (
    ANNO_REGOLE,
    DETRAZIONE_EXTRA,
    DETRAZIONE_PIENA,
    FONTE_IRPEF,
    GIORNI_RATEO,
    IRPEF_PER_ANNO,
    MESI,
    MESI_ACCONTO,
    MESI_SALDO,
)
from .formatting import numero
from .payslips import n_rate


def periodo(mesi: Tuple[int, int]) -> str:
    """Per esempio (1, 11) -> 'da gennaio a novembre'."""
    return f"da {MESI[mesi[0] - 1].lower()} a {MESI[mesi[1] - 1].lower()}"


def eccezioni_irpef() -> List[str]:
    """Una frase per ogni anno presente in IRPEF_PER_ANNO, con i suoi scaglioni."""
    frasi = []
    for anno, tabella in IRPEF_PER_ANNO.items():
        limiti = [f"fino a {numero(da)} €" for da, _ in tabella[1:]] + ["oltre"]
        fasce = [
            f"{numero(round(100 * al, 4))}% {limite}"
            for (_, al), limite in zip(tabella, limiti)
        ]
        fonte = f" ({FONTE_IRPEF[anno]})" if anno in FONTE_IRPEF else ""
        frasi.append(
            f"Fa eccezione il {anno}, solo per gli scaglioni dell'IRPEF{fonte}: {', '.join(fasce)}."
        )
    return frasi


# fmt: off
# I commenti e i testi sono incolonnati a mano: Black non li tocca.

# Testo mostrato in fondo alla pagina: (titolo, frasi) per ogni sezione, da aggiungere, togliere o riscrivere.
# Un punto sta su una riga se non supera i 175 caratteri circa.
# Tra graffe ci sono i valori presi dal programma. Cambiare solo le parole non cambia il calcolo.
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
