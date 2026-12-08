"""
Exemple de client MCP : lance le serveur SolarGridMCP en sous-processus, liste ses outils et ses
ressources, lit les ressources, puis appelle les outils dans l'ordre de la chaîne de l'agent :
état du feeder -> prévision -> optimisation des pompes -> preuve ZK -> règlement on-chain.

Lancer depuis la racine du projet (.venv activé ; base et Anvil lancés :
docker compose up -d db anvil-blockchain) :
    python mcp_server\\client_example.py

Sert de modèle au Rôle 4 : l'agent peut appeler les outils exactement comme ici.
"""
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

SERVEUR = Path(__file__).resolve().parent / "solargrid_mcp.py"
RACINE = SERVEUR.parent.parent


async def appeler(client, nom, arguments):
    resultat = await client.call_tool(nom, arguments)
    texte = json.dumps(arguments, ensure_ascii=False)
    print(f"\n--- {nom}({texte if len(texte) <= 150 else texte[:150] + ' …'}) ---")
    if resultat.is_error:
        print("ERREUR :", resultat.content[0].text)
        return None
    donnees = resultat.structured_content
    print(json.dumps(donnees, indent=2, ensure_ascii=False)[:700])
    return donnees


async def lire(client, uri):
    resultat = await client.read_resource(uri)
    donnees = json.loads(resultat.contents[0].text)
    print(f"\n--- ressource {uri} ---")
    print(json.dumps(donnees, indent=2, ensure_ascii=False)[:500])
    return donnees


async def main():
    # env complet : sans DATABASE_URL (Docker, pas de .env), Django ne démarre pas dans le serveur
    parametres = StdioServerParameters(command=sys.executable, args=[str(SERVEUR)], cwd=str(RACINE),
                                       env=dict(os.environ))
    async with Client(parametres) as client:
        outils = await client.list_tools()
        print("Outils disponibles :", [o.name for o in outils.tools])
        ressources = await client.list_resources()
        modeles = await client.list_resource_templates()
        print("Ressources :", [str(r.uri) for r in ressources.resources],
              "+ modèles :", [m.uri_template for m in modeles.resource_templates])

        # 1. Ressources : le contexte que l'agent lit avant d'agir
        reseau = await lire(client, "solargrid://network/feeders")
        await lire(client, "solargrid://tariffs")
        await lire(client, "solargrid://anomalies/critical/tozeur")
        feeder_id = next(f["feeder_id"] for f in reseau["feeders"] if f["governorate"] == "TOZEUR")

        # 2. Outils, dans l'ordre de la chaîne de l'agent
        await appeler(client, "get_feeder_status", {"feeder_id": feeder_id})
        prevision = await appeler(client, "forecast_peak_load", {"feeder_id": feeder_id, "horizon_hours": 24})
        if prevision:
            await appeler(client, "optimize_pump_schedule", {"feeder_id": feeder_id, "forecast": prevision})
        preuve = await appeler(
            client,
            "prove_green_origin",
            {"node_code": "TOZ-001", "period_start": "2026-11-01T00:00:00Z", "period_end": "2026-11-02T00:00:00Z",
             "green_kwh": 40.0, "quota_kwh": 120.0},
        )
        if preuve:
            await appeler(client, "settle_on_chain",
                          {"commitment_hash": preuve["commitment_hash"], "public_inputs": preuve["public_inputs"]})

        # 3. Erreur prévue : message clair côté client (is_error = True)
        await appeler(client, "get_feeder_status", {"feeder_id": 99999})


if __name__ == "__main__":
    asyncio.run(main())