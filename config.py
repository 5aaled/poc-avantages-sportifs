
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
OUTPUT_DIR = DATA_DIR / "output"
OUTBOX_DIR = DATA_DIR / "slack_outbox"
DB_PATH = DATA_DIR / "warehouse.db"
PARAMETERS_PATH = ROOT / "parametres.json"

RH_FILE = RAW_DIR / "Données+RH.xlsx"
SPORT_FILE = RAW_DIR / "Données+Sportive.xlsx"

REQUIRED_PARAMETERS = (
    "taux_prime",
    "seuil_activites",
    "jours_bien_etre",
    "distance_max_marche_km",
    "distance_max_velo_km",
    "jours_ouvrables_an",
    "score_geocodage_min",
    "adresse_entreprise",
    "seed_activites",
    "mois_historique",
    "date_reference",
    "http_timeout_secondes",
    "http_tentatives",
    "http_pause_reseau_secondes",
    "http_pause_429_secondes",
    "http_pause_serveur_secondes",
    "url_geocodage",
    "urls_itineraire",
)

PROFILS_ITINERAIRE = ("walking", "bicycling", "driving", "transit")


def load_parameters() -> dict:
    if not PARAMETERS_PATH.exists():
        raise FileNotFoundError(f"Fichier de paramètres introuvable: {PARAMETERS_PATH}")
    params = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
    missing = [key for key in REQUIRED_PARAMETERS if key not in params]
    if missing:
        raise ValueError(
            f"Paramètres manquants dans {PARAMETERS_PATH.name}: {', '.join(missing)}"
        )
    urls = params["urls_itineraire"]
    profils_manquants = [profil for profil in PROFILS_ITINERAIRE if profil not in urls]
    if profils_manquants:
        raise ValueError(
            f"Profils d'itinéraire manquants dans {PARAMETERS_PATH.name}: {', '.join(profils_manquants)}"
        )
    _verifier_date_reference(params["date_reference"])
    return params


def _verifier_date_reference(valeur) -> None:
    if not isinstance(valeur, str) or len(valeur) != 10:
        raise ValueError(
            f"date_reference invalide dans {PARAMETERS_PATH.name}: format attendu AAAA-MM-JJ"
        )
    try:
        datetime.strptime(valeur, "%Y-%m-%d")
    except ValueError:
        raise ValueError(
            f"date_reference invalide dans {PARAMETERS_PATH.name}: format attendu AAAA-MM-JJ"
        ) from None
