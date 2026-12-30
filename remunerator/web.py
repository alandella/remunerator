"""Risposte per index.html. rispondi() è chiamata dal server locale e, online, da Pyodide."""

from __future__ import annotations

import json
from datetime import date
from typing import Any, Dict, List, Optional, cast

from .assumptions import AVVERTENZA, IPOTESI, RIFERIMENTI
from .constants import (
    ADD_COMUNALE,
    ANNI_TFR,
    ASSUNZIONE,
    COMUNE,
    ESENZIONE_COMUNALE,
    FINE_RAPPORTO,
    FONDO_BILATERALE,
    INFLAZIONE,
    IRPEF,
    IRPEF_LEGGE,
    MENSILITA,
    MESE_QUATTORDICESIMA,
    MESI,
    RAL,
    REGIONE,
    REGIONI,
)
from .formatting import eur
from .inputs import prepara
from .models import Anno, AnnoTfr, Cedolino, Input
from .payslips import VOCI, importo, netto_mensile, simula
from .severance import simula_tfr
from .taxes import cent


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
        esito = dict(errore=f"Errore nel programma: {type(errore).__name__}: {errore}")
    return json.dumps(esito)
