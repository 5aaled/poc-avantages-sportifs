"""A rate limit waits. A body that is not JSON is reported as its own failure."""

import config
from src.http_client import get_json


def test_limite_de_debit_attend_plus_longtemps(monkeypatch):
    pauses = []
    monkeypatch.setattr("src.http_client.time.sleep", lambda duree: pauses.append(duree))
    reponses = [_reponse(429, {}), _reponse(200, {"ok": 1})]
    monkeypatch.setattr("src.http_client.requests.get", lambda *args, **kwargs: reponses.pop(0))

    assert get_json("https://exemple.test/route") == {"ok": 1}
    assert pauses == [float(config.load_parameters()["http_pause_429_secondes"])]


def test_reponse_qui_nest_pas_du_json(monkeypatch):
    monkeypatch.setattr("src.http_client.time.sleep", lambda duree: None)
    monkeypatch.setattr("src.http_client.requests.get", lambda *args, **kwargs: _reponse(200, None))

    try:
        get_json("https://exemple.test/route")
    except RuntimeError as exc:
        assert "pas du JSON" in str(exc)
    else:
        raise AssertionError("une réponse qui n'est pas du JSON doit échouer")


class _reponse:
    def __init__(self, status_code: int, body):
        self.status_code = status_code
        self._body = body

    def json(self):
        if self._body is None:
            raise ValueError("Expecting value")
        return self._body
