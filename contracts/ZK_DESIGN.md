# Rôle 5 : blockchain, preuve zero-knowledge d'origine verte et token carbone

Propriétaire : Rôle 5. Fichiers : `contracts/` et `agent/skills/zk_origin_prover.py`.

> **À retenir pour la soutenance.** Le contrat vérifie une **vraie preuve zero-knowledge** (Groth16, circuit
> circom) que `green_kwh <= quota_kwh`, sans recevoir `green_kwh`. Deux limites restent, et il faut les
> dire : (1) le **montant de tokens carbone**, public, révèle `green_kwh` à ~2 Wh près ; (2) la **cérémonie
> de mise en place** (trusted setup) a été faite en local par une seule personne. Détails en section 4.

## 1. Flux

```
prove_green_origin(node_code, period_start, period_end, green_kwh, quota_kwh)    agent/skills/zk_origin_prover.py
   ├─ refuse si green_kwh > quota_kwh, ou si GRID_EMISSION_FACTOR_KG_CO2_PER_KWH est absent
   └─ snarkjs (contracts/zk/prove.js, via Node ou Docker) : preuve Groth16 du circuit green_origin
        │  {"commitment_hash", "public_inputs" (dont "proof"), "private_opening", "carbon_credit"}
        ▼
settle_on_chain(commitment_hash, public_inputs)                                   contracts/web3_zk_client.py
   └─ TuniSovereignLedger.settleGreenOrigin(p, proof, bénéficiaire)
        └─ Groth16Verifier.verifyProof(...) ; si vrai : GreenOriginSettled + CarbonCreditMinted
        │  {"tx_hash", "block_number", "network_name", "is_verified", "onchain_receipt", "carbon_token", ...}
        ▼
verify_settlement_tx(tx_hash, expected_commitment)                                contracts/verify_tx.py (dashboard)
```

| Fichier | Rôle |
|---|---|
| `zk/green_origin.circom` | Le circuit (1 226 contraintes) |
| `zk/artifacts/` | Générateur de témoin (`.wasm`), clé de preuve (`.zkey`), clé de vérification : **commités** |
| `zk/prove.js` | Génère et vérifie une preuve (appelé par Python) |
| `zk/build.sh` | Compile le circuit, refait la cérémonie, exporte le vérificateur et les fixtures |
| `zk/gen_fixtures.js` | Génère `test/GreenOriginFixtures.sol` (vraies preuves pour les tests Foundry) |
| `zk/zk.ps1` | Lance Node dans le conteneur `node:20-alpine` (aucune installation sous Windows) |
| `Groth16Verifier.sol` | Vérificateur **généré par snarkjs** (ne pas modifier à la main) |
| `TuniSovereignLedger.sol` | Registre des règlements + token TSCO2 (1 unité = 1 g CO2 ; `decimals = 3`, donc 1 token = 1 kg) |
| `test/TuniSovereignLedger.t.sol` | 19 tests Foundry avec de vraies preuves, dont un fuzz (512 essais) |
| `zk_runner.py` | Exécute snarkjs depuis Python (Node local, sinon Docker) |
| `ledger_codec.py` | Encodages partagés avec le contrat (haché du nœud, clé de période, structures), sel |
| `carbon_credits.py` | CO2 évité, facteur lu dans l'environnement, refus si absent |
| `web3_zk_client.py` | `settle_on_chain`, déploiement automatique sur Anvil, idempotence |
| `verify_tx.py` | Vérification indépendante d'un `tx_hash` (fonction + ligne de commande) |
| `deploy_ledger.py` | Déploiement manuel, export des ABI (`--export`) |
| `abi/` | ABI + bytecode commités : pas besoin de compiler pour utiliser le client |
| `test_zk_pipeline.py` | 16 tests Python : circuit, prouveur, bout en bout sur Anvil |
| `forge.ps1` | Lance `forge` dans le conteneur Foundry |

## 2. Démarrage

Depuis la racine, `.venv` activé, Docker Desktop lancé :

```powershell
docker compose up -d anvil-blockchain          # Anvil sur http://localhost:8545 (chain 31337)
.\contracts\zk\zk.ps1 npm ci                   # une fois : installe snarkjs dans contracts/zk/node_modules
.\contracts\forge.ps1 test -vv                 # tests Solidity
python -m unittest contracts.test_zk_pipeline -v   # tests Python (~75 s : chaque preuve lance un conteneur)
```

Une preuve prend environ 3 s sous Windows (démarrage du conteneur Node compris). Avec Node installé
localement (ou `ZK_NODE_BIN`), il n'y a pas de conteneur à démarrer.

**Modifier le circuit** (rare, et cela change les clés) :

```powershell
.\contracts\zk\zk.ps1 sh build.sh              # circuit, cérémonie, Groth16Verifier.sol, fixtures
.\contracts\forge.ps1 test                     # le contrat doit accepter les nouvelles fixtures
python contracts\deploy_ledger.py --export     # met à jour contracts/abi/
```

Puis commiter ensemble `zk/artifacts/`, `Groth16Verifier.sol`, `test/GreenOriginFixtures.sol` et `abi/` :
une clé de preuve et un vérificateur de deux cérémonies différentes ne fonctionnent pas ensemble.

Le déploiement est **automatique sur Anvil** : Anvil perd son état à chaque redémarrage, donc
`settle_on_chain` redéploie le vérificateur et le contrat s'il ne les trouve plus (ordre de recherche :
`CONTRACT_ADDRESS`, puis `contracts/deployment.json`). Sur un autre réseau, rien n'est déployé automatiquement.

Variables d'environnement :

| Variable | Obligatoire | Rôle |
|---|---|---|
| `GRID_EMISSION_FACTOR_KG_CO2_PER_KWH` | **oui** | Facteur d'émission du réseau tunisien. Absent : `prove_green_origin` et `compute_carbon_credit` refusent de calculer |
| `AGENT_PRIVATE_KEY` | oui | Compte « operator » qui envoie les transactions ; sert aussi de secret pour le sel par défaut |
| `ZK_PROVER_PRIVATE_KEY` | non | Secret dont le sel est dérivé (recommandé : distinct de `AGENT_PRIVATE_KEY`) |
| `ZK_NODE_BIN` | non | Chemin de `node` ; sinon `node` du PATH, sinon Docker |
| `WEB3_RPC_URL` | non | Défaut `http://localhost:8545` |
| `CONTRACT_ADDRESS` | non | Adresse du contrat, si déjà déployé |
| `WEB3_NETWORK_NAME` | non | Nom du réseau écrit en base ; défaut selon la chaîne (`Foundry-Anvil-Local` pour 31337) |

## 3. Intégration

### Rôle 4 (agent) : écrire en base

```python
from agent.skills.zk_origin_prover import prove_green_origin
from contracts.web3_zk_client import settle_on_chain

preuve = prove_green_origin(node.node_code, debut.isoformat(), fin.isoformat(), green_kwh, quota_kwh)
public = dict(preuve["public_inputs"])
if node.owner.wallet_address:                      # facultatif : sinon les tokens vont au compte operator
    public["beneficiary"] = node.owner.wallet_address
resultat = settle_on_chain(preuve["commitment_hash"], public)

recu, _ = OnChainZKReceipt.objects.get_or_create(      # get_or_create : un nouvel essai renvoie le même tx_hash
    tx_hash=resultat["tx_hash"],
    defaults={"agent_execution": execution, **resultat["onchain_receipt"]},
)
reglement.zk_receipt = recu
reglement.save(update_fields=["zk_receipt"])
CarbonCredit.objects.get_or_create(settlement=reglement, defaults=preuve["carbon_credit"])
```

- `resultat["onchain_receipt"]` contient exactement les champs de `OnChainZKReceipt` (sauf `agent_execution`).
  `public_inputs_json` contient la preuve (`proof`) : un auditeur peut la revérifier plus tard.
- `preuve["carbon_credit"]` contient exactement les champs de `CarbonCredit` (sauf `settlement`).
  Les valeurs viennent de la sortie du circuit : la base et la blockchain concordent.
- **Ne jamais copier `preuve["private_opening"]` dans `public_inputs_json`.** Il n'est pas nécessaire de
  le stocker : le sel est re-dérivable (voir §5).
- Erreurs à traiter :
  - `EmissionFactorError` (facteur absent), `BoundViolationError` (green > quota) ;
  - `ZKProverUnavailable` (ni Node ni Docker, ou snarkjs non installé), `ZKProofError` ;
  - `ConnectionError` (Anvil arrêté), `PeriodAlreadySettledError` (période déjà réglée avec une autre valeur) ;
  - `LedgerError` (refus du contrat, message décodé, ex. `InvalidProof()`).
- Un nouvel essai identique ne crée **ni** double règlement **ni** double émission : la nouvelle preuve est
  différente (Groth16 est aléatoire) mais le commitment est le même, donc `already_settled = True` et le
  `tx_hash` d'origine est renvoyé.

Pour le CO2 seul (sans preuve ni blockchain) : `contracts.carbon_credits.compute_carbon_credit(green_kwh)`.

### Rôle 3 (dashboard) : vérifier un reçu

```python
from contracts.verify_tx import verify_settlement_tx
rapport = verify_settlement_tx(recu.tx_hash, expected_commitment=recu.zk_commitment_hash)
# rapport["is_verified"], rapport["checks"], rapport["settlement"], rapport["carbon_minted_g"], rapport["errors"]
```

Ligne de commande : `python contracts\verify_tx.py 0x<tx_hash> --commitment 0x<hash>` (code de sortie 0 si vérifié).

Le script ne lit pas la base, il relit la chaîne. Il contrôle :
- que la transaction a réussi et qu'elle vise le contrat ;
- qu'elle a émis `GreenOriginSettled`, et que les tokens émis correspondent ;
- que le contrat considère toujours le commitment comme réglé ;
- que **la preuve Groth16 contenue dans la transaction est valide** : il la revérifie avec le vérificateur
  du contrat, par un simple appel en lecture, sans Node ;
- si on le fournit, que le commitment est celui de la base.

Après un redémarrage d'Anvil, les anciens reçus ne sont plus vérifiables (la chaîne a été effacée) :
le rapport le dit au lieu de répondre « vérifié ».

## 4. Ce qui est vraiment « zero-knowledge », et ce qui ne l'est pas

| Propriété | Statut | Explication |
|---|---|---|
| Le contrat vérifie `green_kwh <= quota_kwh` | ✅ **prouvé** | Le circuit contraint `green_wh <= quota_wh`. Sans témoin qui satisfait les contraintes, aucune preuve valide n'existe (sauf si la cérémonie a été compromise). Testé : le circuit refuse `green > quota` même si on contourne le contrôle Python. |
| La preuve ne révèle ni `green_kwh` ni le sel | ✅ réel | Groth16 est zero-knowledge pour le témoin : la preuve (3 points de courbe) n'apprend rien de plus que les signaux publics. |
| Le commitment est bien formé | ✅ prouvé | `commitment = Poseidon(green_wh, nœud, début, fin, sel)` est contraint dans le circuit. |
| Le montant de tokens est juste | ✅ prouvé | `co2_grams = floor(green_wh × facteur / 1e6)` est contraint (division entière avec reste borné). On ne peut pas gonfler les crédits. |
| Le commitment cache `green_kwh` | ✅ réel (calculatoire) | Le sel secret est un élément aléatoire du corps BN254 (~254 bits) : sans lui, on ne peut pas tester les valeurs candidates. |
| Pas de débordement modulo p | ✅ prouvé | `Num2Bits` borne `green_wh` et `quota_wh` (40 bits), le facteur (32 bits), les dates (64 bits), le CO2 et le reste de la division. Sans cela, un `green_wh` « négatif » (p − 1) passerait la comparaison : testé. |
| `green_kwh` reste secret sur la chaîne | ❌ **non, dès que des tokens sont émis** | `co2_avoided_g` est un signal public (c'est le montant du token), et le facteur aussi. Donc `green_kwh ≈ co2_avoided_g / facteur`, à ~2 Wh près. La **preuve** est zero-knowledge, le **système** ne l'est pas pour cette valeur. Les entrées publiques le disent : `green_kwh_derivable_from_co2 = True`. |
| Cérémonie de confiance | ⚠️ **locale, un seul participant** | Celui qui lance `build.sh` pourrait, en principe, garder le « déchet toxique » et forger des preuves de fausses affirmations. L'entropie ne reste qu'en mémoire et n'est pas conservée, mais rien ne le prouve à un tiers. En production : cérémonie à plusieurs participants (dont un seul honnête suffit), ou fichier *powers of tau* public (Hermez/Perpetual Powers of Tau) pour la phase 1. |
| Identité du nœud cachée | ❌ non | `node_hash = keccak256("TOZ-001") mod r` se retrouve en essayant la dizaine de codes possibles. C'est un pseudonyme. Le `node_code` est aussi en clair dans `public_inputs_json`. |
| Quota, période, facteur cachés | ❌ non | Publics par conception (contrat d'interface). |
| Confidentialité vis-à-vis de l'opérateur | ❌ non | `CarbonCredit.green_kwh` est en clair dans PostgreSQL. La confidentialité visée concerne le registre public. |

### Pourquoi le montant des tokens révèle `green_kwh`

C'est une tension de fond, pas un bug : un token carbone **public** proportionnel aux kWh verts publie
forcément ces kWh. Le circuit n'y peut rien. Pistes, hors périmètre :

- montants de tokens chiffrés (soldes confidentiels à base d'engagements, type Zether ou Aztec) ;
- émission agrégée par coopérative et par mois (on révèle la somme, pas la valeur de chaque nœud) ;
- émission par tranches (ex. 10 kg), avec une sortie du circuit `floor(co2 / 10 000)` : fuite réduite à un
  intervalle d'environ 21 kWh.

### Autres hypothèses de sécurité

- **Clé de l'operator.** Seul l'operator peut soumettre (`onlyOperator`), ce qui empêche un tiers de rejouer
  une preuve vue dans le mempool avec un autre bénéficiaire. En local, c'est le compte n°0 d'Anvil, dont la
  clé est publique : acceptable sur Anvil, **pas sur un réseau de test public**.
- **Secret du sel.** Le sel est dérivé de `ZK_PROVER_PRIVATE_KEY` (sinon `AGENT_PRIVATE_KEY`). Si ce secret
  fuit, on peut retrouver `green_kwh` en essayant les valeurs, ce qui ne change rien en pratique puisque le
  montant de tokens la révèle déjà (voir plus haut). Il ne permet **pas** de forger des preuves.
- **Vérificateur figé.** L'adresse du vérificateur est `immutable` : l'operator ne peut pas le remplacer par
  un faux qui accepterait tout. Changer de circuit impose de redéployer le registre.
- **Défense en profondeur.** Le contrat vérifie aussi `co2_grams <= quota_wh × facteur`, ce qui est
  redondant avec le circuit mais borne les tokens émis même si la cérémonie était compromise.
- **Preuve altérée.** Une preuve dont un point n'est pas sur la courbe fait échouer le précompilé de pairing,
  qui consomme tout le gaz fourni. La transaction échoue quand même. Le client Python simule l'appel avant
  d'envoyer, donc il n'envoie jamais une telle transaction.

### Phrase pour la soutenance

« Le contrat vérifie une preuve Groth16 : la production verte respecte le quota, le commitment est bien formé
et les crédits carbone sont exactement production × facteur, sans que la production soit transmise. Deux
limites : le montant de crédits, public par nature, permet de recalculer la production ; et notre cérémonie
de mise en place est locale, donc à refaire à plusieurs participants avant toute mise en production. »

## 5. Schémas

```
green_wh   = round(green_kwh × 1000)                          (entier, Wh, < 2^40)
node_hash  = keccak256(utf8(node_code)) mod r                 (r = ordre du corps scalaire de BN254)
start, end = secondes Unix UTC (fuseau obligatoire dans l'ISO 8601)
factor_mg  = round(facteur_kg × 1e6)                          (mg CO2 / kWh, < 2^32)
salt       = HMAC-SHA256( SHA256("TSL-SALT-KEY-V1" ‖ secret),  abi.encode(node_hash, start, end, green_wh) ) mod r
commitment = Poseidon(green_wh, node_hash, start, end, salt)  (calculé dans le circuit)
co2_grams  = floor(green_wh × factor_mg / 1e6)                (calculé dans le circuit)
```

**Signaux publics**, dans l'ordre du circuit et de `TuniSovereignLedger.publicSignals` :
`[commitment, co2_grams, node_hash, start, end, quota_wh, factor_mg]`.

- **Poseidon plutôt que keccak** : une fonction de hachage « adaptée aux circuits », de quelques centaines
  de contraintes, contre environ 150 000 pour keccak. Le contrat ne recalcule jamais Poseidon : il reçoit le
  commitment comme signal public, garanti par la preuve.
- **Sel déterministe** : un nouvel essai donne le même commitment (règlement idempotent), et l'opérateur
  peut ré-ouvrir un commitment pour un auditeur à partir de `CarbonCredit.green_kwh` sans stocker le sel.
- **Ouverture sélective** : `verify_opening(commitment, public_inputs, green_wh, salt)`, dans
  `zk_origin_prover.py`, recalcule le commitment hors chaîne. Rien n'est envoyé à un nœud RPC.
- **Unicité** : un commitment ne sert qu'une fois, et une période `(node_hash, start, end)` n'est réglée
  qu'une fois (`PeriodAlreadySettled`).
- Le vérificateur refuse tout signal public ≥ r, ce qui empêche de rejouer une preuve avec un alias de
  `node_hash` (`node_hash + r`) : testé.

## 6. Crédits carbone

- `CO2 évité (kg) = kWh verts × GRID_EMISSION_FACTOR_KG_CO2_PER_KWH`.
- Sans la variable, ou avec une valeur invalide (non numérique, ≤ 0, > 2 kg/kWh, ce qui signale une saisie en
  grammes) : **refus** (`EmissionFactorError`). Aucune valeur par défaut dans le code.
- Tout est entier dans le circuit et le contrat : facteur en mg/kWh, tokens en grammes (arrondi inférieur).
  `CarbonCredit` reçoit les valeurs issues du circuit et le facteur réellement utilisé, comme le prévoit
  `docs/models.md` (le crédit reste reproductible si la variable change ensuite).
- Valeur du facteur : proposition du Rôle 1, 0,468 kg CO2/kWh (IEA) ou 0,483 (Electricity Maps 2025),
  **à valider par l'équipe** et à citer dans le README. Les tests utilisent 0,468 en interne, sans toucher au `.env`.
- Token : `transfer` et `retire` (un crédit retiré est consommé et ne peut plus être revendu, ce qui évite
  le double comptage). Pas d'`approve`/`transferFrom` : ERC-20 partiel.
