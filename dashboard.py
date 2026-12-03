
from datetime import datetime, timedelta, timezone

import pandas as pd
import plotly.express as px
import streamlit as st
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from analyses.analyse_06_activite import lire_activite, MONGO_URI


# ==================================================
# CONFIGURATION DU DASHBOARD
# ==================================================

st.set_page_config(
    page_title="Wind Turbine Monitor",
    page_icon="🌬️",
    layout="wide"
)

TURBINES = ["T101", "T102", "T103"]

COULEURS = {
    "T101": "#2563eb",
    "T102": "#f59e0b",
    "T103": "#16a34a"
}

st.title("🌬️ Wind Turbine Monitor")
st.caption("Projet éolien NoSQL — données simulées")
st.write("Suivi de la collecte MQTT → Redis → MongoDB")


# ==================================================
# CONNEXION MONGODB
# ==================================================

@st.cache_resource
def connexion_mongo():
    return MongoClient(
        MONGO_URI,
        serverSelectionTimeoutMS=3000,
        tz_aware=True
    )


def afficher_valeur(valeur, unite):
    if valeur is None or pd.isna(valeur):
        return "N/A"

    return f"{valeur:,.2f} {unite}"


# ==================================================
# ANALYSE 05 : ACTIVITE DES EOLIENNES
# ==================================================

@st.fragment(run_every="2s")
def afficher_activite():

    try:
        collection = connexion_mongo()["eolien_db"]["measurements"]
        activite = lire_activite(collection)

    except PyMongoError as erreur:
        st.error("MongoDB est inaccessible : activité non vérifiable.")
        st.caption(str(erreur))
        return

    heure = datetime.now(timezone.utc).strftime("%H:%M:%S UTC")
    st.caption(f"Dernier rafraîchissement : {heure}")

    if not activite:
        st.info("Aucune information d'activité disponible.")
        return

    colonnes = st.columns(len(activite))

    for colonne, turbine in zip(colonnes, activite):

        with colonne:
            with st.container(border=True):

                st.subheader(turbine["turbine_id"])

                statut = turbine["statut"]

                if statut == "ACTIF":
                    st.success("Collecte active")

                elif statut == "RETARD":
                    st.warning("Collecte en retard")

                else:
                    st.error(statut.replace("_", " "))

                age = turbine["age_secondes"]

                st.metric(
                    "Âge de la dernière réception",
                    f"{age:.1f} s" if age is not None else "N/A"
                )

                mesure = turbine["derniere_mesure"] or {}

                st.metric(
                    "Dernière vitesse du vent",
                    afficher_valeur(
                        mesure.get("wind_speed"),
                        "m/s"
                    )
                )

                st.metric(
                    "Dernière puissance",
                    afficher_valeur(
                        mesure.get("power"),
                        "kW"
                    )
                )

                st.divider()

                st.metric(
                    "Messages / 60 s",
                    turbine["messages_60s"]
                )

                st.metric(
                    "Mesures à examiner / 60 s",
                    turbine["a_examiner_60s"]
                )

    st.caption(
        "Les valeurs affichées sont les dernières reçues. "
        "Elles ne sont pas nécessairement actuelles "
        "si la collecte est interrompue."
    )


afficher_activite()

st.divider()


# ==================================================
# ANALYSE 01 : PREPARATION DES COURBES
# ==================================================

def preparer_courbes(df, mode):

    df = df.copy()

    df = df.sort_values(
        ["turbine_id", "received_at"]
    )

    # Détecter les interruptions de plus de 5 secondes.
    ecarts = (
        df.groupby("turbine_id")["received_at"]
        .diff()
    )

    # Une vitesse manquante interrompt également la courbe.
    coupures = (
        ecarts.gt(pd.Timedelta(seconds=5))
        | df["wind_speed"].isna()
    )

    df["segment"] = (
        coupures.groupby(df["turbine_id"])
        .cumsum()
    )

    # IMPORTANT : créer courbe AVANT de l'utiliser.
    df["courbe"] = (
        df["turbine_id"]
        + "-"
        + df["segment"].astype(str)
    )

    if mode == "Mesures brutes":
        return df

    # Moyenne par tranche fixe de 10 secondes.
    # Chaque segment reste indépendant pour ne pas
    # relier les données avant et après une coupure.
    df_graphique = (
        df.set_index("received_at")
        .groupby(["turbine_id", "courbe"])["wind_speed"]
        .resample("10s")
        .mean()
        .rename("wind_speed")
        .reset_index()
        .sort_values(
            ["turbine_id", "courbe", "received_at"]
        )
    )

    return df_graphique


# ==================================================
# ANALYSE 01 : VITESSE DU VENT EN DIRECT
# ==================================================

@st.fragment(run_every="2s")
def afficher_vitesse():

    st.header("Analyse 01 — Vitesse du vent")

    st.caption(
        "Évolution des vitesses reçues "
        "pendant les 5 dernières minutes"
    )

    # Le choix reste enregistré pendant les rafraîchissements.
    mode = st.radio(
        "Affichage de la vitesse",
        [
            "Mesures brutes",
            "Moyenne sur 10 secondes"
        ],
        horizontal=True,
        key="mode_vitesse"
    )

    maintenant = datetime.now(timezone.utc)
    debut = maintenant - timedelta(minutes=5)

    # --------------------------------------------------
    # LECTURE MONGODB
    # --------------------------------------------------

    try:
        collection = connexion_mongo()["eolien_db"]["measurements"]

        documents = list(
            collection.find(
                {
                    "turbine_id": {"$in": TURBINES},
                    "received_at": {
                        "$gte": debut,
                        "$lte": maintenant
                    },
                    "row_id": {"$ne": 99999}
                },
                {
                    "_id": 0,
                    "turbine_id": 1,
                    "received_at": 1,
                    "wind_speed": 1
                }
            )
        )

    except PyMongoError as erreur:
        st.error(
            "Impossible de charger les vitesses depuis MongoDB."
        )
        st.caption(str(erreur))
        return

    if not documents:
        st.info(
            "Aucune mesure reçue pendant "
            "les 5 dernières minutes."
        )
        return

    # --------------------------------------------------
    # NETTOYAGE DU DATAFRAME
    # --------------------------------------------------

    df = pd.DataFrame(documents)

    df["received_at"] = pd.to_datetime(
        df["received_at"],
        utc=True,
        errors="coerce"
    )

    df["wind_speed"] = pd.to_numeric(
        df.reindex(columns=["wind_speed"])["wind_speed"],
        errors="coerce"
    )

    df = df.dropna(subset=["received_at"])

    df = df.sort_values(
        ["turbine_id", "received_at"]
    )

    # --------------------------------------------------
    # INDICATEURS : MOYENNES SUR 5 MINUTES
    # --------------------------------------------------

    colonnes = st.columns(3)

    for colonne, turbine in zip(colonnes, TURBINES):

        valeurs = df.loc[
            df["turbine_id"] == turbine,
            "wind_speed"
        ].dropna()

        with colonne:

            moyenne = (
                f"{valeurs.mean():.2f} m/s"
                if not valeurs.empty
                else "N/A"
            )

            st.metric(
                f"{turbine} — vitesse moyenne (5 min)",
                moyenne
            )

            st.caption(
                f"{len(valeurs)} mesures valides"
            )

    # --------------------------------------------------
    # PREPARATION DU MODE SELECTIONNE
    # --------------------------------------------------

    df_graphique = preparer_courbes(df, mode)

    if mode == "Moyenne sur 10 secondes":

        titre_y = "Vitesse moyenne sur 10 s (m/s)"

        st.caption(
            "Chaque point représente la moyenne des vitesses "
            "disponibles dans une tranche de 10 secondes, "
            "sans traverser une interruption de collecte."
        )

    else:

        titre_y = "Vitesse du vent (m/s)"

    if df_graphique["wind_speed"].notna().sum() == 0:
        st.info(
            "Des messages ont été reçus, "
            "mais aucune vitesse valide n'est disponible."
        )
        return

    # --------------------------------------------------
    # GRAPHIQUE PLOTLY
    # --------------------------------------------------

    fig = px.line(
        df_graphique,
        x="received_at",
        y="wind_speed",
        color="turbine_id",
        line_group="courbe",
        markers=True,
        category_orders={
            "turbine_id": TURBINES
        },
        color_discrete_map=COULEURS,
        labels={
            "received_at": "Heure de réception (UTC)",
            "wind_speed": titre_y,
            "turbine_id": "Éolienne"
        }
    )

    fig.update_traces(
        connectgaps=False,
        marker_size=4
    )

    # En mode moyenne, le point est placé au début
    # de sa tranche de 10 secondes.
    debut_axe = (
        pd.Timestamp(debut).floor("10s").to_pydatetime()
        if mode == "Moyenne sur 10 secondes"
        else debut
    )

    fig.update_xaxes(
        range=[debut_axe, maintenant]
    )

    fig.update_layout(
        height=420,
        hovermode="closest",
        uirevision="vitesse",
        legend={
            "groupclick": "togglegroup",
            "uirevision": "vitesse-legende"
        }
    )

    st.plotly_chart(
        fig,
        width="stretch",
        key="graphique_vitesse"
    )

    st.caption(
        "Rafraîchissement : 2 s | "
        "Fenêtre : 5 min | "
        "Les vitesses manquantes ne sont pas remplacées par zéro."
    )

    if mode == "Moyenne sur 10 secondes":
        st.caption(
            "La tranche la plus récente est provisoire. "
            "Une tranche peut contenir moins de 10 mesures."
        )


afficher_vitesse()

st.divider()


# ==================================================
# ANALYSE 02 : RELATION VITESSE - PUISSANCE
# ==================================================

@st.fragment(run_every="2s")
def afficher_vitesse_puissance():

    st.header("Analyse 02 — Relation vitesse et puissance")

    st.caption(
        "Mesures reçues pendant les 15 dernières minutes — "
        "données simulées"
    )

    maintenant = datetime.now(timezone.utc)
    debut = maintenant - timedelta(minutes=15)

    # --------------------------------------------------
    # 1. LECTURE DES DONNEES MONGODB
    # --------------------------------------------------

    try:
        collection = connexion_mongo()["eolien_db"]["measurements"]

        documents = list(
            collection.find(
                {
                    "turbine_id": {"$in": TURBINES},
                    "received_at": {
                        "$gte": debut,
                        "$lte": maintenant
                    },
                    "row_id": {"$ne": 99999}
                },
                {
                    "_id": 0,
                    "turbine_id": 1,
                    "received_at": 1,
                    "wind_speed": 1,
                    "power": 1
                }
            )
        )

    except PyMongoError as erreur:
        st.error(
            "Impossible de charger les données vitesse-puissance."
        )
        st.caption(str(erreur))
        return

    if not documents:
        st.info(
            "Aucune mesure reçue pendant les 15 dernières minutes."
        )
        return

    # --------------------------------------------------
    # 2. PREPARATION ET NETTOYAGE
    # --------------------------------------------------

    df = pd.DataFrame(documents)

    df = df.reindex(
        columns=[
            "turbine_id",
            "received_at",
            "wind_speed",
            "power"
        ]
    )

    df["received_at"] = pd.to_datetime(
        df["received_at"],
        utc=True,
        errors="coerce"
    )

    for champ in ["wind_speed", "power"]:
        df[champ] = pd.to_numeric(
            df[champ],
            errors="coerce"
        )

    # Les valeurs infinies ne sont pas exploitables.
    df[["wind_speed", "power"]] = (
        df[["wind_speed", "power"]]
        .replace([float("inf"), float("-inf")], float("nan"))
    )

    # Conserver uniquement les couples complets.
    # Une puissance négative reste une valeur numérique :
    # elle n'est donc pas supprimée.
    df_valide = df.dropna(
        subset=["received_at", "wind_speed", "power"]
    ).copy()

    nb_exclus = len(df) - len(df_valide)

    st.caption(
        f"{len(df_valide)} couples exploitables | "
        f"{nb_exclus} mesures exclues "
        "(date, vitesse ou puissance non exploitable)"
    )

    if df_valide.empty:
        st.info(
            "Aucun couple vitesse-puissance exploitable "
            "sur cette période."
        )
        return

    # --------------------------------------------------
    # 3. INDICATEURS PAR TURBINE
    # --------------------------------------------------

    colonnes = st.columns(3)

    for colonne, turbine in zip(colonnes, TURBINES):

        donnees = df_valide[
            df_valide["turbine_id"] == turbine
        ]

        with colonne:
            with st.container(border=True):

                st.subheader(turbine)

                if donnees.empty:
                    st.write("Aucun couple exploitable.")
                    continue

                st.metric(
                    "Puissance moyenne (15 min)",
                    f"{donnees['power'].mean():.2f} kW"
                )

                st.metric(
                    "Puissances négatives",
                    int((donnees["power"] < 0).sum())
                )

                # La corrélation n'est définie que si les
                # deux variables présentent une variation.
                correlation = None

                if (
                    len(donnees) >= 2
                    and donnees["wind_speed"].nunique() > 1
                    and donnees["power"].nunique() > 1
                ):
                    correlation = donnees["wind_speed"].corr(
                        donnees["power"]
                    )

                st.metric(
                    "Corrélation de Pearson",
                    f"{correlation:.2f}"
                    if correlation is not None
                    and pd.notna(correlation)
                    else "N/A"
                )

                st.caption(
                    f"{len(donnees)} couples exploitables"
                )

    # --------------------------------------------------
    # 4. NUAGE DE POINTS PLOTLY
    # --------------------------------------------------

    fig = px.scatter(
        df_valide,
        x="wind_speed",
        y="power",
        color="turbine_id",
        category_orders={
            "turbine_id": TURBINES
        },
        color_discrete_map=COULEURS,
        hover_data={
            "received_at": True,
            "wind_speed": ":.2f",
            "power": ":.2f"
        },
        labels={
            "wind_speed": "Vitesse du vent (m/s)",
            "power": "Puissance (kW)",
            "turbine_id": "Éolienne",
            "received_at": "Réception UTC"
        },
        opacity=0.65
    )

    fig.update_traces(
        marker_size=6
    )

    # Repère visuel pour les puissances négatives.
    fig.add_hline(
        y=0,
        line_dash="dash",
        line_color="gray"
    )

    fig.update_layout(
        height=480,
        uirevision="vitesse-puissance",
        legend={
            "uirevision": "vitesse-puissance-legende"
        }
    )

    st.plotly_chart(
        fig,
        width="stretch",
        key="graphique_vitesse_puissance"
    )

    st.caption(
        "Chaque point représente un couple vitesse-puissance. "
        "Les puissances négatives sont conservées. "
        "Rafraîchissement : 2 secondes."
    )


afficher_vitesse_puissance()

st.divider()


# ==================================================
# ANALYSE 03 : ENERGIE SIMULEE CUMULEE
# ==================================================

# Le début de session reste fixe pendant les
# rafraîchissements automatiques de Streamlit.
if "debut_session_energie" not in st.session_state:
    st.session_state["debut_session_energie"] = (
        datetime.now(timezone.utc)
    )


@st.fragment(run_every="2s")
def afficher_energie():

    st.header("Analyse 03 — Énergie simulée cumulée")

    st.caption(
        "Somme des valeurs energy_export reçues par MongoDB "
        "depuis le début de la session d'observation."
    )

    if st.button(
        "Commencer une nouvelle session d'observation",
        key="nouvelle_session_energie"
    ):
        st.session_state["debut_session_energie"] = (
            datetime.now(timezone.utc)
        )

    debut = st.session_state["debut_session_energie"]
    maintenant = datetime.now(timezone.utc)

    st.caption(
        f"Début de session : {debut:%d/%m/%Y %H:%M:%S} UTC"
    )

    # --------------------------------------------------
    # 1. AGREGATION MONGODB
    # --------------------------------------------------

    pipeline = [
        {
            "$match": {
                "turbine_id": {"$in": TURBINES},
                "received_at": {
                    "$gte": debut,
                    "$lte": maintenant
                },
                "row_id": {"$ne": 99999}
            }
        },
        {
            "$group": {
                "_id": "$turbine_id",

                "messages": {"$sum": 1},

                "energie_simulee": {
                    "$sum": {
                        "$cond": [
                            {
                                "$and": [
                                    {"$isNumber": "$energy_export"},
                                    {"$gte": ["$energy_export", 0]},
                                    {
                                        "$lt": [
                                            "$energy_export",
                                            float("inf")
                                        ]
                                    },
                                    {"$isNumber": "$power"},
                                    {"$gt": ["$power", float("-inf")]},
                                    {"$lt": ["$power", float("inf")]}
                                ]
                            },
                            "$energy_export",
                            0
                        ]
                    }
                },

                "mesures_exploitables": {
                    "$sum": {
                        "$cond": [
                            {
                                "$and": [
                                    {"$isNumber": "$energy_export"},
                                    {"$gte": ["$energy_export", 0]},
                                    {
                                        "$lt": [
                                            "$energy_export",
                                            float("inf")
                                        ]
                                    },
                                    {"$isNumber": "$power"},
                                    {"$gt": ["$power", float("-inf")]},
                                    {"$lt": ["$power", float("inf")]}
                                ]
                            },
                            1,
                            0
                        ]
                    }
                }
            }
        }
    ]

    try:
        collection = connexion_mongo()["eolien_db"]["measurements"]
        resultats = list(collection.aggregate(pipeline))

    except PyMongoError as erreur:
        st.error("Impossible de calculer l'énergie depuis MongoDB.")
        st.caption(str(erreur))
        return

    # --------------------------------------------------
    # 2. PREPARATION DES RESULTATS
    # --------------------------------------------------

    par_turbine = {
        resultat["_id"]: resultat
        for resultat in resultats
    }

    lignes = []

    for turbine in TURBINES:

        resultat = par_turbine.get(turbine, {})

        messages = resultat.get("messages", 0)
        exploitables = resultat.get("mesures_exploitables", 0)

        lignes.append({
            "turbine_id": turbine,
            "energie": float(resultat.get("energie_simulee", 0)),
            "messages": messages,
            "exploitables": exploitables,
            "exclus": messages - exploitables
        })

    df_energie = pd.DataFrame(lignes)

    total = df_energie["energie"].sum()
    nb_exploitables = int(df_energie["exploitables"].sum())
    nb_exclus = int(df_energie["exclus"].sum())

    # --------------------------------------------------
    # 3. INDICATEURS
    # --------------------------------------------------

    st.metric(
        "Énergie simulée cumulée — total",
        f"{total:,.2f} kWh" if nb_exploitables else "N/A"
    )

    colonnes = st.columns(3)

    for colonne, ligne in zip(colonnes, lignes):

        with colonne:
            with st.container(border=True):

                st.subheader(ligne["turbine_id"])

                st.metric(
                    "Énergie simulée cumulée",
                    f"{ligne['energie']:,.2f} kWh"
                    if ligne["exploitables"]
                    else "N/A"
                )

                st.caption(
                    f"{ligne['exploitables']} mesures exploitables | "
                    f"{ligne['exclus']} exclues"
                )

    if nb_exclus:
        st.warning(
            f"{nb_exclus} mesures exclues du cumul : "
            "énergie non exploitable ou puissance inconnue."
        )

    # --------------------------------------------------
    # 4. HISTOGRAMME PLOTLY
    # --------------------------------------------------

    df_graphique = df_energie[
        df_energie["exploitables"] > 0
    ].copy()

    if df_graphique.empty:
        st.info(
            "En attente de mesures énergétiques exploitables "
            "pour cette session."
        )
        return

    fig = px.bar(
        df_graphique,
        x="turbine_id",
        y="energie",
        color="turbine_id",
        category_orders={"turbine_id": TURBINES},
        color_discrete_map=COULEURS,
        text_auto=".2f",
        labels={
            "turbine_id": "Éolienne",
            "energie": "Énergie simulée cumulée (kWh)"
        }
    )

    fig.update_traces(textposition="outside")

    fig.update_layout(
        height=420,
        showlegend=False,
        uirevision="energie"
    )

    st.plotly_chart(
        fig,
        width="stretch",
        key="graphique_energie"
    )

    st.caption(
        "Actualisation : 2 s. Le cumul porte sur les messages "
        "reçus pendant cette session, pas sur une production "
        "physique mesurée pendant cette durée."
    )


afficher_energie()

st.divider()


# ==================================================
# ANALYSE 04 : ANOMALIES EN QUASI-TEMPS REEL
# ==================================================

@st.fragment(run_every="2s")
def afficher_anomalies():

    st.header("Analyse 04 — Suivi des anomalies")

    st.caption(
        "Mesures reçues pendant les 5 dernières minutes — "
        "données simulées"
    )

    maintenant = datetime.now(timezone.utc)
    debut = maintenant - timedelta(minutes=5)

    # --------------------------------------------------
    # 1. LECTURE MONGODB
    # --------------------------------------------------

    try:
        collection = connexion_mongo()["eolien_db"]["measurements"]

        documents = list(
            collection.find(
                {
                    "turbine_id": {"$in": TURBINES},
                    "received_at": {
                        "$gte": debut,
                        "$lte": maintenant
                    },
                    "row_id": {"$ne": 99999}
                },
                {
                    "_id": 0,
                    "turbine_id": 1,
                    "received_at": 1,
                    "wind_speed": 1,
                    "power": 1,
                    "energy_export": 1
                }
            )
        )

    except PyMongoError as erreur:
        st.error("Impossible de charger les anomalies depuis MongoDB.")
        st.caption(str(erreur))
        return

    if not documents:
        st.info("Aucune mesure reçue pendant les 5 dernières minutes.")
        return

    # --------------------------------------------------
    # 2. PREPARATION DES DONNEES
    # --------------------------------------------------

    df = pd.DataFrame(documents).reindex(
        columns=[
            "turbine_id",
            "received_at",
            "wind_speed",
            "power",
            "energy_export"
        ]
    )

    for champ in ["wind_speed", "power", "energy_export"]:
        df[champ] = pd.to_numeric(df[champ], errors="coerce")

    df[["wind_speed", "power", "energy_export"]] = (
        df[["wind_speed", "power", "energy_export"]]
        .replace([float("inf"), float("-inf")], float("nan"))
    )

    # --------------------------------------------------
    # 3. REGLES DE DETECTION
    # --------------------------------------------------

    df["vent_inconnu"] = df["wind_speed"].isna()
    df["puissance_inconnue"] = df["power"].isna()
    df["puissance_negative"] = df["power"].lt(0)

    df["energie_zero_puissance_inconnue"] = (
        df["energy_export"].eq(0)
        & df["puissance_inconnue"]
    )

    regles = {
        "Vitesse inconnue": "vent_inconnu",
        "Puissance inconnue": "puissance_inconnue",
        "Puissance négative": "puissance_negative",
        "Énergie = 0 avec puissance inconnue":
            "energie_zero_puissance_inconnue"
    }

    # Une ligne est comptée une seule fois, même si
    # plusieurs règles sont vraies.
    df["a_examiner"] = df[list(regles.values())].any(axis=1)

    # --------------------------------------------------
    # 4. INDICATEURS GLOBAUX
    # --------------------------------------------------

    total = len(df)
    anomalies = int(df["a_examiner"].sum())
    taux = 100 * anomalies / total

    col1, col2, col3 = st.columns(3)

    col1.metric("Mesures reçues / 5 min", total)
    col2.metric("Mesures à examiner / 5 min", anomalies)
    col3.metric("Taux global", f"{taux:.2f} %")

    # --------------------------------------------------
    # 5. RESULTATS PAR TURBINE
    # --------------------------------------------------

    lignes = []

    for turbine in TURBINES:

        donnees = df[df["turbine_id"] == turbine]

        nb_total = len(donnees)
        nb_anomalies = int(donnees["a_examiner"].sum())

        lignes.append({
            "turbine_id": turbine,
            "total": nb_total,
            "anomalies": nb_anomalies,
            "taux": (
                100 * nb_anomalies / nb_total
                if nb_total else None
            )
        })

    df_resume = pd.DataFrame(lignes)

    colonnes = st.columns(3)

    for colonne, ligne in zip(colonnes, lignes):

        with colonne:
            with st.container(border=True):

                st.subheader(ligne["turbine_id"])

                st.metric(
                    "Taux de mesures à examiner",
                    f"{ligne['taux']:.2f} %"
                    if ligne["taux"] is not None
                    else "N/A"
                )

                st.caption(
                    f"{ligne['anomalies']} mesures à examiner "
                    f"sur {ligne['total']} reçues"
                )

    # --------------------------------------------------
    # 6. GRAPHIQUE DES TAUX
    # --------------------------------------------------

    df_graphique = df_resume[df_resume["total"] > 0]

    fig = px.bar(
        df_graphique,
        x="turbine_id",
        y="taux",
        color="turbine_id",
        category_orders={"turbine_id": TURBINES},
        color_discrete_map=COULEURS,
        text_auto=".2f",
        labels={
            "turbine_id": "Éolienne",
            "taux": "Mesures à examiner (%)"
        }
    )

    fig.update_yaxes(range=[0, 100])

    fig.update_layout(
        height=380,
        showlegend=False,
        uirevision="anomalies"
    )

    st.plotly_chart(
        fig,
        width="stretch",
        key="graphique_anomalies"
    )

    # --------------------------------------------------
    # 7. DETAIL PAR TYPE D'ANOMALIE
    # --------------------------------------------------

    st.subheader("Détail des problèmes détectés")

    details = []

    for turbine in TURBINES:

        donnees = df[df["turbine_id"] == turbine]

        ligne = {"Éolienne": turbine}

        for libelle, colonne in regles.items():
            ligne[libelle] = int(donnees[colonne].sum())

        details.append(ligne)

    st.dataframe(
        pd.DataFrame(details),
        hide_index=True,
        width="stretch"
    )

    st.caption(
        "Les catégories peuvent se chevaucher : leur somme "
        "peut dépasser le nombre de mesures à examiner. "
        "Une puissance négative est un signal à examiner, "
        "pas une preuve de panne."
    )

    st.caption(
        "Rafraîchissement : 2 s | Fenêtre glissante : 5 min"
    )


afficher_anomalies()
