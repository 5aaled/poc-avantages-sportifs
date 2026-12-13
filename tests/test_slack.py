"""A session is posted once. The next call posts nothing."""

import config
from src.db import connect, init_db
from src.slack import poster_nouvelles_seances


def test_une_seance_n_est_postee_qu_une_fois(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "warehouse.db")
    envoyes = []
    monkeypatch.setattr(
        "src.slack.envoyer_slack",
        lambda message, id_salarie=None: envoyes.append(message) or "simule",
    )
    conn = connect()
    init_db(conn)
    _seance(conn, 1, "première séance")
    conn.commit()

    assert poster_nouvelles_seances(conn, "run-1") == 1
    assert poster_nouvelles_seances(conn, "run-2") == 0

    _seance(conn, 2, "séance nouvelle")
    conn.commit()
    assert poster_nouvelles_seances(conn, "run-2") == 1
    conn.close()

    assert envoyes == ["première séance", "séance nouvelle"]


def _seance(conn, identifiant: int, message: str) -> None:
    conn.execute(
        """
        INSERT INTO activites (
            id, id_salarie, date_debut, date_fin, type_activite, message_slack, cree_le
        ) VALUES (?, 1, '2026-06-01 18:00:00', '2026-06-01 19:00:00', 'Runing', ?, '2026-06-01 19:00:00')
        """,
        (identifiant, message),
    )
