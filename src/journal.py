"""Print one line per pipeline step, and keep that line in run_steps."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from src.db import horodatage
from src.slack import envoyer_slack

STATUTS = {
    "ok": "SUCCESS",
    "echec": "FAILED",
    "non_execute": "NOT_EXECUTED",
}


class Journal:
    def __init__(self, conn: sqlite3.Connection, run_id: str):
        self.conn = conn
        self.run_id = run_id
        self.debut_run = datetime.now().replace(microsecond=0)
        self._termine = False

    def demarrer(self) -> None:
        self.conn.execute(
            """
            INSERT INTO runs (run_id, date_debut, statut)
            VALUES (?, ?, 'RUNNING')
            """,
            (self.run_id, horodatage(self.debut_run)),
        )
        self.conn.commit()

    def enregistrer(
        self,
        etape: str,
        debut: datetime,
        statut: str,
        lignes_lues: int | None = None,
        lignes_ecrites: int | None = None,
        message: str = "",
    ) -> None:
        fin = datetime.now().replace(microsecond=0)
        self.conn.execute(
            """
            INSERT INTO run_steps (
                run_id, etape, statut, date_debut, date_fin, duree_secondes,
                lignes_lues, lignes_ecrites, message
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                self.run_id,
                etape,
                STATUTS.get(statut, statut),
                horodatage(debut),
                horodatage(fin),
                round((fin - debut).total_seconds(), 3),
                lignes_lues,
                lignes_ecrites,
                message or None,
            ),
        )
        self.conn.commit()
        volumes = f"lues {lignes_lues if lignes_lues is not None else '-'}, écrites {lignes_ecrites if lignes_ecrites is not None else '-'}"
        suffixe = f" — {message}" if message else ""
        print(
            f"[{statut}] {self.run_id} {etape} dès {debut:%H:%M:%S} ({volumes}){suffixe}",
            flush=True,
        )

        # flush=True forces Python to send the printed output to the terminal immediately instead of keeping it temporarily in the output buffer.

    def terminer(self, statut: str, message_erreur: str = "") -> None:
        if self._termine:
            return
        self._termine = True
        fin = datetime.now().replace(microsecond=0)
        self.conn.execute(
            """
            UPDATE runs
            SET date_fin = ?, statut = ?, duree_secondes = ?, message_erreur = ?
            WHERE run_id = ?
            """,
            (
                horodatage(fin),
                statut,
                round((fin - self.debut_run).total_seconds(), 3),
                message_erreur or None,
                self.run_id,
            ),
        )
        self.conn.commit()
        if statut == "FAILED":
            _alerter_echec(self.run_id, message_erreur)


def _alerter_echec(run_id: str, message_erreur: str) -> None:
    motif = message_erreur or "erreur non précisée"
    try:
        envoyer_slack(f"Pipeline en échec {run_id} : {motif}")
    except Exception:
        return
