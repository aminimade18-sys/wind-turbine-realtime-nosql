

from pathlib import Path
from statistics import mean

import matplotlib.pyplot as plt
from pymongo import MongoClient


# ============================================================
# CONFIGURATION
# ============================================================

MONGO_URI = "mongodb://127.0.0.1:27018/"
DATABASE = "eolien_db"
COLLECTION = "measurements"

TURBINES = ["T101", "T102", "T103"]

COULEURS = {
    "T101": "#2563eb",
    "T102": "#f97316",
    "T103": "#16a34a"
}

OUTPUT_DIR = Path(__file__).resolve().parent / "graphiques"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================
# ANALYSE VITESSE / PUISSANCE
# ============================================================

def analyser_puissance(collection):

    print("\n===== ANALYSE 02 : VITESSE / PUISSANCE =====")

    fig, ax = plt.subplots(figsize=(11, 6))
    graphique_rempli = False

    try:
        for turbine in TURBINES:

            # Sélection des mesures :
            # - vitesse strictement positive pour éviter une division par zéro
            # - puissance positive ou nulle
            documents = list(collection.find(
                {
                    "turbine_id": turbine,
                    "wind_speed": {
                        "$type": "number",
                        "$gt": 0
                    },
                    "power": {
                        "$type": "number",
                        "$gte": 0
                    }
                },
                {
                    "_id": 0,
                    "wind_speed": 1,
                    "power": 1
                }
            ))

            if not documents:
                print(f"\nEolienne : {turbine}")
                print("Aucune mesure valide disponible.")
                continue

            vitesses = [
                document["wind_speed"]
                for document in documents
            ]

            puissances = [
                document["power"]
                for document in documents
            ]

            # CORRECTION : puissance divisée par vitesse
            rapports = [
                puissance / vitesse
                for vitesse, puissance in zip(vitesses, puissances)
            ]

            # Calcul des statistiques
            vitesse_moyenne = mean(vitesses)
            puissance_moyenne = mean(puissances)
            rapport_moyen = mean(rapports)

            # Affichage des résultats
            print(f"\nEolienne : {turbine}")
            print(f"Nombre de mesures : {len(documents)}")
            print(f"Vitesse moyenne : {vitesse_moyenne:.2f} m/s")
            print(f"Puissance moyenne : {puissance_moyenne:.2f}")
            print(f"Rapport moyen P/V : {rapport_moyen:.4f}")

            # Graphique : relation vitesse / puissance
            ax.scatter(
                vitesses,
                puissances,
                label=turbine,
                color=COULEURS[turbine],
                alpha=0.55,
                s=28
            )

            graphique_rempli = True

        if not graphique_rempli:
            print("\nAucune donnée à représenter.")
            return

        # Personnalisation du graphique
        ax.set_title(
            "Relation entre vitesse du vent et puissance",
            fontsize=15,
            fontweight="bold",
            pad=15
        )

        ax.set_xlabel("Vitesse du vent (m/s)", fontsize=11)
        ax.set_ylabel("Puissance (unité du dataset)", fontsize=11)

        ax.legend(title="Éoliennes")
        ax.grid(True, alpha=0.2)
        ax.set_axisbelow(True)

        fig.tight_layout()

        # Enregistrement
        chemin = OUTPUT_DIR / "relation_vent_puissance.png"

        fig.savefig(
            chemin,
            dpi=200,
            bbox_inches="tight"
        )

        print(f"\nGraphique enregistré : {chemin}")

        plt.show()

    finally:
        plt.close(fig)


# ============================================================
# PROGRAMME PRINCIPAL
# ============================================================

def main():

    client = MongoClient(
        MONGO_URI,
        serverSelectionTimeoutMS=5000
    )

    try:
        client.admin.command("ping")
        print("Connexion MongoDB OK !")

        collection = client[DATABASE][COLLECTION]

        analyser_puissance(collection)

    finally:
        client.close()


if __name__ == "__main__":
    main()
