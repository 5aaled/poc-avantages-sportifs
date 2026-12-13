"""The pipeline stops before the amounts when a source check fails."""

import pandas as pd

import config
from src.db import connect, init_db
from src.pipeline import executer

MONTANT_DEJA_CALCULE = 1234.0


def test_echec_des_sources_arrete_avant_les_montants(tmp_path, monkeypatch):

    # Temporarily changes the database path to use an isolated test database instead of the real one.
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "warehouse.db")
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "output")
    monkeypatch.setattr(config, "OUTBOX_DIR", tmp_path / "outbox")
    monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
    _preparer_eligibilite_existante()

    appels = {"enregistrer": 0, "exporter": 0}

    def enregistrer_interdit(*args, **kwargs):
        appels["enregistrer"] += 1
        raise AssertionError("enregistrer_eligibilite ne doit pas être appelé")

    def exporter_interdit(*args, **kwargs):
        appels["exporter"] += 1
        raise AssertionError("exporter ne doit pas être appelé")

    monkeypatch.setattr("src.pipeline.charger_sources", _salarie_salaire_negatif)
    monkeypatch.setattr("src.pipeline.calculer_trajets", lambda *args, **kwargs: (0, 0))
    monkeypatch.setattr("src.pipeline.enregistrer_eligibilite", enregistrer_interdit)
    monkeypatch.setattr("src.pipeline.exporter", exporter_interdit)

    code = executer()

    assert code == 1
    assert appels == {"enregistrer": 0, "exporter": 0}
    assert _montant_conserve() == MONTANT_DEJA_CALCULE
    assert _nb_historique() == 0
    assert _run_arrete() == ("FAILED", "NOT_EXECUTED")
    assert (tmp_path / "output" / "runs.csv").exists()
    assert not (tmp_path / "output" / "eligibilite.csv").exists()
    assert "contrôle des sources en échec" in _derniere_alerte(tmp_path)


def test_montants_incoherents_ne_remplacent_pas_eligibilite(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "warehouse.db")
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "output")
    monkeypatch.setattr(config, "OUTBOX_DIR", tmp_path / "outbox")
    monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
    _preparer_eligibilite_existante()

    appels = {"enregistrer": 0, "exporter": 0}

    def enregistrer_interdit(*args, **kwargs):
        appels["enregistrer"] += 1
        raise AssertionError("enregistrer_eligibilite ne doit pas être appelé")

    def exporter_interdit(*args, **kwargs):
        appels["exporter"] += 1
        raise AssertionError("exporter ne doit pas être appelé")

    monkeypatch.setattr("src.pipeline.charger_sources", _salarie_valide)
    monkeypatch.setattr("src.pipeline.calculer_trajets", lambda *args, **kwargs: (0, 0))
    monkeypatch.setattr("src.pipeline.preparer_eligibilite", lambda *args, **kwargs: (_montants_faux(), "2026-12-06 00:00:00"))
    monkeypatch.setattr("src.pipeline.enregistrer_eligibilite", enregistrer_interdit)
    monkeypatch.setattr("src.pipeline.exporter", exporter_interdit)

    code = executer()

    assert code == 1
    assert appels == {"enregistrer": 0, "exporter": 0}
    assert _montant_conserve() == MONTANT_DEJA_CALCULE
    assert _nb_historique() == 0
    assert _run_arrete() == ("FAILED", "FAILED")
    assert (tmp_path / "output" / "runs.csv").exists()
    assert not (tmp_path / "output" / "eligibilite.csv").exists()
    assert "contrôle des montants en échec" in _derniere_alerte(tmp_path)


def _derniere_alerte(tmp_path) -> str:
    return (tmp_path / "outbox" / "messages.jsonl").read_text(encoding="utf-8")


def _preparer_eligibilite_existante() -> None:
    conn = connect()
    init_db(conn)
    conn.execute(
        """
        INSERT INTO eligibilite (
            id_salarie, eligible_prime, motif_prime, montant_prime, nb_activites,
            eligible_bien_etre, jours_bien_etre, cout_jours_bien_etre, cout_total,
            taux_prime, seuil_activites, calcule_le
        ) VALUES (1, 1, 'calcul précédent', ?, 15, 1, 5, 100, 1334, 0.05, 15, '2026-01-01 00:00:00')
        """,
        (MONTANT_DEJA_CALCULE,),
    )
    conn.execute(
        """
        INSERT INTO runs (run_id, date_debut, date_fin, statut, duree_secondes)
        VALUES ('ancien', '2026-01-01 00:00:00', '2026-01-01 00:00:02', 'SUCCESS', 2)
        """
    )
    conn.commit()
    conn.close()

# checks that the failed pipeline execution is correctly recorded in the database, that the previous successful execution remains intact, and that the indicators step was never executed.
def _run_arrete() -> tuple[str, str]:
    conn = connect()
    runs = conn.execute("SELECT run_id, statut FROM runs ORDER BY date_debut").fetchall()  # It will return a list of sqlite3.Row objects
    assert [row["run_id"] for row in runs] == ["ancien", runs[1]["run_id"]]
    assert runs[0]["statut"] == "SUCCESS"
    etape = conn.execute(
        """
        SELECT statut FROM run_steps
        WHERE run_id = ? AND etape = 'indicateurs'
        """,
        (runs[1]["run_id"],),
    ).fetchone()
    conn.close()
    return runs[1]["statut"], etape["statut"]


def _nb_historique() -> int:
    conn = connect()
    nombre = conn.execute("SELECT COUNT(*) FROM eligibilite_historique").fetchone()[0]
    conn.close()
    return nombre


def _montant_conserve() -> float:
    conn = connect()
    montant = conn.execute("SELECT montant_prime FROM eligibilite WHERE id_salarie = 1").fetchone()[0]
    conn.close()
    return montant


def _salarie_salaire_negatif() -> pd.DataFrame:
    return _salarie(-1)


def _salarie_valide() -> pd.DataFrame:
    return _salarie(40000)


def _salarie(salaire: float) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "id_salarie": 1,
                "nom": "Test",
                "prenom": "Ada",
                "date_naissance": "1990-01-01",
                "bu": "Siège",
                "date_embauche": "2018-01-01",
                "salaire_brut": salaire,
                "type_contrat": "CDI",
                "jours_cp": 25,
                "adresse_domicile": "1 rue du Test",
                "moyen_deplacement": "véhicule thermique/électrique",
                "sport": None,
            }
        ]
    )


def _montants_faux() -> list[dict]:
    return [
        {
            "id_salarie": 1,
            "eligible_prime": 1,
            "motif_prime": "montant forcé",
            "montant_prime": 1.0,
            "nb_activites": 0,
            "eligible_bien_etre": 0,
            "jours_bien_etre": 0,
            "cout_jours_bien_etre": 0.0,
            "cout_total": 1.0,
            "taux_prime": 0.05,
            "seuil_activites": 15,
            "calcule_le": "2026-12-06 00:00:00",
        }
    ]
