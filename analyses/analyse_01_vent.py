
from pymongo import MongoClient

# Connexion à MongoDB Docker
client = MongoClient(
    "mongodb://127.0.0.1:27018/",
    serverSelectionTimeoutMS=5000
)

db = client["eolien_db"]
collection = db["measurements"]

# Vérification de la connexion
client.admin.command("ping")
print("Connexion MongoDB OK !")

# Pipeline d'agrégation MongoDB
pipeline = [
    {
        "$match": {
            "turbine_id": {"$in": ["T101", "T102", "T103"]},
            "wind_speed": {"$type": "number"}
        }
    },
    {
        "$group": {
            "_id": "$turbine_id",
            "vitesse_moyenne": {"$avg": "$wind_speed"},
            "nombre_mesures": {"$sum": 1},
            "vitesse_min": {"$min": "$wind_speed"},
            "vitesse_max": {"$max": "$wind_speed"}
        }
    },
    {
        "$sort": {"_id": 1}
    }
]

resultats = list(collection.aggregate(pipeline))

print("\n===== ANALYSE 01 : VITESSE DU VENT =====")

for r in resultats:
    print(f"\nEolienne : {r['_id']}")
    print(f"Nombre de mesures : {r['nombre_mesures']}")
    print(f"Vitesse moyenne : {r['vitesse_moyenne']:.2f} m/s")
    print(f"Vitesse minimale : {r['vitesse_min']:.2f} m/s")
    print(f"Vitesse maximale : {r['vitesse_max']:.2f} m/s")

client.close()
