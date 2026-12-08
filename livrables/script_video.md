# Script de la vidéo de démonstration (8 à 9 minutes)

Format demandé : `.mp4`, 5 à 10 minutes. Enregistrement d'écran avec voix (OBS Studio, ou la Xbox Game Bar de Windows : `Win + Alt + R`). Rédigé par le Rôle 1 ; chaque rôle enregistre sa voix sur son segment.

## Avant d'enregistrer (5 minutes, hors vidéo)

```powershell
docker compose down -v                 # repart d'une base et d'une chaîne vides (efface aussi n8n)
docker compose up -d --build           # 8 services : db, redis, anvil, init, web, grpc, dashboard, n8n
```

- Telegram : `.\workflows\configurer_telegram.ps1 -Token "<jeton du bot>"` (identifiant n8n, workflow publié, alerte de test). Ouvrir la conversation « SolarSouk STEG Alerts » (@solarsouk_bot) sur Telegram.
- Présentation : `livrables/SolarSouk-STEG_Track7_slides.pdf` (22 slides), en plein écran.
- Ouvrir à l'avance : un terminal (police agrandie), le dashboard `http://localhost:8501`, `docs/uml.md` dans VS Code.
- Le `.env` doit contenir `GROQ_API_KEY` et `TELEMETRY_HMAC_KEY`.

## Déroulé

| Temps | Rôle | À l'écran | À dire (idée) |
|---|---|---|---|
| 0:00–0:40 | 1 | Slide 2 (problème), puis slide 5 (architecture) | Coupures d'été dues au pompage du soir ; seuil de 92 % ; 8 services lancés par une seule commande |
| 0:40–2:00 | 1 | Terminal : `docker compose run --rm simulate` | 33 600 paquets **signés HMAC** en un seul flux gRPC ; détection : 42 surcharges, 202 anomalies de nœud ; l'agent part sur l'incident CRITICAL de Tozeur |
| 2:00–2:30 | 1 | Terminal : `python grpc_service/test_audit_client.py` (dans le conteneur `grpc`) | Audit urgent à la demande : TOZ-001 `COMPLETED` avec son `tx_hash` ; KEB-001 et XXX-999 refusés |
| 2:30–4:00 | 4 | Dashboard, onglet « Agent » | Graphe LangGraph, 4 outils via MCP, pointe 98,3 % → 40,5 %, explication du LLM contrôlée ; montrer aussi un cas `ESCALATED` (« el pompe ma te5demch ») |
| 4:00–5:00 | 2 | Requête `POST /api/v1/darja-intent/` (PowerShell, voir `docs/api_rest.md`), puis `GET /api/v1/settlements/`, puis slide 17 | Commande en darija → agent réel → `tx_hash` ; un auditeur d'un autre gouvernorat reçoit 403 ; l'IA propose, l'humain valide (`approve`) |
| 5:00–6:15 | 5 | `docker compose exec web python contracts/demo_onchain.py --latest` (reçu de l'agent : base, puis chaîne), puis onglet « Transactions on-chain », puis slide 13 | Ce que l'agent a écrit (reçu, règlement, crédit de 14,04 kg) ; vérification qui ne lit pas la base : preuve Groth16 revérifiée par le contrat, 7 contrôles sur 7, 14 040 g de TSCO2 ; ce qui est zero-knowledge et ce qui ne l'est pas (les 14 040 g publics redonnent 30 kWh) |
| *(option, +30 s)* | 5 | `docker compose exec web python contracts/demo_onchain.py --full` | Fraude : CO₂ doublé avec la même preuve → `InvalidProof`, aucun token émis ; nouvel essai → même `tx_hash`, pas de double émission |
| 6:15–7:30 | 3 | Onglets « Carte », « Charge d'un feeder », « Anomalies » avec le mode temps réel (SSE) ; changer de compte (membre, auditeur, admin) ; message Telegram reçu, puis slide 18 | GraphQL et SSE filtrés par rôle ; seuil de 92 % ; alerte CRITICAL envoyée par n8n, LOW filtrée |
| 7:30–8:30 | 1 | Slide 19 (328 tests), slide 20 (barème), slide 21 (limites) | Tests rejoués, limites assumées, merci |

## Commandes prêtes à copier

```powershell
docker compose run --rm simulate
docker compose exec grpc python grpc_service/test_audit_client.py
docker compose exec -w /app/backend web python manage.py shell -c "from tunisovereign_core.models import OnChainZKReceipt as R; [print(r.tx_hash, r.zk_commitment_hash) for r in R.objects.all()]"
docker compose exec web python contracts/verify_tx.py 0x<tx_hash> --commitment 0x<commitment>
docker compose exec web python contracts/demo_onchain.py --latest   # Rôle 5 : dernier reçu de l'agent, récit prêt à filmer
docker compose exec web python contracts/demo_onchain.py --full     # Rôle 5 : fraude refusée, règlement, 7/7, nouvel essai
```

Dans Git Bash, préfixer les commandes qui contiennent `-w /app/...` par `MSYS_NO_PATHCONV=1`.

## Points d'attention

- Chaque exécution de l'agent prend 20 s à 1 min : couper au montage plutôt que de laisser un écran figé.
- Un second passage sur la même période réutilise le reçu existant (même commitment) : c'est normal, et `TriggerUrgentAudit` renvoie bien ce `tx_hash`.
- Ne jamais filmer le `.env`, la clé Groq ou le jeton Telegram.
- Exporter en `.mp4` (H.264), 1080p, nommé `SolarSouk-STEG_Track7_demo.mp4`, et le placer dans `livrables/` avant de lancer `livrables/make_archive.ps1`.
