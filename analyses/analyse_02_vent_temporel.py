
from pymongo import MongoClient
import matplotlib.pyplot as plt
from pathlib import Path
from datetime import datetime

# Connexion MongoDB Docker
client = MongoClient(
    "mongodb://127.0.0.1:27018/",
    serverSelectionTimeoutMS=5000
)
client.admin.command("ping")

collection = client["eolien_db"]["measurements"]
output_dir = Path(__file__).resolve().parent / "graphiques"
output_dir.mkdir(parents=True, exist_ok=True)

TURBINES = ["T101", "T102", "T103"]


def analyser_periode(unite):
    """Calcule la vitesse moyenne par turbine et période."""

    pipeline = [
        {
            "$match": {
                "turbine_id": {"$in": TURBINES},
                "wind_speed": {"$type": "number"},
                "timestamp": {"$type": "date"}
            }
        },
        {
            "$group": {
                "_id": {
                    "turbine": "$turbine_id",
                    "periode": {
                        "$dateTrunc": {
                            "date": "$timestamp",
                            "unit": unite,
                            "timezone": "UTC"
                        }
                    }
                },
                "vitesse_moyenne": {"$avg": "$wind_speed"},
                "nombre_mesures": {"$sum": 1}
            }
        },
        {
            "$sort": {
                "_id.periode": 1,
                "_id.turbine": 1
            }
        }
    ]

    resultats = list(collection.aggregate(pipeline))

    print(f"\n===== MOYENNES PAR {unite.upper()} =====")

    for r in resultats:
        periode = r["_id"]["periode"]
        turbine = r["_id"]["turbine"]

        print(
            f"{periode} | {turbine} | "
            f"{r['vitesse_moyenne']:.2f} m/s | "
            f"{r['nombre_mesures']} mesures"
        )

    return resultats



def afficher_graphique(resultats, unite):
    """Affichage adapté au nombre de périodes disponibles."""

    if not resultats:
        print("Aucune donnée disponible.")
        return

    periodes = sorted({
        r["_id"]["periode"] for r in resultats
    })

    fig, ax = plt.subplots(figsize=(11, 6))

    if len(periodes) == 1:
        # Une seule période : graphique à barres
        valeurs = {
            r["_id"]["turbine"]: r["vitesse_moyenne"]
            for r in resultats
        }

        turbines = [
            t for t in TURBINES if t in valeurs
        ]
        vitesses = [valeurs[t] for t in turbines]

        couleurs = ["#2563eb", "#f97316", "#16a34a"]
        barres = ax.bar(
            turbines,
            vitesses,
            color=couleurs[:len(turbines)],
            width=0.55,
            edgecolor="white"
        )

        for barre, valeur in zip(barres, vitesses):
            ax.text(
                barre.get_x() + barre.get_width() / 2,
                valeur + 0.08,
                f"{valeur:.2f} m/s",
                ha="center",
                fontsize=12,
                fontweight="bold"
            )

        ax.set_ylim(0, max(vitesses) * 1.2)
        ax.set_title(
            "Comparaison des vitesses moyennes du vent",
            fontsize=16,
            fontweight="bold",
            pad=20
        )
        ax.set_ylabel("Vitesse moyenne (m/s)")
        ax.set_xlabel("Éoliennes")

    else:
        # Plusieurs périodes : courbes temporelles
        couleurs = {
            "T101": "#2563eb",
            "T102": "#f97316",
            "T103": "#16a34a"
        }

        for turbine in TURBINES:
            donnees = [
                r for r in resultats
                if r["_id"]["turbine"] == turbine
            ]

            if not donnees:
                continue

            dates = [r["_id"]["periode"] for r in donnees]
            vitesses = [
                r["vitesse_moyenne"] for r in donnees
            ]

            ax.plot(
                dates,
                vitesses,
                marker="o",
                linewidth=2.5,
                markersize=6,
                label=turbine,
                color=couleurs[turbine]
            )

        ax.set_title(
            f"Évolution de la vitesse du vent par {unite}",
            fontsize=16,
            fontweight="bold",
            pad=20
        )
        ax.set_xlabel("Période (UTC)")
        ax.set_ylabel("Vitesse moyenne (m/s)")
        ax.legend(title="Éoliennes")
        fig.autofmt_xdate()

    ax.grid(axis="y", alpha=0.2)
    ax.set_axisbelow(True)

    fig.tight_layout()

    chemin = output_dir / f"vent_par_{unite}.png"
    fig.savefig(
        chemin,
        dpi=200,
        bbox_inches="tight"
    )

    print(f"Graphique enregistré : {chemin}")
    plt.show()
    plt.close(fig)


try:
    print("Connexion MongoDB OK !")

    # Analyse horaire
    resultats_heures = analyser_periode("hour")
    afficher_graphique(resultats_heures, "heure")

    # Analyse journalière
    resultats_jours = analyser_periode("day")
    afficher_graphique(resultats_jours, "jour")

finally:
    client.close()
