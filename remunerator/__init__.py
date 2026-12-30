"""remunerator - stima dei cedolini mese per mese e del trattamento di fine rapporto (Italia).

Non servono librerie esterne, basta Python 3.8 o successivo.

    constants.py      valori iniziali, regole fiscali e scelte del calcolo: da aggiornare ogni anno
    assumptions.py    ipotesi, avvertenza e riferimenti mostrati nella pagina
    models.py         forma dei dati che passano da una funzione all'altra
    inputs.py         controllo degli input
    taxes.py          IRPEF, detrazioni, bonus e addizionale regionale
    payslips.py       cedolini di un anno
    severance.py      TFR
    formatting.py     numeri scritti all'italiana

    web.py            risposte per index.html, in locale e online
    server.py         piccolo server locale
    commands.py       una funzione per ogni comando del terminale
    cli.py            opzioni e comandi

Uso da un altro programma:
    from remunerator import prepara, simula, simula_tfr
    inp = prepara(ral=40000, mensilita=13, fine="2030-06-30")
    simula(inp)["regime"]["netto"], simula_tfr(inp)[-1]["netto"]
"""

from .assumptions import *
from .constants import *
from .formatting import *
from .inputs import *
from .models import *
from .payslips import *
from .severance import *
from .taxes import *
