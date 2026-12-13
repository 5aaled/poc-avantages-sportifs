"""A missing file, a duplicated id, and a second run of the same period."""

from datetime import date

import pandas as pd

import config
from src.db import connect, init_db
from src.pipeline import executer


def test_fichier_source_manquant(tmp_path, monkeypatch):
    _isoler(tmp_path, monkeypatch)
    monkeypatch.setattr(config, "RH_FILE", tmp_path / "absent.xlsx")

    assert executer() == 1
    assert _statuts() == ["FAILED"]
    assert _nb_historique() == 0


def test_identifiant_en_double(tmp_path, monkeypatch):
    _isoler(tmp_path, monkeypatch)
    rh = tmp_path / "rh.xlsx"
    sport = tmp_path / "sport.xlsx"
    rh.write_bytes(b"x")
    sport.write_bytes(b"x")
    monkeypatch.setattr(config, "RH_FILE", rh)
    monkeypatch.setattr(config, "SPORT_FILE", sport)

    ligne_rh = {
        "ID salarié": 1,
        "Nom": "Test",
        "Prénom": "Ada",
        "Date de naissance": "1990-01-01",
        "BU": "Siège",
        "Date d'embauche": "2018-01-01",
        "Salaire brut": 40000,
        "Type de contrat": "CDI",
        "Nombre de jours de CP": 25,
        "Adresse du domicile": "1 rue du Test",
        "Moyen de déplacement": "véhicule thermique/électrique",
    }
    frames = {
        rh: pd.DataFrame([ligne_rh, ligne_rh]),
        sport: pd.DataFrame(
            [
                {"ID salarié": 1, "Pratique d'un sport": None},
                {"ID salarié": 1, "Pratique d'un sport": None},
            ]
        ),
    }
    monkeypatch.setattr("src.extract.pd.read_excel", lambda chemin, *args, **kwargs: frames[chemin])

    assert executer() == 1
    assert _statuts() == ["FAILED"]
    assert _nb_historique() == 0


def test_rejouer_la_meme_periode(tmp_path, monkeypatch):
    _isoler(tmp_path, monkeypatch)
    monkeypatch.setattr("src.pipeline.charger_sources", _salarie)
    monkeypatch.setattr("src.pipeline.calculer_trajets", lambda *args, **kwargs: (0, 0))

    assert executer() == 0
    assert executer() == 0

    conn = connect()
    activites = conn.execute("SELECT COUNT(*) FROM activites").fetchone()[0]
    eligibilite = conn.execute("SELECT COUNT(*) FROM eligibilite").fetchone()[0]
    historique = conn.execute(
        """
        SELECT date_reference, montant_prime
        FROM eligibilite_historique
        ORDER BY id
        """
    ).fetchall()
    slack = conn.execute("SELECT COUNT(*) FROM slack_notifications").fetchone()[0]
    conn.close()

    assert activites == 0
    assert eligibilite == 1
    assert _statuts() == ["SUCCESS", "SUCCESS"]
    assert len(historique) == 2
    assert historique[0]["date_reference"] == historique[1]["date_reference"] == "2026-12-13"
    assert historique[0]["montant_prime"] == historique[1]["montant_prime"]
    assert slack == 0


def _isoler(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "warehouse.db")
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "output")
    monkeypatch.setattr(config, "OUTBOX_DIR", tmp_path / "outbox")
    monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)


def _statuts() -> list[str]:
    conn = connect()
    init_db(conn)
    lignes = conn.execute("SELECT statut FROM runs ORDER BY date_debut, run_id").fetchall()
    conn.close()
    return [ligne["statut"] for ligne in lignes]


def _nb_historique() -> int:
    conn = connect()
    init_db(conn)
    nombre = conn.execute("SELECT COUNT(*) FROM eligibilite_historique").fetchone()[0]
    conn.close()
    return nombre


def _salarie() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "id_salarie": 1,
                "nom": "Test",
                "prenom": "Ada",
                "date_naissance": date(1990, 1, 1),
                "bu": "Siège",
                "date_embauche": date(2018, 1, 1),
                "salaire_brut": 40000.0,
                "type_contrat": "CDI",
                "jours_cp": 25,
                "adresse_domicile": "1 rue du Test",
                "moyen_deplacement": "véhicule thermique/électrique",
                "sport": None,
            }
        ]
    )
