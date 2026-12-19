"""A stored route is reused, then judged again when the ceiling changes."""

import sqlite3

import pandas as pd

from src.db import init_db
from src.distances import calculer_trajets

BUREAU = "1362 Av. des Platanes, 34970 Lattes"
DOMICILE = "1 rue du Test, 34000 Montpellier"
PARAMS = {
    "adresse_entreprise": BUREAU,
    "distance_max_marche_km": 15,
    "distance_max_velo_km": 25,
    "score_geocodage_min": 0.5,
}


def test_cache_puis_plafond_puis_nouveau_bureau(monkeypatch):
    appels = _bloquer_la_carte(monkeypatch)  # here i only replace the two functions
    conn = _base()
    employes = _employe()

    calculer_trajets(conn, employes, dict(PARAMS))
    assert appels["distance"] == 1  # check if it called the replacement function
    assert _ligne(conn)["distance_km"] == 18.6  # The number 18.6 was chosen on purpose, between 18 and 25.
    assert _ligne(conn)["est_anomalie"] == 0

    calcules, deja = calculer_trajets(conn, employes, dict(PARAMS))
    assert (calcules, deja) == (0, 1)
    assert appels["distance"] == 1 # # this confirm that the distance function were not called again

    params = dict(PARAMS)
    params["distance_max_velo_km"] = 18
    calcules, deja = calculer_trajets(conn, employes, params)
    assert (calcules, deja) == (0, 1)
    assert appels["distance"] == 1
    assert _ligne(conn)["est_anomalie"] == 1

    params["adresse_entreprise"] = "10 avenue nouvelle, 34000 Montpellier"
    calcules, deja = calculer_trajets(conn, employes, params)
    assert (calcules, deja) == (1, 0)
    assert appels["distance"] == 2


def _bloquer_la_carte(monkeypatch) -> dict:
    appels = {"distance": 0}  # Its purpose is to count how many times the distance function is called. This helps us verify that the cache is working.

    def geocoder(_adresse, _params):
        return {"latitude": 43.57, "longitude": 3.90}

    def distance(_adresse, _bureau, _profil, _params):
        appels["distance"] += 1
        return {
            "latitude": 43.6,
            "longitude": 3.87,
            "adresse_trouvee": DOMICILE,
            "score_geocodage": 0.9,
            "distance_km": 18.6,
            "duree_min": 40,
            "mode_itineraire": "bicycling",
            "source_calcul": "openstreetmap",
        }

    monkeypatch.setattr("src.distances._geocoder_bureau", geocoder)
    monkeypatch.setattr("src.distances._distance", distance)
    return appels


def _employe() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "id_salarie": 1,
                "adresse_domicile": DOMICILE,
                "moyen_deplacement": "Vélo/Trottinette/Autres",
            }
        ]
    )


def _base() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")  # This creates a temporary SQLite database directly in RAM.
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def _ligne(conn: sqlite3.Connection):
    return conn.execute("SELECT * FROM trajets WHERE id_salarie = 1").fetchone()
