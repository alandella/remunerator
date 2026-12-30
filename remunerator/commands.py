"""Una funzione cmd_...() per ogni comando del terminale."""

from __future__ import annotations

import csv
from typing import Any

from .assumptions import AVVERTENZA, IPOTESI, RIFERIMENTI
from .formatting import eur
from .inputs import prepara
from .models import Anno, Input
from .payslips import VOCI, importo, netto_mensile, simula
from .severance import simula_tfr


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
