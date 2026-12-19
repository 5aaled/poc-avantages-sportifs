

from __future__ import annotations

import re
import time

import requests

import config

USER_AGENT = "SportDataSolutionPOC/1.0 (educational data pipeline)"


def url_sans_secret(url: str) -> str:
    return re.sub(r"key=[^&]+", "key=***", url)


def construire_url(base: str, params: dict) -> str:
    return requests.Request("GET", base, params=params).prepare().url


def get_json(url: str) -> dict:
    """Call a URL and return JSON. A 429 and a 500 wait longer than a network error."""
    regles = config.load_parameters()
    timeout = float(regles["http_timeout_secondes"])
    tentatives = int(regles["http_tentatives"])
    motif = "erreur réseau"
    for essai in range(tentatives):
        try:
            response = requests.get(
                url,
                timeout=timeout,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            )
        except requests.RequestException:
            motif = "erreur réseau"
            _attendre(essai, tentatives, float(regles["http_pause_reseau_secondes"]))
            continue

        code = response.status_code
        if code == 429:   # Too Many Requests
            motif = "limite de débit"
            _attendre(essai, tentatives, float(regles["http_pause_429_secondes"]))
            continue
        if code >= 500:
            motif = "erreur serveur"
            _attendre(essai, tentatives, float(regles["http_pause_serveur_secondes"]))
            continue
        if code >= 400: # Repeating the exact same request probably won't solve the problem.
            raise RuntimeError(f"Réponse inattendue (HTTP {code}): {url_sans_secret(url)}")
        try:
            return response.json()  # converts this JSON into a Python dictionary:
        except ValueError:
            motif = "réponse qui n'est pas du JSON"
            _attendre(essai, tentatives, float(regles["http_pause_reseau_secondes"]))
    raise RuntimeError(f"Appel impossible ({motif}): {url_sans_secret(url)}")


def _attendre(essai: int, tentatives: int, pause: float) -> None:
    """Wait before the next try. The last failure does not pause."""
    if essai + 1 >= tentatives:
        return
    time.sleep(pause * (essai + 1))


def post_json(url: str, payload: dict, timeout: int = 15) -> tuple[int, str]:
    response = requests.post(
        url,
        json=payload,
        timeout=timeout,
        headers={"User-Agent": USER_AGENT},
    )
    return response.status_code, response.text
