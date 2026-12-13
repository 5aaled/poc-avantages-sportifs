"""Print the current decision and the last recorded runs."""

from __future__ import annotations

import config
from src.db import connect, init_db
from src.eligibility import bornes_historique


def afficher() -> None:
    _afficher_periode()
    conn = connect()
    init_db(conn)
    effectif = conn.execute("SELECT COUNT(*) FROM employes").fetchone()[0]
    if effectif == 0:
        print("Aucun salarié en base. Lancez: python -m src.pipeline")
    else:
        _afficher_decision(conn)

    _afficher_runs(conn)
    conn.close()


def _afficher_periode() -> None:
    debut, fin = bornes_historique(config.load_parameters())
    print(f"Période figée du {debut.date().isoformat()} au {fin.date().isoformat()}.")


def _afficher_decision(conn) -> None:
    ligne = conn.execute(
        """
        SELECT
            COUNT(*) AS nb_salaries,
            COALESCE(SUM(eligible_prime), 0) AS nb_eligible_prime,
            COALESCE(SUM(eligible_bien_etre), 0) AS nb_eligible_bien_etre,
            COALESCE(SUM(montant_prime), 0) AS cout_primes,
            COALESCE(SUM(cout_jours_bien_etre), 0) AS cout_jours_bien_etre,
            COALESCE(SUM(cout_total), 0) AS cout_total,
            MAX(taux_prime) AS taux_prime,
            MAX(calcule_le) AS calcule_le
        FROM eligibilite
        """
    ).fetchone()
    anomalies = conn.execute("SELECT COUNT(*) FROM trajets WHERE est_anomalie = 1").fetchone()[0]
    activites = conn.execute("SELECT COUNT(*) FROM activites").fetchone()[0]
    print(f"Décision en cours, calculée le {ligne['calcule_le']}")
    print(f"  salariés                  {ligne['nb_salaries']}")
    print(f"  éligibles à la prime      {ligne['nb_eligible_prime']}")
    print(f"  éligibles bien-être       {ligne['nb_eligible_bien_etre']}")
    print(f"  anomalies de trajet       {anomalies}")
    print(f"  activités                 {activites}")
    print(f"  taux                      {float(ligne['taux_prime']):.0%}")
    print(f"  coût des primes           {ligne['cout_primes']:,.2f} €".replace(",", " "))
    print(f"  coût des jours bien-être  {ligne['cout_jours_bien_etre']:,.2f} €".replace(",", " "))
    print(f"  coût total                {ligne['cout_total']:,.2f} €".replace(",", " "))


def _afficher_runs(conn) -> None:
    runs = conn.execute(
        """
        SELECT run_id, statut, date_debut, duree_secondes, message_erreur
        FROM runs
        ORDER BY date_debut DESC
        LIMIT 5
        """
    ).fetchall()
    if not runs:
        print("Aucun historique d'exécution.")
        return
    print("Exécutions")
    for run in runs:
        duree = "-" if run["duree_secondes"] is None else f"{run['duree_secondes']:.1f} s"
        print(f"  {run['run_id']}  {run['statut']}  {run['date_debut']}  {duree}")
    dernier = runs[0]["run_id"]
    print(f"Étapes de {dernier}")
    etapes = conn.execute(
        """
        SELECT etape, statut, duree_secondes, lignes_lues, lignes_ecrites, message
        FROM run_steps
        WHERE run_id = ?
        ORDER BY id
        """,
        (dernier,),
    )
    for etape in etapes:
        duree = "-" if etape["duree_secondes"] is None else f"{etape['duree_secondes']:.1f} s"
        suffixe = f" — {etape['message']}" if etape["message"] else ""
        print(f"  {etape['etape']}  {etape['statut']}  {duree}{suffixe}")


def main() -> None:
    afficher()


if __name__ == "__main__":
    main()
