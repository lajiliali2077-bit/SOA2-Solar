# API REST : SolarSouk-STEG (Rôle 2)

Référence des points d'accès pour les autres rôles (dashboard, README, slides). Code : `backend/tunisovereign_core/api_rest.py` ; règles de visibilité : `permissions.py`.
État au 8 décembre 2026 (Semaine 4).

## Conventions

- Base : `http://localhost:8000` (`http://web:8000` depuis un conteneur).
- JWT obligatoire sauf inscription et connexion : en-tête `Authorization: Bearer <access>`. Jeton d'accès valable 30 min, refresh 1 jour.
- Codes : 200 lu · 201 créé · 202 accepté (commande asynchrone) · 400 demande invalide · 401 pas connecté · 403 connecté mais interdit (rôle, ou objet hors de son périmètre) · 404 introuvable · 405 méthode non prévue · 409 conflit d'état (planning déjà décidé ou terminé) · 422 facture impossible (aucun tarif) · 429 trop de commandes (en-tête `Retry-After`) · 503 agent indisponible.
- Listes paginées : `{"count", "next", "previous", "results"}`, 50 par page.
- Horodatages en UTC (ISO 8601). Argent en millimes entiers.

## Qui voit quoi

| Ressource | `COOP_MEMBER` | `REGIONAL_AUDITOR` | `NATIONAL_ADMIN`, `AGENT_SERVICE` |
|---|---|---|---|
| Nœuds, mesures, facture | ses nœuds | son gouvernorat | tout |
| Coopératives | via ses nœuds | son gouvernorat | tout |
| Anomalies | celles de ses nœuds (pas les surcharges de feeder) | son gouvernorat | tout ; écriture (POST) |
| Plannings de pompes, règlements | ceux de ses nœuds | son gouvernorat | tout |
| Décider d'un planning (approve, cancel) | ❌ 403 | son gouvernorat | admin ✅ ; agent ❌ (il ne valide pas ses propres propositions) |
| Reçus on-chain | ceux des règlements de ses nœuds | son gouvernorat, et les exécutions de l'agent qu'il voit | tout |
| Commande darija (agent) | ❌ 403 | son gouvernorat uniquement, qu'il doit citer | ✅ |
<<<<<<< HEAD
=======

Cette matrice est vérCette matrice est vérifiée automatiquement, point d'accès par point d'accès et rôle par rôle : `test_api_matrix.py`.ifiée automatiquement, point d'accès par point d'accès et rôle par rôle : `test_api_matrix.py`.
>>>>>>> 6814df5 (Role 3: integration API, tests et dashboard)

Les mêmes règles sont des fonctions réutilisables par GraphQL : `nodes_visible_to`, `feeders_visible_to`, `cooperatives_visible_to`, `readings_visible_to`, `anomalies_visible_to`, `agent_runs_visible_to`, `pump_schedules_visible_to`, `settlements_visible_to`, `receipts_visible_to`.

## Points d'accès

| Méthode et adresse | Filtres ou corps | Remarques |
|---|---|---|
| `POST /api/auth/register/` | `username`, `password`, `email`, `governorate`, `wallet_address` (facultatif, `0x` + 40 caractères hexadécimaux) | Rôle toujours `COOP_MEMBER` |
| `POST /api/auth/login/` | `username`, `password` | Renvoie `access` et `refresh` ; le jeton contient `role`, `governorate` et `wallet_address` (`null` si absent), comme l'exige l'énoncé (§ 2.2) |
| `POST /api/auth/refresh/` | `refresh` | Nouveau `access` |
| `GET /api/v1/nodes/`, `/<id>/` | | |
| `GET /api/v1/nodes/<id>/bill/` | `start`, `end` (ISO, `end` exclu, ≤ 366 jours) | Facture en millimes par tranche (heure locale UTC+1) |
| `GET /api/v1/cooperatives/`, `/<id>/` | | |
| `GET /api/v1/telemetry/`, `/<id>/` (nom de l'énoncé) et `/api/v1/readings/` (même ressource) | `node`, `metric_type`, `from`, `to`, `page_size` (≤ 500) | `is_injected_anomaly` jamais exposé |
| `GET /api/v1/tariffs/`, `/<id>/` | | Lecture pour tout utilisateur connecté |
| `GET`, `POST /api/v1/anomalies/`, `GET /<id>/` | | POST : admin et agent |
| `POST /api/v1/darja-intent/` | `{"text": "..."}` ou `{"message": "..."}` (≤ 2000 caractères) ; `?async=true` pour la version asynchrone | Lance l'agent ; voir ci-dessous. Limite : 10 commandes par minute et par utilisateur (`DARJA_INTENT_RATE`) |
| `GET /api/v1/darja-intent/<request_id>/` | | État d'une commande asynchrone (auteur, admin ou agent) |
| `GET /api/v1/pump-schedules/`, `/<id>/` | `node`, `status` (`PROPOSED`, `APPLIED`, `CANCELLED`), `agent_execution`, `from`, `to` (sur le début du créneau) | Créneaux proposés par l'agent |
| `POST /api/v1/pump-schedules/<id>/approve/` | | `PROPOSED` → `APPLIED` ; 409 si déjà décidé ou créneau terminé |
| `POST /api/v1/pump-schedules/<id>/cancel/` | | `PROPOSED` → `CANCELLED` ; 409 si déjà décidé |
| `GET /api/v1/settlements/`, `/<id>/` | `node`, `status` (`PENDING`, `SETTLED`, `FAILED`) | Avec `carbon_credit` et `tx_hash` |
| `GET /api/v1/zk-receipts/`, `/<id>/` | `verified` (`true`/`false`), `tx_hash`, `node` | Preuve Groth16 dans `public_inputs_json` ; `private_opening` jamais stocké |

## `POST /api/v1/darja-intent/`

Appelle `run_agent_from_text(text)` (Rôle 4) et répond **quand l'exécution est terminée** : environ 20 s à 1 min pour un décalage de pompes. Le client doit attendre **au moins 120 s**.

```json
{
  "execution_id": 2, "thread_id": "darja-ec6e50434b89", "trigger_source": "Darja_Voice",
  "status": "COMPLETED", "transcript": "7arrek el pompe TOZ-002 fi Tozeur lil 9ayla",
  "intent": "SHIFT_PUMPS", "governorate": "TOZEUR", "node_code": "TOZ-002",
  "confidence_score": 0.9, "retry_count": 0,
  "skills_executed": ["DarjaDialectParserSkill", "IrradianceAndLoadForecasterSkill", "..."],
  "mcp_tools_invoked": [{"tool": "forecast_peak_load", "mode": "mcp"}, "..."],
  "final_recommendation": "Décaler 2 pompe(s) dans la fenêtre solaire : pointe prévue 98.3 % -> 40.5 % ...",
  "pump_schedules": [{"node_code": "TOZ-001", "start": "2026-12-08T10:00:00Z", "end": "2026-12-08T12:00:00Z",
                      "planned_kw": 15.0, "status": "PROPOSED"}],
  "tx_hash": "0x7d10...", "is_verified_on_chain": true, "created_at": "2026-12-07T21:57:02Z"
}
```

- `status` peut être `COMPLETED`, `ESCALATED` (raison dans `final_recommendation`) ou `FAILED` : la réponse reste 201, car l'exécution a bien été créée.
- `tx_hash` est `null` pour un `STATUS_QUERY`, une escalade, ou une période déjà réglée par une exécution précédente.
- 403 si un auditeur cite un autre gouvernorat que le sien ; 400 s'il n'en cite aucun (ni nom, ni code de nœud), car le LLM pourrait alors en compléter un autre. Contrôle fait par les règles du parseur darija, avant de lancer l'agent.

### Version asynchrone (Semaine 4)

Pour ne pas bloquer le client pendant que l'agent travaille :

```
POST /api/v1/darja-intent/?async=true   {"text": "..."}
→ 202 {"request_id": "ee17...", "status": "RUNNING", "status_url": "/api/v1/darja-intent/ee17.../"}

GET /api/v1/darja-intent/ee17.../        (toutes les 1 à 2 s)
→ {"status": "RUNNING"} puis le même résumé que la version synchrone (COMPLETED, ESCALATED, FAILED),
  ou {"status": "REJECTED"} (commande refusée par l'agent) / {"status": "ERROR"} (agent indisponible)
```

Le résultat est gardé 1 heure dans le cache Django (mémoire du processus `web`). Essai réel : 202 en 3 s, résultat `COMPLETED` après 8 s.

## Exemple (PowerShell)

```powershell
$login = Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/auth/login/ -ContentType "application/json" -Body '{"username":"auditeur_tozeur","password":"<SEED_USER_PASSWORD>"}'
$h = @{ Authorization = "Bearer " + $login.access }
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/v1/darja-intent/ -Headers $h -ContentType "application/json" -Body '{"text":"7arrek el pompe TOZ-002 fi Tozeur lil 9ayla"}' -TimeoutSec 180
Invoke-RestMethod -Uri "http://localhost:8000/api/v1/pump-schedules/?status=PROPOSED" -Headers $h
```

## Pour le Rôle 4 : écrire un règlement

`billing.settlement_amounts(node, start, end)` renvoie les montants avec **les noms exacts des champs** de `NetMeteringSettlement` (la contrainte `net = import - export` est respectée) ; `billing.period_is_complete(node, start, end)` dit si toutes les mesures de la période sont arrivées.

```python
from tunisovereign_core.billing import period_is_complete, settlement_amounts

reglement, _ = NetMeteringSettlement.objects.update_or_create(
    node=node, period_start=debut, period_end=fin,
    defaults={**settlement_amounts(node, debut, fin),
              "status": "SETTLED" if period_is_complete(node, debut, fin) else "PENDING"},
)
```

Période planifiée (lendemain) : montants à 0 et `PENDING` ; le même appel, relancé quand les mesures sont arrivées, met la ligne à jour sans doublon.

**Recalcul automatique (Semaine 4).** La commande `python manage.py refresh_settlements` (`--dry-run` pour essayer sans écrire) recalcule les règlements `PENDING` dont la période est terminée, et les passe en `SETTLED` quand toutes les mesures sont là. Elle ne crée jamais de règlement : la création reste au Rôle 4.
