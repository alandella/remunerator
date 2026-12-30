"""Piccolo server locale per index.html, avviato da remunerator apri."""

from __future__ import annotations

import importlib
import json
import os
import sys
import threading
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, Optional

PORTA: int = 8765  # se è occupata prova le nove successive

PACCHETTO = "remunerator"
CARTELLA = Path(__file__).parent


class Programma:
    """Il calcolo, sempre nella versione più recente dei file.

    A ogni richiesta controlla se un file del pacchetto è cambiato e, se serve, li rilegge tutti:
    così una modifica alle regole si vede ricaricando la pagina, senza riavviare il server.
    """

    def __init__(self) -> None:
        # Le richieste possono arrivare insieme: i file si rileggono una alla volta
        self.blocco = threading.Lock()
        # Ora di modifica di ogni file, all'ultima lettura
        self.letti: Dict[str, int] = {}
        self.rispondi: Optional[Callable[[str, str], str]] = None

    def aggiornato(self) -> Callable[[str, str], str]:
        """La funzione rispondi() di web.py."""
        with self.blocco:
            ora = {f.name: f.stat().st_mtime_ns for f in CARTELLA.glob("*.py")}
            if self.rispondi is None or ora != self.letti:
                # Dimentica i moduli già caricati. Se la lettura dei nuovi fallisce,
                # rispondi resta None e si riprova alla prossima richiesta.
                self.rispondi = None
                # Niente .pyc: due modifiche nello stesso secondo userebbero quello vecchio
                sys.dont_write_bytecode = True
                for nome in list(sys.modules):
                    if nome == PACCHETTO or nome.startswith(PACCHETTO + "."):
                        del sys.modules[nome]
                importlib.invalidate_caches()
                self.rispondi = importlib.import_module(PACCHETTO + ".web").rispondi
                self.letti = ora
            return self.rispondi


class Pagina(BaseHTTPRequestHandler):
    """Serve index.html e ne esegue i calcoli."""

    programma = Programma()

    def do_GET(self) -> None:
        """La pagina e i suoi valori iniziali."""
        if self.path == "/config":
            self.calcola()
        elif self.path == "/":
            try:
                pagina = (CARTELLA.parent / "index.html").read_bytes()
                self.invia(200, pagina, "text/html")
            except OSError:
                testo = (
                    "Manca index.html: deve stare accanto alla cartella remunerator."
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
        """Esegue rispondi() e invia il risultato in JSON."""
        try:
            testo = corpo.decode() if corpo else ""
            esito = self.programma.aggiornato()(self.path, testo)
        except Exception as errore:
            # Per esempio uno sbaglio in un file appena salvato
            messaggio = f"Errore nel programma: {type(errore).__name__}: {errore}"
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
