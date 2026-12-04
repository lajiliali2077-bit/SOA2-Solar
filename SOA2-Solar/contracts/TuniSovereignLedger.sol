// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// Vérificateur généré par snarkjs (contracts/Groth16Verifier.sol) pour le circuit contracts/zk/green_origin.circom.
interface IGroth16Verifier {
    function verifyProof(
        uint256[2] calldata pA,
        uint256[2][2] calldata pB,
        uint256[2] calldata pC,
        uint256[7] calldata pubSignals
    ) external view returns (bool);
}

/// @title TuniSovereignLedger (SolarSouk-STEG, Track 7)
/// @notice Registre des règlements net-metering et token carbone (g de CO2 évités).
///
/// Un règlement = un engagement Poseidon sur les données privées d'un nœud pour une période :
///     commitment = Poseidon(greenWh, nodeHash, periodStart, periodEnd, salt)
/// greenWh et salt ne sont JAMAIS envoyés au contrat. Une preuve Groth16 (zero-knowledge) établit que :
///   - le commitment est bien formé ;
///   - greenWh <= quotaWh ;
///   - co2Grams = floor(greenWh x facteur_mg / 1e6).
/// Les tokens carbone ne sont émis que si la preuve est valide, et une seule fois par commitment
/// et par période. Limites (montant public, cérémonie locale...) : contracts/ZK_DESIGN.md.
contract TuniSovereignLedger {
    // ------------------------------------------------------------------
    // Token carbone (ERC-20 partiel : pas d'approve/transferFrom)
    // 1 unité = 1 g de CO2 évité ; decimals = 3, donc 1 token affiché = 1 kg CO2.
    // ------------------------------------------------------------------
    string public constant name = "TuniSovereign Avoided CO2";
    string public constant symbol = "TSCO2";
    uint8 public constant decimals = 3;
    uint256 public totalSupply;
    uint256 public totalRetired;
    mapping(address => uint256) public balanceOf;

    // ------------------------------------------------------------------
    // Règlements
    // ------------------------------------------------------------------
    /// @dev Identifie le schéma de preuve (le client Python vérifie qu'il parle au bon contrat).
    bytes32 public constant SCHEME = keccak256("TSL-GREEN-ORIGIN-GROTH16-V1");

    struct PublicInputs {
        bytes32 commitment; // Poseidon(greenWh, nodeHash, periodStart, periodEnd, salt), élément du corps BN254
        bytes32 nodeHash; // keccak256(bytes(node_code)) mod r
        uint64 periodStart; // secondes Unix UTC
        uint64 periodEnd; // secondes Unix UTC, > periodStart
        uint256 quotaWh; // quota en Wh (public)
        uint256 co2Grams; // CO2 évité en g (sortie publique du circuit) = tokens émis
        uint256 emissionFactorMgPerKwh; // facteur d'émission en mg CO2 / kWh (0,468 kg -> 468000)
    }

    struct Proof {
        uint256[2] a;
        uint256[2][2] b; // ordre du précompilé (imaginaire, réel), comme le produit contracts/zk/prove.js
        uint256[2] c;
    }

    struct Settlement {
        bytes32 periodKey;
        bytes32 nodeHash;
        uint64 periodStart;
        uint64 periodEnd;
        uint256 quotaWh;
        uint256 co2Grams;
        uint256 emissionFactorMgPerKwh;
        address beneficiary;
        uint64 settledAt; // block.timestamp
        uint64 blockNumber;
    }

    /// Vérificateur figé au déploiement : l'operator ne peut pas le remplacer par un faux qui accepterait tout.
    IGroth16Verifier public immutable verifier;
    address public operator; // seul compte autorisé à soumettre (l'agent) ; administre aussi le contrat

    mapping(bytes32 => Settlement) public settlements; // commitment => règlement
    mapping(bytes32 => bytes32) public commitmentOfPeriod; // periodKey => commitment
    bytes32[] public commitments;

    // ------------------------------------------------------------------
    // Événements
    // ------------------------------------------------------------------
    event GreenOriginSettled(
        bytes32 indexed commitment,
        bytes32 indexed periodKey,
        bytes32 indexed nodeHash,
        uint64 periodStart,
        uint64 periodEnd,
        uint256 quotaWh,
        uint256 co2Grams,
        uint256 emissionFactorMgPerKwh,
        address beneficiary
    );
    event CarbonCreditMinted(bytes32 indexed commitment, address indexed beneficiary, uint256 co2Grams);
    event CarbonCreditRetired(address indexed holder, uint256 co2Grams, string reason);
    event Transfer(address indexed from, address indexed to, uint256 value);
    event OperatorChanged(address indexed previousOperator, address indexed newOperator);

    // ------------------------------------------------------------------
    // Erreurs
    // ------------------------------------------------------------------
    error NotOperator();
    error ZeroAddress();
    error EmptyCommitment();
    error InvalidPeriod();
    error InvalidEmissionFactor();
    error BoundViolated(uint256 co2Grams, uint256 maxCo2Grams);
    error CommitmentAlreadySettled(bytes32 commitment);
    error PeriodAlreadySettled(bytes32 periodKey, bytes32 existingCommitment);
    error InvalidProof();
    error InsufficientBalance();

    modifier onlyOperator() {
        if (msg.sender != operator) revert NotOperator();
        _;
    }

    constructor(IGroth16Verifier verifier_) {
        if (address(verifier_) == address(0)) revert ZeroAddress();
        verifier = verifier_;
        operator = msg.sender;
        emit OperatorChanged(address(0), operator);
    }

    // ------------------------------------------------------------------
    // Règlement + émission du token carbone
    // ------------------------------------------------------------------
    function settleGreenOrigin(PublicInputs calldata p, Proof calldata proof, address beneficiary)
        external
        onlyOperator
        returns (bytes32 periodKey)
    {
        if (beneficiary == address(0)) revert ZeroAddress();
        if (p.commitment == bytes32(0)) revert EmptyCommitment();
        if (p.periodEnd <= p.periodStart) revert InvalidPeriod();
        if (p.emissionFactorMgPerKwh == 0) revert InvalidEmissionFactor();

        // Redondant avec le circuit (qui prouve green <= quota et co2 = green x facteur), mais gratuit :
        // borne les tokens émis même si le circuit ou la cérémonie étaient compromis.
        uint256 maxCo2Grams = (p.quotaWh * p.emissionFactorMgPerKwh) / 1e6;
        if (p.co2Grams > maxCo2Grams) revert BoundViolated(p.co2Grams, maxCo2Grams);

        if (settlements[p.commitment].settledAt != 0) revert CommitmentAlreadySettled(p.commitment);
        periodKey = periodKeyOf(p.nodeHash, p.periodStart, p.periodEnd);
        bytes32 existing = commitmentOfPeriod[periodKey];
        if (existing != bytes32(0)) revert PeriodAlreadySettled(periodKey, existing);

        if (!verifier.verifyProof(proof.a, proof.b, proof.c, publicSignals(p))) revert InvalidProof();

        settlements[p.commitment] = Settlement({
            periodKey: periodKey,
            nodeHash: p.nodeHash,
            periodStart: p.periodStart,
            periodEnd: p.periodEnd,
            quotaWh: p.quotaWh,
            co2Grams: p.co2Grams,
            emissionFactorMgPerKwh: p.emissionFactorMgPerKwh,
            beneficiary: beneficiary,
            // uint64 suffit : 2^64 secondes ou blocs dépassent de loin toute échéance réaliste.
            // forge-lint: disable-next-line(unsafe-typecast)
            settledAt: uint64(block.timestamp),
            // forge-lint: disable-next-line(unsafe-typecast)
            blockNumber: uint64(block.number)
        });
        commitmentOfPeriod[periodKey] = p.commitment;
        commitments.push(p.commitment);

        emit GreenOriginSettled(
            p.commitment,
            periodKey,
            p.nodeHash,
            p.periodStart,
            p.periodEnd,
            p.quotaWh,
            p.co2Grams,
            p.emissionFactorMgPerKwh,
            beneficiary
        );

        if (p.co2Grams > 0) {
            totalSupply += p.co2Grams;
            balanceOf[beneficiary] += p.co2Grams;
            emit Transfer(address(0), beneficiary, p.co2Grams);
            emit CarbonCreditMinted(p.commitment, beneficiary, p.co2Grams);
        }
    }

    // ------------------------------------------------------------------
    // Vues (reproduites à l'identique en Python : contracts/ledger_codec.py)
    // ------------------------------------------------------------------
    /// Ordre des signaux publics du circuit : sorties (commitment, co2) puis entrées publiques.
    function publicSignals(PublicInputs calldata p) public pure returns (uint256[7] memory s) {
        s[0] = uint256(p.commitment);
        s[1] = p.co2Grams;
        s[2] = uint256(p.nodeHash);
        s[3] = p.periodStart;
        s[4] = p.periodEnd;
        s[5] = p.quotaWh;
        s[6] = p.emissionFactorMgPerKwh;
    }

    function periodKeyOf(bytes32 nodeHash, uint64 periodStart, uint64 periodEnd) public pure returns (bytes32) {
        return keccak256(abi.encode(nodeHash, periodStart, periodEnd));
    }

    function isSettled(bytes32 commitment) external view returns (bool) {
        return settlements[commitment].settledAt != 0;
    }

    function settlementCount() external view returns (uint256) {
        return commitments.length;
    }

    // ------------------------------------------------------------------
    // Token : transfert et retrait (un crédit retiré est consommé, il ne peut plus être revendu)
    // ------------------------------------------------------------------
    function transfer(address to, uint256 amount) external returns (bool) {
        if (to == address(0)) revert ZeroAddress();
        if (balanceOf[msg.sender] < amount) revert InsufficientBalance();
        balanceOf[msg.sender] -= amount;
        balanceOf[to] += amount;
        emit Transfer(msg.sender, to, amount);
        return true;
    }

    function retire(uint256 amount, string calldata reason) external {
        if (balanceOf[msg.sender] < amount) revert InsufficientBalance();
        balanceOf[msg.sender] -= amount;
        totalSupply -= amount;
        totalRetired += amount;
        emit Transfer(msg.sender, address(0), amount);
        emit CarbonCreditRetired(msg.sender, amount, reason);
    }

    // ------------------------------------------------------------------
    // Administration
    // ------------------------------------------------------------------
    function setOperator(address newOperator) external onlyOperator {
        if (newOperator == address(0)) revert ZeroAddress();
        emit OperatorChanged(operator, newOperator);
        operator = newOperator;
    }
}
