# Notes Rôle 2 (Mohamed), incrément 1

- **Authentification** : JWT (simplejwt) avec 3 routes (register, login, refresh). Le rôle et le gouvernorat sont dans le jeton. L'inscription force toujours COOP_MEMBER, pour que personne ne puisse s'attribuer un rôle administrateur.
- **Permissions** : deux niveaux dans permissions.py. Les classes DRF refusent un rôle sur une adresse (403). Les fonctions xxx_visible_to(user) définissent ce que chacun a le droit de voir : une seule source de vérité, utilisée par les listes, les détails et réutilisable par GraphQL.
- **Choix** : un objet hors du périmètre de la personne donne 403, une personne non connectée donne 401. Un membre accède à sa coopérative et à son feeder uniquement à travers les nœuds qu'il possède, car les modèles n'ont pas de lien direct utilisateur-coopérative.
- **Tests** : 27 tests automatiques (10 d'authentification, 17 de permissions), exécutés sur PostgreSQL.
- **MCP** : serveur SolarGridMCP (SDK mcp 2.3.0, classe MCPServer, transport stdio) avec 6 outils. Tant qu'un coéquipier n'a pas livré sa fonction, un stub marqué "stub": true prend le relais. Aucun print() dans le serveur, car stdout est le canal du protocole.


## Incrément 2

- **Mesures de compteur** : GET /api/v1/readings/ avec filtres (node, metric_type, from, to), pagination (50 par page, page_size jusqu'à 500), tri du plus récent au plus ancien, et seulement les mesures des nœuds que la personne a le droit de voir. L'étiquette is_injected_anomaly du simulateur n'est pas exposée : c'est une vérité terrain qui ne doit pas sortir.
- **Tarifs** : GET /api/v1/tariffs/ en lecture seule pour tout utilisateur connecté (données de référence, pas des données personnelles).
- **Facture** : GET /api/v1/nodes/<id>/bill/?start=...&end=... Chaque mesure (puissance en kW sur 15 minutes) devient une énergie (x 0,25 h), classée import ou export, puis rangée dans sa tranche selon l'heure locale (UTC+1). La tranche de nuit 22h-6h est gérée par la règle « heure >= début OU heure < fin ».
- **Argent** : calcul en Decimal, arrondi une seule fois par ligne (demi vers le haut) en millimes entiers ; le total est la somme des lignes, donc la facture tombe juste. Un net négatif signifie que la personne est créditée.
- **Robustesse** : aucun tarif applicable donne une erreur 422 explicite (jamais un 0 silencieux) ; dates invalides ou période de plus d'un an donnent 400 ; nœud d'un autre donne 403. 31 tests automatiques (calcul et adresses).
