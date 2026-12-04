"""
Page d'essai (Rôle 3), étape 4 : carte des 4 gouvernorats, feeders, courbe de charge
face au seuil de 92 % et liste des anomalies, lus via GraphQL avec le login JWT du Rôle 2.
Ce n'est pas encore le dashboard final.

Lancement, depuis la racine du projet :
    streamlit run dashboard/check_graphql.py
Le serveur Django doit tourner sur le port 8000.
"""
import os

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()  # cherche le fichier .env en remontant les dossiers

BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")
USERNAME = os.getenv("DASHBOARD_USER", "auditeur_tozeur")
PASSWORD = os.getenv("DASHBOARD_PASSWORD", "")
THRESHOLD_PCT = 92.0  # seuil de surcharge d'un feeder

# Chefs-lieux des 4 gouvernorats (coordonnées approximatives, pour la carte)
GOVERNORATES = {
    "TOZEUR": ("Tozeur", 33.9197, 8.1335),
    "KEBILI": ("Kébili", 33.7044, 8.9690),
    "TATAOUINE": ("Tataouine", 32.9297, 10.4518),
    "SFAX": ("Sfax", 34.7406, 10.7603),
}
COLORS = {
    "Surcharge": "#d62728",
    "Normal": "#2ca02c",
    "Pas de données": "#bdbdbd",
    "Accès non autorisé": "#7f7f7f",
}

st.set_page_config(page_title="SolarSouk-STEG : essai GraphQL", layout="wide")
st.title("Essai : Streamlit lit GraphQL")

if not PASSWORD:
    st.error("DASHBOARD_PASSWORD est absent du fichier .env. Ajoutez-le, puis relancez Streamlit.")
    st.stop()


@st.cache_data(ttl=240)
def get_token(user: str, password: str) -> str:
    """Jeton d'accès obtenu auprès du login du Rôle 2 (mis en cache 4 minutes)."""
    r = requests.post(
        f"{BASE_URL}/api/auth/login/",
        json={"username": user, "password": password},
        timeout=10,
    )
    r.raise_for_status()
    return r.json()["access"]


def graphql(query: str, token: str) -> dict:
    r = requests.post(
        f"{BASE_URL}/graphql/",
        json={"query": query},
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
    )
    r.raise_for_status()
    payload = r.json()
    if "errors" in payload:
        raise RuntimeError(payload["errors"])
    return payload["data"]


@st.cache_data(ttl=120)
def feeder_peak(feeder_id: int, token: str):
    """Pic de charge (en % de la capacité) d'un feeder, ou None s'il n'y a pas de données."""
    g = graphql(
        "{ feederLoadGraph(feederId: " + str(feeder_id) + ") "
        "{ points { percentageCapacity } } }",
        token,
    )["feederLoadGraph"]
    if not g or not g["points"]:
        return None
    return max(p["percentageCapacity"] for p in g["points"])


try:
    token = get_token(USERNAME, PASSWORD)
    st.success(f"Connecté en tant que {USERNAME}")

    data = graphql(
        "{ feeders { id name governorate capacityKw nodes { nodeCode } } }", token
    )
    feeders = data["feeders"]

    # ------------------------------------------------------------------
    # Panneau 0 : carte des 4 gouvernorats
    # ------------------------------------------------------------------
    st.subheader("Carte des gouvernorats")
    visible_govs = {f["governorate"] for f in feeders}
    peak_by_gov: dict = {}
    for f in feeders:
        p = feeder_peak(int(f["id"]), token)
        if p is not None:
            gov = f["governorate"]
            peak_by_gov[gov] = max(peak_by_gov.get(gov, p), p)

    map_rows = []
    for code, (label, lat, lon) in GOVERNORATES.items():
        if code in peak_by_gov:
            peak = peak_by_gov[code]
            status = "Surcharge" if peak > THRESHOLD_PCT else "Normal"
            peak_txt = f"{peak:.1f} %"
        elif code in visible_govs:
            status, peak_txt = "Pas de données", "-"
        else:
            status, peak_txt = "Accès non autorisé", "-"
        map_rows.append(
            {
                "Gouvernorat": label,
                "Statut": status,
                "Pic de charge": peak_txt,
                "lat": lat,
                "lon": lon,
                "color": COLORS[status],
                "size": 30000,
            }
        )
    map_df = pd.DataFrame(map_rows)

    map_col, table_col = st.columns([2, 1])
    with map_col:
        st.map(map_df, latitude="lat", longitude="lon", color="color", size="size")
    with table_col:
        st.dataframe(map_df[["Gouvernorat", "Statut", "Pic de charge"]])
    st.caption(
        "Rouge : un feeder dépasse 92 % de sa capacité. Vert : sous le seuil. "
        "Gris : pas de données ou gouvernorat non accessible avec ce rôle. "
        "Coordonnées approximatives des chefs-lieux."
    )

    # ------------------------------------------------------------------
    # Panneau 1 : feeders visibles
    # ------------------------------------------------------------------
    st.subheader("Feeders visibles pour cet utilisateur")
    st.dataframe(
        [
            {
                "Feeder": f["name"],
                "Gouvernorat": f["governorate"],
                "Capacité (kW)": f["capacityKw"],
                "Nœuds": ", ".join(n["nodeCode"] for n in f["nodes"]),
            }
            for f in feeders
        ]
    )

    if not feeders:
        st.info("Aucun feeder visible pour cet utilisateur.")
        st.stop()

    # ------------------------------------------------------------------
    # Panneau 2 : courbe de charge face au seuil de 92 %
    # ------------------------------------------------------------------
    st.subheader("Charge d'un feeder face au seuil de 92 %")
    names = {f["name"]: int(f["id"]) for f in feeders}
    chosen = st.selectbox("Feeder", list(names.keys()))

    query = (
        "{ feederLoadGraph(feederId: " + str(names[chosen]) + ") "
        "{ feederName capacityKw points { timestamp totalKw percentageCapacity } } }"
    )
    graph = graphql(query, token)["feederLoadGraph"]

    if graph is None:
        st.info("La courbe de charge n'est pas accessible pour ce rôle ou ce feeder.")
    elif not graph["points"]:
        st.info("Aucune mesure pour ce feeder.")
    else:
        df = pd.DataFrame(graph["points"])
        df["time"] = pd.to_datetime(df["timestamp"], utc=True)
        over = df[df["percentageCapacity"] > THRESHOLD_PCT]
        peak = df.loc[df["percentageCapacity"].idxmax()]

        c1, c2, c3 = st.columns(3)
        c1.metric("Capacité", f"{graph['capacityKw']:g} kW")
        c2.metric("Pic de charge", f"{peak['percentageCapacity']:.1f} %")
        c3.metric(f"Mesures au-dessus de {THRESHOLD_PCT:g} %", len(over))

        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=df["time"],
                y=df["percentageCapacity"],
                mode="lines",
                name="Charge (% de la capacité)",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=over["time"],
                y=over["percentageCapacity"],
                mode="markers",
                name=f"Au-dessus de {THRESHOLD_PCT:g} %",
                marker={"color": "red", "size": 7},
            )
        )
        fig.add_hline(
            y=THRESHOLD_PCT,
            line_dash="dash",
            line_color="red",
            annotation_text=f"Seuil {THRESHOLD_PCT:g} %",
        )
        fig.update_layout(
            xaxis_title="Heure (UTC)",
            yaxis_title="Charge (% de la capacité)",
            height=450,
        )
        st.plotly_chart(fig)
        st.caption(
            "Charge = somme des GRID_NET_KW des nœuds du feeder (positif = import, "
            "négatif = export). Horodatages en UTC."
        )

    # ------------------------------------------------------------------
    # Panneau 3 : liste des anomalies
    # ------------------------------------------------------------------
    st.subheader("Anomalies")
    severity = st.selectbox("Sévérité", ["Toutes", "CRITICAL", "MEDIUM", "LOW"])
    args = "" if severity == "Toutes" else '(severity: "' + severity + '")'
    anomalies = graphql(
        "{ anomalies" + args + " { id anomalyType severity readingTimestamp "
        "detectedAt isolationForestScore forecastedDeficit24h modelVersion } }",
        token,
    )["anomalies"]

    if not anomalies:
        st.info("Aucune anomalie visible pour cet utilisateur et cette sévérité.")
    else:
        adf = pd.DataFrame(anomalies)
        adf["Mesure (UTC)"] = pd.to_datetime(adf["readingTimestamp"], utc=True)
        adf = adf.sort_values("Mesure (UTC)", ascending=False)

        m1, m2 = st.columns(2)
        m1.metric("Anomalies affichées", len(adf))
        m2.metric("Dont critiques", int((adf["severity"] == "CRITICAL").sum()))

        st.dataframe(
            adf.rename(
                columns={
                    "anomalyType": "Type",
                    "severity": "Sévérité",
                    "isolationForestScore": "Score IsolationForest",
                    "forecastedDeficit24h": "Déficit prévu 24 h (kWh)",
                    "modelVersion": "Version du modèle",
                }
            )[
                [
                    "Mesure (UTC)",
                    "Type",
                    "Sévérité",
                    "Score IsolationForest",
                    "Déficit prévu 24 h (kWh)",
                    "Version du modèle",
                ]
            ]
        )
        st.caption(
            "Le score IsolationForest est vide pour les anomalies détectées par règle "
            "(par exemple une surcharge de feeder au-dessus de 92 %)."
        )

    with st.expander("Réponse brute de GraphQL (feeders)"):
        st.json(data)

except requests.exceptions.ConnectionError:
    st.error(f"Impossible de joindre {BASE_URL}. Le serveur Django tourne-t-il (runserver, port 8000) ?")
except requests.exceptions.HTTPError as e:
    st.error(f"Erreur HTTP : {e}. Vérifiez l'identifiant et le mot de passe dans .env.")
except Exception as e:  # noqa: BLE001
    st.error(f"Erreur : {e}")