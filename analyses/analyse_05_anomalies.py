
from pathlib import Path

import matplotlib.pyplot as plt
from pymongo import MongoClient

MONGO_URI = "mongodb://127.0.0.1:27018/"
TURBINES = ["T101", "T102", "T103"]
COULEURS = {"T101": "#2563eb", "T102": "#f97316", "T103": "#16a34a"}

OUTPUT_DIR = Path(__file__).resolve().parent / "graphiques"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def analyser_anomalies(collection):
    pipeline = [
        {
            "$match": {
                "turbine_id": {"$in": TURBINES},
                "row_id": {"$ne": 99999}
            }
        },
        {
            "$set": {
                "a1": {
                    "$in": [{"$type": "$wind_speed"}, ["missing", "null"]]
                },
                "a2": {
                    "$in": [{"$type": "$power"}, ["missing", "null"]]
                },
                "a3": {
                    "$and": [
                        {"$isNumber": "$power"},
                        {"$lt": ["$power", 0]}
                    ]
                }
            }
        },
        {
            "$set": {
                "a4": {
                    "$and": ["$a2", {"$eq": ["$energy_export", 0]}]
                }
            }
        },
        {
            "$group": {
                "_id": "$turbine_id",
                "total_mesures": {"$sum": 1},
                "vitesse_manquante": {
                    "$sum": {"$cond": ["$a1", 1, 0]}
                },
                "puissance_manquante": {
                    "$sum": {"$cond": ["$a2", 1, 0]}
                },
                "puissance_negative": {
                    "$sum": {"$cond": ["$a3", 1, 0]}
                },
                "energie_zero_puissance_inconnue": {
                    "$sum": {"$cond": ["$a4", 1, 0]}
                },
                "mesures_a_examiner": {
                    "$sum": {
                        "$cond": [
                            {"$or": ["$a1", "$a2", "$a3", "$a4"]},
                            1,
                            0
                        ]
                    }
                }
            }
        },
        {"$sort": {"_id": 1}}
    ]

    resultats = list(collection.aggregate(pipeline))

    if not resultats:
        print("Aucune mesure disponible.")
        return

    print("\n===== ANALYSE 04 : DETECTION DES ANOMALIES =====")

    for r in resultats:
        r["taux"] = 100 * r["mesures_a_examiner"] / r["total_mesures"]

        print(f"\nEolienne : {r['_id']}")
        print(f"Nombre de mesures : {r['total_mesures']}")
        print(f"Vitesse manquante : {r['vitesse_manquante']}")
        print(f"Puissance manquante : {r['puissance_manquante']}")
        print(f"Puissance negative : {r['puissance_negative']}")
        print(
            "Energie zero avec puissance inconnue : "
            f"{r['energie_zero_puissance_inconnue']}"
        )
        print(f"Mesures distinctes a examiner : {r['mesures_a_examiner']}")
        print(f"Taux : {r['taux']:.2f} %")

    total = sum(r["total_mesures"] for r in resultats)
    a_examiner = sum(r["mesures_a_examiner"] for r in resultats)

    print(f"\nTOTAL : {a_examiner}/{total} mesures a examiner")
    print(f"Taux global : {100 * a_examiner / total:.2f} %")

    noms = [r["_id"] for r in resultats]
    taux = [r["taux"] for r in resultats]

    fig, ax = plt.subplots(figsize=(9, 5))
    barres = ax.bar(
        noms, taux,
        color=[COULEURS[nom] for nom in noms],
        width=0.55
    )

    ax.bar_label(barres, fmt="%.2f %%", padding=5)
    ax.set_title("Proportion de mesures à examiner par éolienne")
    ax.set_ylabel("Mesures à examiner (%)")
    ax.set_ylim(0, max(1, max(taux) * 1.2))
    ax.grid(axis="y", alpha=0.2)
    ax.set_axisbelow(True)

    fig.tight_layout()
    chemin = OUTPUT_DIR / "taux_anomalies.png"
    fig.savefig(chemin, dpi=200, bbox_inches="tight")
    plt.close(fig)

    print(f"Graphique enregistre : {chemin}")


def main():
    with MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000) as client:
        client.admin.command("ping")
        print("Connexion MongoDB OK !")
        analyser_anomalies(client["eolien_db"]["measurements"])


if __name__ == "__main__":
    main()
