"""The 12-month window stays on date_reference, and each published rate is kept."""

import json
from datetime import date, datetime

import pandas as pd
import pytest

import config
from src.activities import generer_activites
from src.db import connect, horodatage, init_db
from src.eligibility import bornes_historique, enregistrer_eligibilite, preparer_eligibilite

HORLOGE_PLUS_TARD = datetime(2027, 6, 1, 9, 0, 0)


def test_bornes_ne_suivent_pas_l_horloge():
    debut, fin = bornes_historique(config.load_parameters())
    assert debut == datetime(2025, 12, 13, 0, 0, 0)
    assert fin == datetime(2026, 12, 13, 23, 59, 59)


def test_une_seance_hors_fenetre_n_est_pas_comptee(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "warehouse.db")
    conn = connect()
    init_db(conn)
    _employe(conn)
    _seance(conn, 1, "2025-12-12 18:00:00")
    _seance(conn, 2, "2025-12-13 10:00:00")
    _seance(conn, 3, "2026-12-14 08:00:00")
    conn.commit()

    lignes, moment = preparer_eligibilite(conn, config.load_parameters(), HORLOGE_PLUS_TARD)
    conn.close()

    assert moment == horodatage(HORLOGE_PLUS_TARD)
    assert lignes[0]["nb_activites"] == 1


def test_les_nouvelles_seances_restent_dans_la_fenetre():
    params = config.load_parameters()
    seances = generer_activites(_sportif(), params, HORLOGE_PLUS_TARD)
    debut, fin = bornes_historique(params)

    assert not seances.empty
    assert seances["date_debut"].min() >= debut
    assert seances["date_fin"].max() <= fin
    assert set(seances["cree_le"]) == {HORLOGE_PLUS_TARD}


def test_l_historique_garde_les_deux_taux(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "warehouse.db")
    params = config.load_parameters()
    conn = connect()
    init_db(conn)
    conn.execute(
        "INSERT INTO runs (run_id, date_debut, statut) VALUES ('run-5', '2026-12-13 10:00:00', 'SUCCESS')"
    )
    conn.execute(
        "INSERT INTO runs (run_id, date_debut, statut) VALUES ('run-7', '2026-12-13 11:00:00', 'SUCCESS')"
    )
    conn.commit()

    enregistrer_eligibilite(conn, {**params, "taux_prime": 0.05}, [_ligne(0.05, 2000.0)], "2026-12-13 10:00:00", "run-5")
    enregistrer_eligibilite(conn, {**params, "taux_prime": 0.07}, [_ligne(0.07, 2800.0)], "2026-12-13 11:00:00", "run-7")

    actuel = conn.execute("SELECT taux_prime, montant_prime FROM eligibilite").fetchone()
    historique = conn.execute(
        """
        SELECT run_id, taux_prime, montant_prime, date_reference
        FROM eligibilite_historique
        ORDER BY run_id
        """
    ).fetchall()
    conn.close()

    assert actuel["taux_prime"] == 0.07
    assert actuel["montant_prime"] == 2800.0
    assert [(row["run_id"], row["taux_prime"], row["montant_prime"]) for row in historique] == [
        ("run-5", 0.05, 2000.0),
        ("run-7", 0.07, 2800.0),
    ]
    assert {row["date_reference"] for row in historique} == {"2026-12-13"}


def test_date_reference_invalide(tmp_path, monkeypatch):
    source = json.loads(config.PARAMETERS_PATH.read_text(encoding="utf-8"))
    source["date_reference"] = "13/12/2026"
    chemin = tmp_path / "parametres.json"
    chemin.write_text(json.dumps(source), encoding="utf-8")
    monkeypatch.setattr(config, "PARAMETERS_PATH", chemin)

    with pytest.raises(ValueError, match="date_reference"):
        config.load_parameters()


def _employe(conn) -> None:
    conn.execute(
        """
        INSERT INTO employes (
            id_salarie, nom, prenom, salaire_brut, adresse_domicile, moyen_deplacement
        ) VALUES (1, 'Test', 'Ada', 40000, '1 rue du Test', 'véhicule thermique/électrique')
        """
    )


def _seance(conn, identifiant: int, debut: str) -> None:
    conn.execute(
        """
        INSERT INTO activites (
            id, id_salarie, date_debut, date_fin, type_activite, message_slack, cree_le
        ) VALUES (?, 1, ?, ?, 'Runing', 'message', '2026-10-19 00:00:00')
        """,
        (identifiant, debut, debut),
    )


def _sportif() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "id_salarie": 1,
                "nom": "Test",
                "prenom": "Ada",
                "date_embauche": date(2018, 1, 1),
                "sport": "Runing",
            }
        ]
    )


def _ligne(taux: float, montant: float) -> dict:
    return {
        "id_salarie": 1,
        "eligible_prime": 1,
        "motif_prime": "trajet sportif confirmé",
        "montant_prime": montant,
        "nb_activites": 15,
        "eligible_bien_etre": 1,
        "jours_bien_etre": 5,
        "cout_jours_bien_etre": 100.0,
        "cout_total": montant + 100.0,
        "taux_prime": taux,
        "seuil_activites": 15,
        "calcule_le": "2026-12-13 10:00:00",
    }
