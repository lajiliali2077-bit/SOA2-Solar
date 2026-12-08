# Notes Rôle 5 : blockchain, preuve zero-knowledge d'origine verte, token carbone

Fichiers dont le Rôle 5 est propriétaire : `contracts/` et `agent/skills/zk_origin_prover.py`.
Documentation technique complète : `contracts/ZK_DESIGN.md`.

## Semaine 2 : stubs, contrat, preuve ZK et crédits carbone

### Anvil et outils
- Anvil est lancé par `docker compose up -d anvil-blockchain`. Rien n'est installé sous Windows. web3.py s'y connecte depuis le `.venv` (chain 31337).
- `forge` tourne dans le conteneur Foundry, via `.\contracts\forge.ps1` (par exemple `.\contracts\forge.ps1 test -vv`).
- circom et snarkjs tournent dans le conteneur `node:20-alpine`, via `.\contracts\zk\zk.ps1`. Le compilateur est circom2, la version WASM de circom : pas besoin de Rust. Avant la première utilisation, il faut lancer `.\contracts\zk\zk.ps1 npm ci` une fois.
- L'état d'Anvil est perdu à chaque redémarrage. `settle_on_chain` redéploie donc le vérificateur et le contrat tout seul quand il ne les trouve plus, sur Anvil uniquement.

### Stubs
- Les stubs de `prove_green_origin` (`agent/skills/zk_origin_prover.py`) et de `settle_on_chain` (`contracts/web3_zk_client.py`) ont été poussés sur la branche `hamrou` (commit 7af72c3). Ils respectent les signatures des contrats 2.3 et 2.4 et renvoient `"stub": True`.
- Le stub de `settle_on_chain` renvoie `network_name = "STUB-no-chain"` et `is_verified = False`, pour qu'un reçu de stub ne passe jamais pour vérifié.
- Les vraies versions remplacent ces stubs sans changer les signatures. Elles ajoutent seulement des clés au dictionnaire retourné.

### Circuit zero-knowledge (Groth16)
- Une première version reposait sur une attestation signée (ECDSA) : le contrat faisait confiance au prouveur. Elle a été **remplacée par un vrai circuit** : `contracts/zk/green_origin.circom`, 1 226 contraintes.
- Le circuit prouve, sans révéler les kWh verts ni le sel :
  - `commitment = Poseidon(green_wh, nœud, début, fin, sel)` ;
  - `green_wh <= quota_wh` ;
  - `co2_grams = floor(green_wh × facteur / 1e6)` : le montant de tokens est donc prouvé lui aussi.
- Les valeurs sont bornées en bits (`Num2Bits`), ce qui empêche les débordements modulo p. Sans ces bornes, un `green_wh` « négatif » passerait la comparaison ; c'est testé.
- `contracts/zk/build.sh` enchaîne la compilation, la cérémonie Groth16 (*powers of tau* puis phase 2), l'export de `contracts/Groth16Verifier.sol` et la génération des fixtures de test. Les artefacts (`.wasm`, `.zkey`, clé de vérification) sont commités : tout le monde prouve avec les mêmes clés que le vérificateur déployé.
- Python appelle snarkjs (`contracts/zk/prove.js`) par `contracts/zk_runner.py` : avec Node en local s'il existe, sinon via Docker. Une preuve prend environ 3 s sous Windows.
- Le sel est secret et dérivé d'une clé (`ZK_PROVER_PRIVATE_KEY`, sinon `AGENT_PRIVATE_KEY`). Un nouvel essai redonne donc le même commitment, ce qui rend le règlement idempotent.
- `verify_opening(...)` permet à un auditeur de vérifier hors chaîne une valeur révélée (ouverture sélective).

### Ce qui est zero-knowledge, et ce qui ne l'est pas (soutenance)
- **Prouvé** : la borne green ≤ quota, la bonne formation du commitment et le montant exact de CO2. La preuve ne révèle ni `green_kwh` ni le sel.
- **Limite 1** : le montant de tokens carbone est public, ce qui révèle `green_kwh` à environ 2 Wh près (CO2 / facteur). La preuve est zero-knowledge, mais le système ne l'est pas pour cette valeur. Chaque résultat porte `"green_kwh_derivable_from_co2": True`.
- **Limite 2** : la cérémonie a été faite en local par un seul participant. Celui-ci pourrait en théorie forger des preuves. Chaque résultat porte `"trusted_setup": "local-single-party"`.
- Le code du nœud haché se retrouve en essayant la dizaine de codes possibles : c'est un pseudonyme, pas un secret.
- Le tableau complet et une phrase prête pour la soutenance sont dans `contracts/ZK_DESIGN.md`, §4.

### Contrat TuniSovereignLedger.sol (réécrit pour le Track 7)
- Un règlement net-metering correspond à un commitment, enregistré avec le nœud (haché), la période, le quota, le CO2 évité et le facteur d'émission.
- Les tokens carbone TSCO2 (1 unité = 1 g de CO2 évité, `decimals = 3`, donc 1 token = 1 kg) ne sont émis que si trois contrôles passent :
  - **la preuve Groth16 est valide** (`Groth16Verifier.verifyProof`) ;
  - la borne publique CO2 ≤ quota × facteur est respectée (redondant avec le circuit : défense en profondeur) ;
  - le commitment et la période (nœud, début, fin) n'ont jamais été réglés.
- Sinon la transaction échoue avec une erreur explicite (`InvalidProof`, `BoundViolated`, `PeriodAlreadySettled`...).
- L'adresse du vérificateur est figée au déploiement (`immutable`) : l'operator ne peut pas la remplacer par un faux vérificateur.
- Événements : `GreenOriginSettled`, `CarbonCreditMinted`, `Transfer`, `CarbonCreditRetired`.
- Seul le compte « operator » (l'agent) peut soumettre un règlement. Le token se transfère (`transfer`) et se retire (`retire`) : un crédit retiré est consommé, ce qui évite le double comptage.

### Crédits carbone
- CO2 évité (kg) = kWh verts × `GRID_EMISSION_FACTOR_KG_CO2_PER_KWH`. Le facteur est lu dans `.env`.
- Il n'y a aucune valeur par défaut. Si la variable est absente, non numérique, ≤ 0 ou > 2 (signe d'une saisie en grammes), le calcul est refusé (`EmissionFactorError`).
- Tout est entier (facteur en mg/kWh, CO2 en g). Les valeurs prévues pour `CarbonCredit` sortent du circuit : la base et la blockchain disent exactement la même chose.
- Fonction autonome, sans preuve ni blockchain : `contracts.carbon_credits.compute_carbon_credit(green_kwh)`.

### Ce que renvoient les fonctions
- `prove_green_origin` renvoie :
  - `commitment_hash` ;
  - `public_inputs`, qui contient la preuve (`proof`, entiers en chaînes) ;
  - `private_opening`, à ne jamais stocker en public ;
  - `carbon_credit` : exactement les champs de `CarbonCredit`, sauf `settlement`.
- `settle_on_chain` renvoie :
  - `tx_hash`, `block_number`, `network_name`, `is_verified` (contrat 2.4) ;
  - `onchain_receipt` : exactement les champs de `OnChainZKReceipt`, sauf `agent_execution` ;
  - `carbon_token`, `contract_address`, `already_settled`.
- Un nouvel essai identique ne crée ni double règlement ni double émission : il renvoie le `tx_hash` d'origine avec `already_settled = True`.

### Vérification d'un tx_hash (pour le dashboard)
- `contracts/verify_tx.py` relit la blockchain, pas la base. Il contrôle :
  - la réussite de la transaction et le contrat visé ;
  - l'événement de règlement et les tokens émis ;
  - l'état actuel dans le contrat ;
  - **la validité de la preuve Groth16** : revérifiée par le vérificateur on-chain, par un simple appel en lecture, sans Node ;
  - en option, le commitment attendu (celui de la base).
- Usage : `verify_settlement_tx(tx_hash, expected_commitment)` en Python, ou `python contracts\verify_tx.py 0x<tx_hash> --commitment 0x<hash>`.

### Tests
- 19 tests Foundry (`.\contracts\forge.ps1 test`) avec de **vraies preuves** (`test/GreenOriginFixtures.sol`, générées par `build.sh`). Ils couvrent :
  - le vérificateur généré, le règlement nominal et le cas green = quota ;
  - chacun des 7 signaux publics modifié, la preuve altérée, une preuve valide pour une autre affirmation, un signal hors du corps (alias `+ r`) ;
  - le CO2 gonflé au-dessus et en dessous de la borne publique ;
  - le rejeu, la même période avec une autre valeur, le compte non autorisé, le transfert et le retrait ;
  - un fuzz de 512 essais : aucune modification de signal ne fait émettre de token.
- 16 tests Python (`python -m unittest contracts.test_zk_pipeline -v`, environ 75 s) :
  - facteur absent ou invalide ;
  - **circuit seul** : il refuse green > quota même si on contourne le contrôle Python, refuse les valeurs hors bornes, et arrondit le CO2 vers le bas ;
  - prouveur : pas de secret dans `public_inputs`, commitment déterministe et liant, ouverture sélective, entrées invalides ;
  - pipeline complet sur Anvil : règlement, vérification indépendante, nouvel essai, même période avec une autre valeur, entrées falsifiées refusées sans émission, bénéficiaire.

## Modifications attendues des autres rôles

> **État au 8 décembre** : faites. Node dans le `Dockerfile`, `.dockerignore` corrigé, contrats et `.env.example` à jour, facteur 0,468 validé (Rôle 1) ; `tunisovereign_skills.py` supprimé (Rôle 4) ; erreurs du Rôle 5 transmises en clair par MCP et `docs/mcp_tools.md` à jour (Rôle 2) ; vérification on-chain dans le dashboard avec « Non vérifiable » (Rôle 3) ; reçu, règlement et crédit carbone écrits par l'agent (Rôle 4). Origine de `green_kwh` et `quota_kwh` fixée : énergie de pompage déplacée vers le solaire, et `daily_quota_limit` de la coopérative. Le détail ci-dessous est conservé comme historique.

### Toute l'équipe
- **Valider le facteur d'émission** : 0,468 kg CO2/kWh (IEA) ou 0,483 (Electricity Maps 2025), proposés par le Rôle 1. Ensuite, chacun ajoute `GRID_EMISSION_FACTOR_KG_CO2_PER_KWH=<valeur>` dans son `.env`. Sans cette variable, `prove_green_origin` refuse de calculer et l'outil MCP renvoie une erreur.
- Une fois, après avoir récupéré la branche : `.\contracts\zk\zk.ps1 npm ci`, qui installe snarkjs dans `contracts/zk/node_modules`. Docker Desktop doit être lancé pour produire une preuve sans Node local.

### Rôle 1
- **`Dockerfile`** : l'image n'a pas Node, et `.dockerignore` exclut `node_modules/`. Sans modification, l'agent lancé dans Docker ne peut pas prouver (`ZKProverUnavailable`). Ajouter :
  ```dockerfile
  RUN apt-get update && apt-get install -y --no-install-recommends nodejs npm && rm -rf /var/lib/apt/lists/*
  # ... après COPY . .
  RUN cd contracts/zk && npm ci --omit=dev
  ```
- `docs/contrats_interfaces.md` :
  - passer `prove_green_origin` et `settle_on_chain` de « stub » à « réel » ;
  - signaler les clés ajoutées au retour : `private_opening` et `carbon_credit` pour la première ; `onchain_receipt`, `carbon_token` et `already_settled` pour la seconde.
- `.env.example` : ajouter `GRID_EMISSION_FACTOR_KG_CO2_PER_KWH` (avec sa source en commentaire) et, en option, `ZK_PROVER_PRIVATE_KEY` et `ZK_NODE_BIN`.
- `CONTRACT_ADDRESS` dans `.env.example` pointe vers l'adresse du premier déploiement sur un Anvil neuf. Il est désormais facultatif : le client vérifie que le contrat trouvé est bien la version Groth16, et sinon il redéploie sur Anvil.
- README : citer la source du facteur d'émission.
- `docs/models.md`, section « À confirmer : qui écrit quoi » : la répartition proposée convient au Rôle 5. Il fournit le calcul du CO2 et les champs prêts à écrire, et le Rôle 4 écrit en base.
- `agent/skills/tunisovereign_skills.py` contient encore l'ancien `ZKContractSettlementSkill` du Track 1 (faux tx_hash). À supprimer, ou à faire appeler les vraies fonctions par son propriétaire.

### Rôle 2
- `docs/mcp_tools.md` : passer `prove_green_origin` et `settle_on_chain` de « stub » à « réel ». Aucun changement de code : le serveur MCP importe déjà les bonnes fonctions.
- Traiter les nouvelles erreurs possibles :
  - `EmissionFactorError`, `BoundViolationError` ;
  - `ZKProverUnavailable` (ni Node ni Docker, ou snarkjs non installé), `ZKProofError` ;
  - `ConnectionError` (Anvil arrêté), `PeriodAlreadySettledError`, `LedgerError`.
- `prove_green_origin` prend environ 3 s (génération de la preuve) : prévoir un délai d'attente suffisant côté client MCP.

### Rôle 3
- Dashboard : afficher l'état de vérification de chaque `OnChainZKReceipt` avec `verify_settlement_tx(recu.tx_hash, expected_commitment=recu.zk_commitment_hash)`. On peut montrer `is_verified`, le détail de `checks` (dont `groth16_proof_valid`), le CO2 émis et les confirmations. Le dashboard n'a pas besoin de Node.
- Après un redémarrage d'Anvil, les anciens reçus ne sont plus vérifiables (chaîne effacée). Le rapport l'indique : prévoir un affichage « non vérifiable » plutôt qu'une erreur.

### Rôle 4
- Écrire en base à partir des dictionnaires retournés, avec `get_or_create` pour rester idempotent. L'exemple complet est dans `contracts/ZK_DESIGN.md`, §3.
  - `OnChainZKReceipt.objects.get_or_create(tx_hash=..., defaults={"agent_execution": execution, **resultat["onchain_receipt"]})` ;
  - `CarbonCredit.objects.get_or_create(settlement=reglement, defaults=preuve["carbon_credit"])` ;
  - relier `reglement.zk_receipt` au reçu.
- Ne jamais copier `private_opening` dans `public_inputs_json`. La preuve, elle, y est stockée (dans `proof`), ce qui permet de la revérifier plus tard.
- Facultatif : ajouter `public_inputs["beneficiary"] = node.owner.wallet_address` avant `settle_on_chain`, pour que les tokens aillent au propriétaire du nœud plutôt qu'au compte de l'agent.
- Fixer avec le Rôle 2 d'où viennent `green_kwh` (énergie exportée ? produite ?) et `quota_kwh` (`daily_quota_limit` de la coopérative ramené à la période ?).

## Semaine 3 : blockchain intégrée à l'agent

### Fait
- **Intégration avec l'agent** : la preuve Groth16 et le règlement on-chain sont appelés par l'agent via MCP. Le reçu est écrit avec `get_or_create` sur `tx_hash` (pas de doublon) ; `private_opening` n'est jamais stocké. Si la preuve ou la transaction échoue (Anvil arrêté, snarkjs absent, facteur manquant), l'exécution passe en `ESCALATED` avec la raison, et le planning reste proposé à l'auditeur.
- **Chaîne complète vérifiée** : `verify_tx.py` donne 7 contrôles sur 7 (dont `groth16_proof_valid` et `commitment_matches_db`) sur les transactions de l'agent : 7 décembre (Rôle 1, 14 040 g de TSCO2 ; Rôle 2 par HTTP, 10 296 g) et 8 décembre après la fusion de `mouin-final` (bloc 2798, règlement TOZ-001 et crédit carbone de 14,04 kg écrits en base).
- **Dans Docker** : l'image contient Node, la preuve est générée dans le conteneur (Rôle 1).
- **Persistance d'Anvil** (`--state` dans un volume) ajoutée par le Rôle 1 dans `docker-compose.yml` : les reçus restent vérifiables après un redémarrage.
- **Dashboard** : l'onglet « Transactions on-chain » (Rôle 3) utilise `verify_settlement_tx` et affiche « Non vérifiable » si la chaîne a été réinitialisée.
- **Tests** : 19 tests Foundry et 16 tests Python, tous verts (relancés le 8 décembre).

### Choix d'équipe : cérémonie locale, sans plusieurs participants
- La mise en place de Groth16 (*trusted setup*) reste faite en local, par une seule personne, et toute l'exécution (preuve, Anvil, vérification) reste locale et simple. Pas de cérémonie à plusieurs participants.
- Ce qu'est une cérémonie à plusieurs participants : chaque membre ajoute son propre secret aléatoire à la phase 2 (`snarkjs zkey contribute`), puis l'efface. Pour forger une preuve, il faudrait que tous trichent ensemble : un seul participant honnête suffit.
- Pourquoi on s'en passe : la démo tourne sur Anvil, une blockchain de test locale, et les tokens TSCO2 n'ont aucune valeur réelle. La limite reste assumée et documentée (`"trusted_setup": "local-single-party"`, `contracts/ZK_DESIGN.md`, §4).
- **Réponse de soutenance** : « La preuve est vraiment zero-knowledge, mais ses clés ont été générées par une seule personne. En production, on ferait une cérémonie à plusieurs participants pour qu'aucun membre seul ne puisse forger de preuve. Pour une démo locale sur Anvil, ce n'était pas nécessaire, et c'est documenté comme limite. »

### Non retenu pour ce projet
- **Émission par tranches** (ex. 10 kg, ou agrégée par coopérative et par mois) pour limiter ce que révèle le montant de tokens : la limite 1 reste documentée.
- **Séparation des clés** (secret du sel `ZK_PROVER_PRIVATE_KEY` distinct de l'operator) : inutile tant que tout reste sur Anvil avec ses comptes de test. À faire si la démo passait sur un réseau de test public (Polygon Amoy ou Arbitrum Sepolia).

## Semaine 4 (prévu)
- [ ] Démonstration du règlement on-chain pour la vidéo : preuve, transaction, tokens, vérification dans le dashboard.
- [ ] Partie blockchain et ZK des slides, avec le tableau « ce qui est zero-knowledge et ce qui ne l'est pas ».
- [ ] Préparer la réponse de défense sur la cérémonie locale (pourquoi elle suffit pour la démonstration, et sa limite).
- [ ] Captures d'écran de sa partie ; relecture de ce journal.

## À faire une fois, après récupération de la branche du Rôle 5
- Lancer `.\contracts\zk\zk.ps1 npm ci` depuis la racine du dépôt, avec Docker Desktop démarré. Cette commande installe snarkjs dans `contracts/zk/node_modules`. Sans elle, `prove_green_origin` échoue avec `ZKProverUnavailable`.
- Détails : `contracts/ZK_DESIGN.md`, §2.
