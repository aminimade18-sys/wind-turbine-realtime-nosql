
from datetime import datetime, timedelta, timezone

from pymongo import MongoClient, DESCENDING

MONGO_URI = "mongodb://127.0.0.1:27018/"
TURBINES = ["T101", "T102", "T103"]


def lire_activite(collection):
    maintenant = datetime.now(timezone.utc)
    debut = maintenant - timedelta(seconds=60)
    resultats = []

    for turbine in TURBINES:
        filtre = {
            "turbine_id": turbine,
            "row_id": {"$ne": 99999},
            "received_at": {"$type": "date", "$lte": maintenant}
        }

        derniere = collection.find_one(
            filtre,
            {"_id": 0, "received_at": 1, "wind_speed": 1, "power": 1},
            sort=[("received_at", DESCENDING)]
        )

        fenetre = {
            **filtre,
            "received_at": {"$gte": debut, "$lte": maintenant}
        }

        statistiques = list(collection.aggregate([
            {"$match": fenetre},
            {
                "$group": {
                    "_id": None,
                    "messages": {"$sum": 1},
                    "a_examiner": {
                        "$sum": {
                            "$cond": [
                                {
                                    "$or": [
                                        {
                                            "$in": [
                                                {"$type": "$wind_speed"},
                                                ["missing", "null"]
                                            ]
                                        },
                                        {
                                            "$in": [
                                                {"$type": "$power"},
                                                ["missing", "null"]
                                            ]
                                        },
                                        {
                                            "$and": [
                                                {"$isNumber": "$power"},
                                                {"$lt": ["$power", 0]}
                                            ]
                                        }
                                    ]
                                },
                                1,
                                0
                            ]
                        }
                    }
                }
            }
        ]))

        stats = statistiques[0] if statistiques else {
            "messages": 0,
            "a_examiner": 0
        }

        age = None
        statut = "NON OBSERVEE"

        if derniere:
            age = (maintenant - derniere["received_at"]).total_seconds()

            if age <= 5:
                statut = "ACTIF"
            elif age <= 15:
                statut = "RETARD"
            else:
                statut = "AUCUNE DONNEE RECENTE"

        resultats.append({
            "turbine_id": turbine,
            "statut": statut,
            "age_secondes": age,
            "messages_60s": stats["messages"],
            "a_examiner_60s": stats["a_examiner"],
            "derniere_mesure": derniere
        })

    return resultats


def main():
    with MongoClient(
        MONGO_URI,
        serverSelectionTimeoutMS=5000,
        tz_aware=True
    ) as client:
        client.admin.command("ping")
        collection = client["eolien_db"]["measurements"]

        print("Connexion MongoDB OK !")
        print("\n===== ANALYSE 05 : ACTIVITE =====")

        for r in lire_activite(collection):
            age = r["age_secondes"]
            age_affiche = f"{age:.1f} s" if age is not None else "N/A"

            print(f"\nEolienne : {r['turbine_id']}")
            print(f"Statut collecte : {r['statut']}")
            print(f"Age derniere reception : {age_affiche}")
            print(f"Messages sur 60 s : {r['messages_60s']}")
            print(f"Mesures a examiner sur 60 s : {r['a_examiner_60s']}")


if __name__ == "__main__":
    main()
