"""The pipeline stops before the amounts when a source check fails."""

import pandas as pd

import config
from src.db import connect, init_db
from src.pipeline import executer

MONTANT_DEJA_CALCULE = 1234.0


def test_echec_des_sources_arrete_avant_les_montants(tmp_path, monkeypatch):

    # Temporarily changes the database path to use an isolated test database instead of the real one.
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "warehouse.db")
    _preparer_eligibilite_existante()

    appels = {"recalculer": 0, "exporter": 0}

    def recalculer_interdit(*args, **kwargs):
        appels["recalculer"] += 1
        raise AssertionError("recalculer ne doit pas être appelé")

    def exporter_interdit(*args, **kwargs):
        appels["exporter"] += 1
        raise AssertionError("exporter ne doit pas être appelé")

    monkeypatch.setattr("src.pipeline.charger_sources", _salarie_salaire_negatif)
    monkeypatch.setattr("src.pipeline.calculer_trajets", lambda *args, **kwargs: (0, 0))
    monkeypatch.setattr("src.pipeline.recalculer", recalculer_interdit)
    monkeypatch.setattr("src.pipeline.exporter", exporter_interdit)

    code = executer()

    assert code == 1
    assert appels == {"recalculer": 0, "exporter": 0}
    assert _montant_conserve() == MONTANT_DEJA_CALCULE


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
    conn.commit()
    conn.close()


def _montant_conserve() -> float:
    conn = connect()
    montant = conn.execute("SELECT montant_prime FROM eligibilite WHERE id_salarie = 1").fetchone()[0]
    conn.close()
    return montant


def _salarie_salaire_negatif() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "id_salarie": 1,
                "nom": "Test",
                "prenom": "Ada",
                "date_naissance": "1990-01-01",
                "bu": "Siège",
                "date_embauche": "2018-01-01",
                "salaire_brut": -1,
                "type_contrat": "CDI",
                "jours_cp": 25,
                "adresse_domicile": "1 rue du Test",
                "moyen_deplacement": "véhicule thermique/électrique",
                "sport": None,
            }
        ]
    )
