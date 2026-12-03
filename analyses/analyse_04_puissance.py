
from pathlib import Path

import matplotlib.pyplot as plt
from pymongo import MongoClient

MONGO_URI = "mongodb://127.0.0.1:27018/"
TURBINES = ["T101", "T102", "T103"]
COULEURS = ["#2563eb", "#f97316", "#16a34a"]

OUTPUT_DIR = Path(__file__).resolve().parent / "graphiques"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def analyser_energie(collection):
    pipeline = [
        {
            "$match": {
                "turbine_id": {"$in": TURBINES},
                "row_id": {"$ne": 99999},
                "energy_export": {"$type": "number", "$gte": 0}
            }
        },
        {
            "$group": {
                "_id": "$turbine_id",
                "nombre_mesures": {"$sum": 1},
                "energie_totale_kwh": {"$sum": "$energy_export"},
                "energie_moyenne_kwh": {"$avg": "$energy_export"},
                "energie_max_kwh": {"$max": "$energy_export"}
            }
        },
        {"$sort": {"_id": 1}}
    ]

    resultats = list(collection.aggregate(pipeline))

    if not resultats:
        print("Aucune mesure valide disponible.")
        return

    print("\n===== ANALYSE 03 : ENERGIE EXPORTEE =====")

    for r in resultats:
        print(f"\nEolienne : {r['_id']}")
        print(f"Nombre de mesures : {r['nombre_mesures']}")
        print(f"Energie totale : {r['energie_totale_kwh']:.2f} kWh")
        print(f"Energie moyenne : {r['energie_moyenne_kwh']:.2f} kWh/mesure")
        print(f"Energie maximale : {r['energie_max_kwh']:.2f} kWh")

    total = sum(r["energie_totale_kwh"] for r in resultats)
    print(f"\nTotal des mesures retenues : {total:.2f} kWh")

    noms = [r["_id"] for r in resultats]
    couleurs = [COULEURS[TURBINES.index(nom)] for nom in noms]

    graphiques = [
        (
            "energie_totale_kwh",
            "Énergie exportée — total des mesures retenues",
            "Énergie (kWh)",
            "energie_totale.png"
        ),
        (
            "energie_moyenne_kwh",
            "Énergie exportée moyenne par mesure",
            "Énergie (kWh/mesure)",
            "energie_moyenne.png"
        )
    ]

    for champ, titre, unite, fichier in graphiques:
        valeurs = [r[champ] for r in resultats]
        fig, ax = plt.subplots(figsize=(9, 5))

        barres = ax.bar(noms, valeurs, color=couleurs, width=0.55)
        ax.bar_label(barres, fmt="%.2f", padding=5)
        ax.set_title(titre, fontweight="bold", pad=15)
        ax.set_ylabel(unite)
        ax.set_ylim(0, max(valeurs) * 1.18 if max(valeurs) > 0 else 1)
        ax.grid(axis="y", alpha=0.2)
        ax.set_axisbelow(True)

        fig.tight_layout()
        chemin = OUTPUT_DIR / fichier
        fig.savefig(chemin, dpi=200, bbox_inches="tight")
        plt.close(fig)
        print(f"Graphique enregistré : {chemin}")


def main():
    with MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000) as client:
        client.admin.command("ping")
        print("Connexion MongoDB OK !")
        analyser_energie(client["eolien_db"]["measurements"])


if __name__ == "__main__":
    main()
