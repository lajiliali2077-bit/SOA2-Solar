"""
Tableau de bord SolarSouk-STEG (Rôle 3).

Toutes les données passent par l'API GraphQL (aucun accès direct à la base).
La vérification des règlements on-chain utilise contracts/verify_tx.py (Rôle 5),
qui relit la blockchain sans faire confiance à la base.

Lancement, depuis la racine du projet :
    streamlit run dashboard/streamlit_command_center.py
Le serveur Django doit tourner sur le port 8000. Pour la vérification on-chain,
Anvil doit tourner aussi (docker compose up -d anvil-blockchain).
"""
import os
import json
import sys
import time
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # pour importer contracts.verify_tx
load_dotenv(ROOT / ".env")

BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")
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
CHECK_LABELS = {
    "tx_succeeded": "Transaction réussie",
    "sent_to_ledger": "Envoyée au contrat TuniSovereignLedger",
    "settlement_event": "Événement GreenOriginSettled émis",
    "carbon_matches_settlement": "Crédits carbone émis = crédits du règlement",
    "still_settled_in_contract": "Toujours marqué réglé dans le contrat",
    "groth16_proof_valid": "Preuve Groth16 valide",
    "commitment_matches_db": "Commitment identique à celui de la base",
}
ACCOUNTS = ["auditeur_tozeur", "admin_national", "coop_tozeur", "coop_sfax", "agent_service"]

st.set_page_config(page_title="SolarSouk-STEG : tableau de bord", layout="wide")
st.title("SolarSouk-STEG : tableau de bord")
st.caption(
    "Micro-réseau solaire agrivoltaïque (Tozeur, Kébili, Tataouine, Sfax). "
    "Les données sont lues via GraphQL, filtrées selon le rôle du compte connecté."
)

# ---------------------------------------------------------------------------
# Barre latérale : compte connecté et actualisation
# ---------------------------------------------------------------------------
default_user = os.getenv("DASHBOARD_USER", "auditeur_tozeur")
accounts = ACCOUNTS if default_user in ACCOUNTS else [default_user] + ACCOUNTS
username = st.sidebar.selectbox("Compte connecté", accounts, index=accounts.index(default_user))
if st.sidebar.button("Actualiser les données"):
    st.cache_data.clear()
live_sse = st.sidebar.checkbox("Mode temps réel (SSE)", value=False)
st.sidebar.caption(
    "Changer de compte montre l'effet du rôle : un membre de coopérative ne voit que ses "
    "nœuds, l'auditeur son gouvernorat, l'administrateur tout."
)

if not PASSWORD:
    st.error("DASHBOARD_PASSWORD est absent du fichier .env. Ajoutez-le, puis relancez Streamlit.")
    st.stop()


# ---------------------------------------------------------------------------
# Accès à l'API
# ---------------------------------------------------------------------------
@st.cache_data(ttl=240, show_spinner=False)
def get_token(user: str, password: str) -> str:
    """Jeton d'accès obtenu auprès du login du Rôle 2 (mis en cache 4 minutes)."""
    r = requests.post(
        f"{BASE_URL}/api/auth/login/",
        json={"username": user, "password": password},
        timeout=10,
    )
    r.raise_for_status()
    return r.json()["access"]


@st.cache_data(ttl=60, show_spinner=False)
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



def fetch_sse_snapshot(token: str) -> dict | None:
    """Lit un événement snapshot sur le flux SSE /api/v1/stream/events/."""
    try:
        with requests.get(
            f"{BASE_URL.rstrip('/')}/api/v1/stream/events/?once=1",
            headers={"Authorization": f"Bearer {token}", "Accept": "text/event-stream"},
            stream=True,
            timeout=5,
        ) as r:
            r.raise_for_status()
            for line in r.iter_lines(decode_unicode=True):
                if line and line.startswith("data: "):
                    return json.loads(line[6:])
    except Exception:
        return None
    return None

def feeder_peak(feeder_id: int, token: str):
    """Pic de charge (en % de la capacité) d'un feeder, ou None s'il n'y a pas de données."""
    g = graphql(
        "{ feederLoadGraph(feederId: " + str(feeder_id) + ") { points { percentageCapacity } } }",
        token,
    )["feederLoadGraph"]
    if not g or not g["points"]:
        return None
    return max(p["percentageCapacity"] for p in g["points"])


def guarded(panel):
    """Un panneau en erreur n'empêche pas l'affichage des autres."""

    def wrapper(*args, **kwargs):
        try:
            return panel(*args, **kwargs)
        except requests.exceptions.ConnectionError:
            st.error(f"Impossible de joindre {BASE_URL}. Le serveur Django tourne-t-il (port 8000) ?")
        except Exception as error:  # noqa: BLE001
            st.error(f"Erreur : {error}")

    return wrapper


# ---------------------------------------------------------------------------
# Panneau : carte des gouvernorats et feeders
# ---------------------------------------------------------------------------
@guarded
def panel_map(feeders: list, token: str):
    visible_govs = {f["governorate"] for f in feeders}
    peak_by_gov: dict = {}
    for f in feeders:
        p = feeder_peak(int(f["id"]), token)
        if p is not None:
            gov = f["governorate"]
            peak_by_gov[gov] = max(peak_by_gov.get(gov, p), p)

    rows = []
    for code, (label, lat, lon) in GOVERNORATES.items():
        if code in peak_by_gov:
            peak = peak_by_gov[code]
            status = "Surcharge" if peak > THRESHOLD_PCT else "Normal"
            peak_txt = f"{peak:.1f} %"
        elif code in visible_govs:
            status, peak_txt = "Pas de données", "-"
        else:
            status, peak_txt = "Accès non autorisé", "-"
        rows.append(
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
    map_df = pd.DataFrame(rows)

    left, right = st.columns([2, 1])
    with left:
        st.map(map_df, latitude="lat", longitude="lon", color="color", size="size")
    with right:
        st.dataframe(map_df[["Gouvernorat", "Statut", "Pic de charge"]])
    st.caption(
        "Rouge : un feeder dépasse 92 % de sa capacité. Vert : sous le seuil. "
        "Gris : pas de données, ou gouvernorat non accessible avec ce rôle. "
        "Coordonnées approximatives des chefs-lieux."
    )

    st.subheader("Feeders visibles")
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


# ---------------------------------------------------------------------------
# Panneau : charge d'un feeder face au seuil de 92 %
# ---------------------------------------------------------------------------
@guarded
def panel_load(feeders: list, token: str):
    if not feeders:
        st.info("Aucun feeder visible pour ce compte.")
        return

    names = {f["name"]: int(f["id"]) for f in feeders}
    chosen = st.selectbox("Feeder", list(names.keys()), key="feeder_choice")
    graph = graphql(
        "{ feederLoadGraph(feederId: " + str(names[chosen]) + ") "
        "{ feederName capacityKw points { timestamp totalKw percentageCapacity } } }",
        token,
    )["feederLoadGraph"]

    if graph is None:
        st.info("La courbe de charge n'est pas accessible pour ce rôle ou ce feeder.")
        return
    if not graph["points"]:
        st.info("Aucune mesure pour ce feeder.")
        return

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
            x=df["time"], y=df["percentageCapacity"], mode="lines",
            name="Charge (% de la capacité)",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=over["time"], y=over["percentageCapacity"], mode="markers",
            name=f"Au-dessus de {THRESHOLD_PCT:g} %",
            marker={"color": "red", "size": 7},
        )
    )
    fig.add_hline(
        y=THRESHOLD_PCT, line_dash="dash", line_color="red",
        annotation_text=f"Seuil {THRESHOLD_PCT:g} %",
    )
    fig.update_layout(xaxis_title="Heure (UTC)", yaxis_title="Charge (% de la capacité)", height=450)
    st.plotly_chart(fig)
    st.caption(
        "Charge = somme des GRID_NET_KW des nœuds du feeder (positif = import, "
        "négatif = export). Horodatages en UTC."
    )


# ---------------------------------------------------------------------------
# Panneau : anomalies
# ---------------------------------------------------------------------------
@guarded
def panel_anomalies(token: str):
    severity = st.selectbox("Sévérité", ["Toutes", "CRITICAL", "MEDIUM", "LOW"], key="severity_choice")
    args = "" if severity == "Toutes" else '(severity: "' + severity + '")'
    anomalies = graphql(
        "{ anomalies" + args + " { id anomalyType severity readingTimestamp "
        "detectedAt isolationForestScore forecastedDeficit24h modelVersion } }",
        token,
    )["anomalies"]

    if not anomalies:
        st.info("Aucune anomalie visible pour ce compte et cette sévérité.")
        return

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
                "Mesure (UTC)", "Type", "Sévérité", "Score IsolationForest",
                "Déficit prévu 24 h (kWh)", "Version du modèle",
            ]
        ]
    )
    st.caption(
        "Le score IsolationForest est vide pour les anomalies détectées par règle "
        "(par exemple une surcharge de feeder au-dessus de 92 %)."
    )


# ---------------------------------------------------------------------------
# Panneau : trace de raisonnement de l'agent
# ---------------------------------------------------------------------------
def show_list(label: str, value):
    st.markdown(f"**{label}**")
    if not value:
        st.caption("Aucun")
    elif isinstance(value, list) and all(isinstance(v, str) for v in value):
        st.markdown("\n".join(f"- {v}" for v in value))
    else:
        st.json(value)


@guarded
def panel_agent(token: str):
    runs = graphql(
        "{ agentRuns(limit: 50) { id threadId triggerSource status retryCount darjaTranscript "
        "finalRecommendation confidenceScore createdAt mcpToolsInvoked skillsExecuted anomalyId } }",
        token,
    )["agentRuns"]

    if not runs:
        st.info(
            "Aucune exécution de l'agent visible pour ce compte pour l'instant. "
            "Elles apparaissent quand l'agent (Rôle 4) traite une anomalie. "
            "Les membres de coopérative ne voient pas la trace de l'agent."
        )
        return

    labels = [f"{r['threadId']} · {r['status']} · {str(r['createdAt'])[:16]}" for r in runs]
    choice = st.selectbox("Exécution de l'agent", labels, key="run_choice")
    run = runs[labels.index(choice)]

    status = run["status"]
    if status == "COMPLETED":
        st.success("Terminée")
    elif status == "ESCALATED":
        st.warning(f"Escaladée à l'auditeur après {run['retryCount']} tour(s) d'auto-correction")
    elif status == "FAILED":
        st.error("Échec")
    else:
        st.info(f"Statut : {status}")

    c1, c2, c3 = st.columns(3)
    c1.metric("Tours d'auto-correction", run["retryCount"])
    c2.metric("Confiance", f"{run['confidenceScore']:.0%}")
    c3.metric("Déclencheur", run["triggerSource"])
    if run["anomalyId"] is not None:
        st.caption(f"Anomalie liée : n° {run['anomalyId']}")

    if run["darjaTranscript"]:
        st.markdown("**Message reçu**")
        st.write(run["darjaTranscript"])

    left, right = st.columns(2)
    with left:
        show_list("Outils MCP appelés", run["mcpToolsInvoked"])
    with right:
        show_list("Skills exécutés", run["skillsExecuted"])

    st.markdown("**Recommandation finale**")
    st.write(run["finalRecommendation"] or "Pas encore de recommandation.")


# ---------------------------------------------------------------------------
# Panneau : vérification des transactions on-chain
# ---------------------------------------------------------------------------
def run_verification(tx_hash: str, commitment: str | None = None) -> dict:
    try:
        from contracts.verify_tx import verify_settlement_tx
    except Exception as error:  # noqa: BLE001
        return {"import_error": str(error)}
    try:
        return verify_settlement_tx(tx_hash, expected_commitment=commitment)
    except Exception as error:  # noqa: BLE001
        return {"checks": {}, "errors": [str(error)], "is_verified": False}


def show_report(report: dict):
    if "import_error" in report:
        st.error(f"Module de vérification indisponible : {report['import_error']}")
        return

    checks = report.get("checks", {})
    if not checks:
        st.warning(
            "Non vérifiable : la blockchain est injoignable, le contrat est absent ou la "
            "transaction est introuvable (Anvil redémarré ?)."
        )
        for message in report.get("errors", []):
            st.caption(message)
        return

    if report.get("is_verified"):
        st.success("Règlement vérifié sur la blockchain")
    else:
        st.error("La vérification a échoué")

    c1, c2, c3 = st.columns(3)
    c1.metric("Bloc", report.get("block_number", "-"))
    c2.metric("Confirmations", report.get("confirmations", "-"))
    c3.metric("Réseau", report.get("network_name", "-"))

    st.dataframe(
        [
            {"Contrôle": CHECK_LABELS.get(name, name), "Résultat": "OK" if ok else "ÉCHEC"}
            for name, ok in checks.items()
        ]
    )
    settlement = report.get("settlement")
    if settlement:
        with st.expander("Données publiques du règlement"):
            st.json(settlement)
    for message in report.get("errors", []):
        st.caption(message)


@guarded
def panel_chain(token: str):
    receipts = graphql(
        "{ receipts(limit: 50) { id txHash zkCommitmentHash blockNumber networkName "
        "isVerifiedOnChain createdAt } }",
        token,
    )["receipts"]

    if not receipts:
        st.info("Aucun reçu on-chain visible pour ce compte pour l'instant.")
    else:
        st.dataframe(
            [
                {
                    "Bloc": r["blockNumber"],
                    "Réseau": r["networkName"],
                    "tx_hash": r["txHash"],
                    "Marqué vérifié en base": "Oui" if r["isVerifiedOnChain"] else "Non",
                }
                for r in receipts
            ]
        )
        labels = [f"Bloc {r['blockNumber']} · {r['txHash'][:14]}…" for r in receipts]
        choice = st.selectbox("Reçu à vérifier", labels, key="receipt_choice")
        receipt = receipts[labels.index(choice)]
        if st.button("Vérifier ce règlement sur la blockchain", key="verify_receipt"):
            with st.spinner("Lecture de la blockchain..."):
                show_report(run_verification(receipt["txHash"], receipt["zkCommitmentHash"]))

    st.markdown("---")
    manual = st.text_input("Ou collez un tx_hash à vérifier", key="manual_tx").strip()
    if st.button("Vérifier ce tx_hash", key="verify_manual") and manual:
        with st.spinner("Lecture de la blockchain..."):
            show_report(run_verification(manual))
    st.caption(
        "La vérification relit la blockchain sans se fier à la base. Elle demande qu'Anvil "
        "tourne : docker compose up -d anvil-blockchain."
    )


# ---------------------------------------------------------------------------
# Panneau : console interactive de l'agent (en attente de darja-intent, Rôle 2)
# ---------------------------------------------------------------------------

@guarded
def panel_console(token: str):
    endpoint = os.getenv("DARJA_INTENT_URL", "").strip()

    if not endpoint:
        st.info(
            "Endpoint Darja non configuré. "
            "Ajoutez DARJA_INTENT_URL=/api/v1/darja-intent/ dans .env."
        )

    prompt = st.text_area(
        "Message opérateur (darija ou français)",
        placeholder="Ex. : 7arrek el pompe TOZ-002 fi Tozeur lil 9ayla",
        key="console_prompt",
    )

    if st.button("Envoyer à l'agent", key="console_send", disabled=not endpoint):
        if not prompt.strip():
            st.warning("Veuillez saisir une commande.")
        else:
            url = f"{BASE_URL.rstrip('/')}/{endpoint.lstrip('/')}"
            headers = {"Authorization": f"Bearer {token}"}

            try:
                with st.spinner("Envoi de la commande..."):
                    response = requests.post(
                        url,
                        params={"async": "true"},
                        json={"text": prompt.strip()},
                        headers=headers,
                        timeout=15,
                    )

                if response.status_code == 403:
                    st.error("Accès refusé : rôle ou gouvernorat non autorisé.")
                elif response.status_code == 400:
                    st.warning(
                        "Commande invalide. Si vous êtes auditeur, "
                        "précisez votre gouvernorat dans la commande."
                    )
                    st.caption(response.text)
                elif response.status_code == 429:
                    retry_after = response.headers.get("Retry-After", "?")
                    st.warning(
                        f"Limite de commandes atteinte. Réessayez dans {retry_after} secondes."
                    )
                elif response.status_code == 503:
                    st.error(f"Agent indisponible : {response.text}")
                else:
                    response.raise_for_status()
                    job = response.json()

                    if response.status_code != 202 or not job.get("status_url"):
                        st.error("Réponse asynchrone inattendue de l'API.")
                    else:
                        status_url = (
                            f"{BASE_URL.rstrip('/')}/"
                            f"{job['status_url'].lstrip('/')}"
                        )

                        st.info(f"Commande envoyée · ID : {job['request_id']}")

                        progress = st.progress(0)
                        result = None

                        with st.spinner("L'agent travaille..."):
                            for attempt in range(120):
                                time.sleep(1)

                                poll = requests.get(
                                    status_url,
                                    headers=headers,
                                    timeout=10,
                                )

                                if poll.status_code == 404:
                                    st.error(
                                        "Commande introuvable ou expirée."
                                    )
                                    break

                                if poll.status_code == 403:
                                    st.error(
                                        "Vous n'avez pas accès au résultat de cette commande."
                                    )
                                    break

                                poll.raise_for_status()
                                result = poll.json()

                                current_status = result.get("status", "UNKNOWN")
                                progress.progress((attempt + 1) / 120)

                                if current_status != "RUNNING":
                                    break
                            else:
                                st.warning(
                                    "Délai dépassé. La commande peut encore être "
                                    "en cours côté serveur."
                                )
                                result = None

                        if result:
                            final_status = result.get("status")

                            if final_status in ("ERROR", "REJECTED"):
                                st.error(
                                    f"Commande {final_status} : "
                                    f"{result.get('detail', 'Aucun détail fourni.')}"
                                )
                                with st.expander("Détails"):
                                    st.json(result)

                            else:
                                st.success(
                                    f"Exécution #{result.get('execution_id', job['request_id'])}"
                                    f" — {final_status}"
                                )

                                if result.get("final_recommendation"):
                                    st.write(result["final_recommendation"])

                                if result.get("tx_hash"):
                                    st.caption(
                                        f"tx_hash : `{result['tx_hash']}` · "
                                        f"Vérifié on-chain : "
                                        f"{result.get('is_verified_on_chain')}"
                                    )

                                with st.expander("Réponse JSON complète"):
                                    st.json(result)

                                st.cache_data.clear()

            except requests.exceptions.Timeout:
                st.error("Délai de connexion dépassé pendant la communication avec l'API.")
            except requests.exceptions.RequestException as error:
                st.error(f"Erreur de communication avec l'API : {error}")

    st.markdown("---")
    st.markdown("**Dernières exécutions de l'agent (GraphQL)**")

    runs = graphql(
        "{ agentRuns(limit: 5) { threadId status triggerSource confidenceScore createdAt } }",
        token,
    )["agentRuns"]

    if not runs:
        st.caption("Aucune exécution de l'agent visible pour ce compte pour l'instant.")
    else:
        st.dataframe(runs)


@guarded
def panel_schedules(token: str):
    st.subheader("Validation des plannings de pompes")
    st.caption(
        "Consultez les propositions de l'agent et prenez une décision. "
        "Les permissions sont contrôlées par l'API."
    )

    headers = {"Authorization": f"Bearer {token}"}
    base_url = f"{BASE_URL.rstrip('/')}/api/v1/pump-schedules/"

    if st.button("Actualiser les plannings", key="refresh_schedules"):
        st.rerun()

    try:
        response = requests.get(
            base_url,
            params={"status": "PROPOSED"},
            headers=headers,
            timeout=15,
        )

        if response.status_code == 403:
            st.error("Accès refusé : vous ne pouvez pas consulter ces plannings.")
            return

        response.raise_for_status()
        data = response.json()

        # DRF peut retourner une liste ou un objet paginé.
        schedules = data.get("results", []) if isinstance(data, dict) else data

    except requests.exceptions.RequestException as error:
        st.error(f"Erreur lors du chargement des plannings : {error}")
        return

    if not schedules:
        st.info("Aucun planning proposé pour les nœuds visibles par ce compte.")
        return

    st.write(f"**{len(schedules)} planning(s) proposé(s)**")

    for schedule in schedules:
        schedule_id = schedule["id"]
        node_code = schedule.get("node_code", "Nœud inconnu")
        start = schedule.get("start", "Date inconnue")
        end = schedule.get("end", "Date inconnue")
        planned_kw = schedule.get("planned_kw", "N/A")

        with st.container(border=True):
            st.markdown(f"**Planning #{schedule_id} — {node_code}**")

            col1, col2 = st.columns(2)

            with col1:
                st.caption("Début")
                st.write(start)

            with col2:
                st.caption("Fin")
                st.write(end)

            st.write(f"Puissance prévue : **{planned_kw} kW**")

            col_approve, col_cancel = st.columns(2)

            with col_approve:
                approve_clicked = st.button(
                    "Approuver",
                    key=f"approve_schedule_{schedule_id}",
                    use_container_width=True,
                )

            with col_cancel:
                cancel_clicked = st.button(
                    "Annuler",
                    key=f"cancel_schedule_{schedule_id}",
                    use_container_width=True,
                )

            action_name = None

            if approve_clicked:
                action_name = "approve"
            elif cancel_clicked:
                action_name = "cancel"

            if action_name:
                try:
                    action_response = requests.post(
                        f"{base_url}{schedule_id}/{action_name}/",
                        headers=headers,
                        timeout=15,
                    )

                    if action_response.status_code == 403:
                        st.error(
                            "Action refusée : votre rôle ou votre gouvernorat "
                            "ne permet pas cette décision."
                        )

                    elif action_response.status_code == 409:
                        st.warning(
                            "Ce planning a déjà été décidé ou son créneau est terminé. "
                            "Actualisez la liste."
                        )
                        st.rerun()

                    elif action_response.status_code == 404:
                        st.warning("Planning introuvable. Actualisez la liste.")

                    else:
                        action_response.raise_for_status()

                        new_status = action_response.json().get("status", "MODIFIÉ")

                        if action_name == "approve":
                            st.success(f"Planning approuvé : {new_status}")
                        else:
                            st.success(f"Planning annulé : {new_status}")

                        st.rerun()

                except requests.exceptions.RequestException as error:
                    st.error(f"Erreur pendant la décision : {error}")



# ---------------------------------------------------------------------------
# Programme principal
# ---------------------------------------------------------------------------
try:
    token = get_token(username, PASSWORD)
except requests.exceptions.ConnectionError:
    st.error(f"Impossible de joindre {BASE_URL}. Le serveur Django tourne-t-il (port 8000) ?")
    st.stop()
except requests.exceptions.HTTPError as error:
    st.error(f"Connexion refusée pour {username} ({error}). Vérifiez le mot de passe dans .env.")
    st.stop()

st.success(f"Connecté en tant que {username}")

try:
    feeders = graphql(
        "{ feeders { id name governorate capacityKw nodes { nodeCode } } }", token
    )["feeders"]
except Exception as error:  # noqa: BLE001
    st.error(f"Erreur : {error}")
    st.stop()


tab_map, tab_load, tab_anomalies, tab_agent, tab_chain, tab_console, tab_schedules = st.tabs(
    [
        "Carte et feeders",
        "Charge d'un feeder",
        "Anomalies",
        "Agent",
        "Transactions on-chain",
        "Console de l'agent",
        "Validation des plannings",
    ]
)

with tab_map:
    panel_map(feeders, token)
with tab_load:
    panel_load(feeders, token)
with tab_anomalies:
    panel_anomalies(token)
with tab_agent:
    panel_agent(token)
with tab_chain:
    panel_chain(token)
with tab_console:
    panel_console(token)
with tab_schedules:
    panel_schedules(token)



if live_sse:
    snap = fetch_sse_snapshot(token)
    if snap:
        state_key = (
            snap.get("anomalies_count"),
            snap.get("latest_anomaly_id"),
            snap.get("agent_runs_count"),
            snap.get("latest_agent_run_id"),
            snap.get("latest_agent_run_status"),
        )
        st.sidebar.caption(
            f"SSE actif · Anomalies : {snap.get('anomalies_count')} · "
            f"Exécutions : {snap.get('agent_runs_count')}"
        )
        prev_key = st.session_state.get("sse_last_state")
        st.session_state["sse_last_state"] = state_key
        if prev_key is not None and prev_key != state_key:
            st.cache_data.clear()
            st.rerun()
    time.sleep(3)
    st.rerun()
