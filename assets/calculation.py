"""Ridisegna i grafici del README, calculation.svg e calculation-dark.svg.

Da rilanciare quando cambiano le regole fiscali:

    python assets/calculation.py

Gli importi vengono da remunerator.py. Lo script li stampa anche a schermo, perché il netto
e l'anno delle regole sono scritti pure nel README e vanno aggiornati a mano.
"""
import sys
from pathlib import Path
from typing import List, Tuple

CARTELLA = Path(__file__).resolve().parent
sys.path.insert(0, str(CARTELLA.parent))
sys.dont_write_bytecode = True

import remunerator as R  # noqa: E402

# Esempio mostrato: valori fissi, indipendenti da quelli scritti in cima a remunerator.py.
RAL, MENSILITA, COMUNALE, FONDO = 40000, 14, 0.8, 0.3333
ESEMPIO = R.prepara(ral=RAL, mensilita=MENSILITA, mese14=7, assunzione="2027-01-01", regione="Lombardia",
                    comunale=COMUNALE, esenzione=23000, fondo=FONDO, irpef=None, fine=None)

# Tipo di riga, che ne decide il colore
TOTALE, TOLTO, AGGIUNTO = 0, 1, 2
Riga = Tuple[str, str, float, int]              # nome, spiegazione, importo con segno, tipo

# file, testo, testo secondario, griglia, colori dei tre tipi
TEMI = (
    ("calculation.svg", "#161a26", "#5b6178", "#d6dae4", ("#2e5bd8", "#e34948", "#1baf7a")),
    ("calculation-dark.svg", "#f0f3f8", "#a3aabd", "#343b4a", ("#4a78e8", "#e66767", "#199e70")),
)
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"

# Misure in pixel
LARGHEZZA, SINISTRA, AREA, ALTO, PASSO = 860, 270, 500, 58, 46


def testo_scaglioni(reddito: float) -> str:
    """Gli scaglioni che toccano quel reddito: '23% up to €28,000, then 33%'."""
    fasce = [(da, f"{al * 100:.4g}%") for da, al in R.IRPEF_LEGGE if da < reddito]
    testo = fasce[0][1]
    for da, aliquota in fasce[1:]:
        testo += f" up to €{da:,.0f}, then {aliquota}"
    return testo


def righe() -> List[Riga]:
    """Le voci di un anno a regime, dal lordo al netto."""
    anno = R.simula(ESEMPIO)["regime"]

    def totale(voce: str) -> float:
        return sum(R.importo(c, voce) for c in anno["cedolini"])

    lordo, reddito, netto = anno["lordo"], totale("imponibile"), anno["netto"]
    b = R.benefici(reddito, 1, R.IRPEF_LEGGE)
    elenco: List[Riga] = [
        ("Gross salary", f"RAL, over {MENSILITA} payments", lordo, TOTALE),
        ("Social security", f"{R.INPS * 100:.4g}% INPS + {FONDO:.2f}% bilateral fund", reddito - lordo, TOLTO),
        ("Taxable income", "gross salary − social security", reddito, TOTALE),
        ("Income tax (IRPEF)", testo_scaglioni(reddito), -R.scaglioni(reddito, R.IRPEF_LEGGE), TOLTO),
        ("Employee tax credit", "shrinks to zero at €50,000", b["lavoro"], AGGIUNTO),
        ("Cuneo fiscale credit", "shrinks to zero at €40,000", b["cuneo"], AGGIUNTO),
        ("Regional surtax", "Lombardy, on the previous year", -totale("regionale"), TOLTO),
        ("Municipal surtax", f"Milan, {COMUNALE:g}%, on the previous year",
         -totale("com_saldo") - totale("com_acconto"), TOLTO),
        ("Net salary", "what reaches your bank account", netto, TOTALE),
    ]
    # Se le regole nuove introducono una voce che qui manca, meglio fermarsi che disegnare un grafico sbagliato.
    somma = lordo + sum(v for _, _, v, tipo in elenco if tipo != TOTALE)
    if abs(somma - netto) > 1:
        raise SystemExit(f"Le voci danno {somma:.2f} ma il netto è {netto:.2f}: manca una voce nel grafico.")
    return elenco


def disegna(elenco: List[Riga], testo: str, tenue: str, griglia: str, colori: Tuple[str, str, str]) -> str:
    """Grafico a cascata: ogni barra parte da dove finisce la precedente."""
    def x(valore: float) -> float:
        return SINISTRA + valore / RAL * AREA

    fondo = ALTO + PASSO * len(elenco)
    altezza = fondo + 34
    descrizione = "; ".join(f"{nome}: {v:,.0f} euros" for nome, _, v, _ in elenco)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {LARGHEZZA} {altezza}" width="{LARGHEZZA}" '
         f'height="{altezza}" role="img" aria-labelledby="t d" font-family="{FONT}">',
         '<title id="t">From gross to net salary</title>', f'<desc id="d">{descrizione}</desc>']

    for colore, nome, dove in zip(colori, ("Amount", "Subtracted", "Added back"), (270, 370, 490)):
        o.append(f'<rect x="{dove}" y="14" width="12" height="12" rx="3" fill="{colore}"/>'
                 f'<text x="{dove + 18}" y="25" font-size="14" fill="{tenue}">{nome}</text>')
    for v in range(0, RAL + 1, 10000):
        o.append(f'<path d="M{x(v)} {ALTO - 8}V{fondo}" stroke="{griglia}"/>'
                 f'<text x="{x(v)}" y="{fondo + 20}" font-size="12" fill="{tenue}" text-anchor="middle">€{v:,}</text>')

    corrente = 0.0
    for i, (nome, spiegazione, v, tipo) in enumerate(elenco):
        y = ALTO + PASSO * i
        inizio, corrente = (0.0, v) if tipo == TOTALE else (corrente, corrente + v)
        x1 = x(min(inizio, corrente))
        largo = max(abs(v) / RAL * AREA, 3)
        x2, y1, y2 = x1 + largo, y + 6, y + 26
        peso = 600 if tipo == TOTALE else 400
        o.append(f'<text x="0" y="{y + 14}" font-size="15" font-weight="{peso}" fill="{testo}">{nome}</text>'
                 f'<text x="0" y="{y + 31}" font-size="12.5" fill="{tenue}">{spiegazione}</text>')
        if tipo == TOTALE:                      # poggia sullo zero: arrotondata solo a destra
            o.append(f'<path d="M{x1:.1f} {y1}H{x2 - 4:.1f}q4 0 4 4V{y2 - 4}q0 4 -4 4H{x1:.1f}Z" fill="{colori[tipo]}"/>')
        else:
            o.append(f'<rect x="{x1:.1f}" y="{y1}" width="{largo:.1f}" height="20" rx="{min(3, largo / 2):.1f}" '
                     f'fill="{colori[tipo]}"/>')
        if i < len(elenco) - 1:
            o.append(f'<path d="M{x(corrente):.1f} {y2 + 2}V{y + PASSO + 4}" stroke="{tenue}" stroke-dasharray="2 3"/>')
        segno = {TOTALE: "", TOLTO: "−", AGGIUNTO: "+"}[tipo]
        o.append(f'<text x="{x2 + 8:.1f}" y="{y + 21}" font-size="14" font-weight="{peso}" fill="{testo}">'
                 f'{segno}€{abs(v):,.0f}</text>')
    return "\n".join(o + ["</svg>"]) + "\n"


if __name__ == "__main__":
    voci = righe()
    for file, *tema in TEMI:
        (CARTELLA / file).write_bytes(disegna(voci, *tema).encode("utf-8"))
        print("Scritto", CARTELLA / file)
    print(f"Regole {R.ANNO_REGOLE}")
    for nome, _, valore, _ in voci:
        print(f"  {nome:<22}{valore:>12,.2f}")
