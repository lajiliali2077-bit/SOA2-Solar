// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {TuniSovereignLedger, IGroth16Verifier} from "../TuniSovereignLedger.sol";
import {Groth16Verifier} from "../Groth16Verifier.sol";
import {GreenOriginFixtures as F} from "./GreenOriginFixtures.sol";

/// Sous-ensemble des cheatcodes Foundry (évite de dépendre de forge-std, donc de `forge install`).
interface Vm {
    function prank(address sender) external;
    function expectRevert(bytes calldata revertData) external;
    function expectRevert(bytes4 selector) external;
    function expectEmit(bool checkTopic1, bool checkTopic2, bool checkTopic3, bool checkData) external;
}

/// Tests avec de VRAIES preuves Groth16 (test/GreenOriginFixtures.sol, généré par contracts/zk/build.sh).
contract TuniSovereignLedgerTest {
    Vm constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));
    uint256 constant FIELD_R = 21888242871839275222246405745257275088548364400416034343698204186575808495617;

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

    address constant COOP = address(0xC0091);

    TuniSovereignLedger ledger;
    Groth16Verifier verifier;

    function setUp() public {
        verifier = new Groth16Verifier();
        ledger = new TuniSovereignLedger(IGroth16Verifier(address(verifier))); // le test est l'operator
    }

    // ---------------------------------------------------------------- helpers
    function _assertEq(uint256 a, uint256 b, string memory what) internal pure {
        require(a == b, what);
    }

    function _inputs(uint256[7] memory s) internal pure returns (TuniSovereignLedger.PublicInputs memory) {
        return TuniSovereignLedger.PublicInputs({
            commitment: bytes32(s[0]),
            co2Grams: s[1],
            nodeHash: bytes32(s[2]),
            periodStart: uint64(s[3]),
            periodEnd: uint64(s[4]),
            quotaWh: s[5],
            emissionFactorMgPerKwh: s[6]
        });
    }

    function _proof(uint256[8] memory f) internal pure returns (TuniSovereignLedger.Proof memory pr) {
        pr.a = [f[0], f[1]];
        pr.b = [[f[2], f[3]], [f[4], f[5]]];
        pr.c = [f[6], f[7]];
    }

    // ---------------------------------------------------------------- vérificateur seul
    function test_GeneratedVerifierAcceptsFixtures() public view {
        TuniSovereignLedger.Proof memory a = _proof(F.proofA());
        require(verifier.verifyProof(a.a, a.b, a.c, F.signalsA()), "preuve A");
        TuniSovereignLedger.Proof memory c = _proof(F.proofC());
        require(verifier.verifyProof(c.a, c.b, c.c, F.signalsC()), "preuve C");
        // Preuve valide, mais pour d'autres signaux : refusée.
        require(!verifier.verifyProof(a.a, a.b, a.c, F.signalsC()), "preuve A sur signaux C");
    }

    // ---------------------------------------------------------------- cas nominal
    function test_SettleValidProofMintsCarbonAndEmitsEvents() public {
        TuniSovereignLedger.PublicInputs memory p = _inputs(F.signalsA());
        bytes32 periodKey = ledger.periodKeyOf(p.nodeHash, p.periodStart, p.periodEnd);

        vm.expectEmit(true, true, true, true);
        emit GreenOriginSettled(
            p.commitment, periodKey, p.nodeHash, p.periodStart, p.periodEnd, p.quotaWh, 18_720, 468_000, COOP
        );
        vm.expectEmit(true, true, false, true);
        emit CarbonCreditMinted(p.commitment, COOP, 18_720);

        ledger.settleGreenOrigin(p, _proof(F.proofA()), COOP);

        // 40 kWh x 0,468 kg/kWh = 18,72 kg = 18 720 g (sortie du circuit, green_wh jamais transmis)
        _assertEq(ledger.balanceOf(COOP), 18_720, "balance");
        _assertEq(ledger.totalSupply(), 18_720, "supply");
        _assertEq(ledger.settlementCount(), 1, "count");
        require(ledger.isSettled(p.commitment), "isSettled");
        require(ledger.commitmentOfPeriod(periodKey) == p.commitment, "period index");
    }

    function test_GreenEqualToQuotaIsAccepted() public {
        ledger.settleGreenOrigin(_inputs(F.signalsC()), _proof(F.proofC()), COOP);
        _assertEq(ledger.balanceOf(COOP), 56_160, "120 kWh x 0,468");
    }

    // ---------------------------------------------------------------- preuve invalide : aucun token
    /// Chaque signal public modifié après la preuve doit la rendre invalide.
    function test_RevertWhen_AnyPublicSignalTampered() public {
        for (uint256 i = 0; i < 7; i++) {
            uint256[7] memory s = F.signalsA();
            if (i == 1) s[i] -= 1; // co2 : à la baisse, pour rester sous la borne publique
            else if (i == 3) s[i] -= 1; // début de période : reste avant la fin
            else s[i] += 1;
            vm.expectRevert(TuniSovereignLedger.InvalidProof.selector);
            ledger.settleGreenOrigin(_inputs(s), _proof(F.proofA()), COOP);
        }
        _assertEq(ledger.totalSupply(), 0, "no mint");
    }

    function test_RevertWhen_CarbonInflatedAboveBound() public {
        uint256[7] memory s = F.signalsA();
        s[1] = 60_000; // > 120 kWh x 0,468 = 56 160 g
        vm.expectRevert(abi.encodeWithSelector(TuniSovereignLedger.BoundViolated.selector, 60_000, 56_160));
        ledger.settleGreenOrigin(_inputs(s), _proof(F.proofA()), COOP);
    }

    function test_RevertWhen_CarbonInflatedUnderBound() public {
        uint256[7] memory s = F.signalsA();
        s[1] = 50_000; // sous la borne publique, mais faux : seule la preuve l'attrape
        vm.expectRevert(TuniSovereignLedger.InvalidProof.selector);
        ledger.settleGreenOrigin(_inputs(s), _proof(F.proofA()), COOP);
    }

    function test_RevertWhen_ProofTampered() public {
        uint256[8] memory f = F.proofA();
        f[6] = f[6] ^ 1;
        vm.expectRevert(TuniSovereignLedger.InvalidProof.selector);
        ledger.settleGreenOrigin(_inputs(F.signalsA()), _proof(f), COOP);
    }

    function test_RevertWhen_ProofFromOtherStatement() public {
        vm.expectRevert(TuniSovereignLedger.InvalidProof.selector);
        ledger.settleGreenOrigin(_inputs(F.signalsA()), _proof(F.proofC()), COOP);
    }

    function test_RevertWhen_SignalOutsideField() public {
        // nodeHash + r : même valeur modulo r, mais le vérificateur refuse tout signal >= r (pas d'alias).
        uint256[7] memory s = F.signalsA();
        s[2] = s[2] + FIELD_R;
        vm.expectRevert(TuniSovereignLedger.InvalidProof.selector);
        ledger.settleGreenOrigin(_inputs(s), _proof(F.proofA()), COOP);
    }

    // ---------------------------------------------------------------- unicité (idempotence)
    function test_RevertWhen_CommitmentReplayed() public {
        TuniSovereignLedger.PublicInputs memory p = _inputs(F.signalsA());
        ledger.settleGreenOrigin(p, _proof(F.proofA()), COOP);
        vm.expectRevert(abi.encodeWithSelector(TuniSovereignLedger.CommitmentAlreadySettled.selector, p.commitment));
        ledger.settleGreenOrigin(p, _proof(F.proofA()), COOP);
        _assertEq(ledger.totalSupply(), 18_720, "minted once");
    }

    function test_RevertWhen_SamePeriodSettledWithOtherValue() public {
        TuniSovereignLedger.PublicInputs memory pA = _inputs(F.signalsA());
        ledger.settleGreenOrigin(pA, _proof(F.proofA()), COOP);
        TuniSovereignLedger.PublicInputs memory pB = _inputs(F.signalsB()); // même nœud, même période, 41 kWh
        bytes32 periodKey = ledger.periodKeyOf(pB.nodeHash, pB.periodStart, pB.periodEnd);
        vm.expectRevert(
            abi.encodeWithSelector(TuniSovereignLedger.PeriodAlreadySettled.selector, periodKey, pA.commitment)
        );
        ledger.settleGreenOrigin(pB, _proof(F.proofB()), COOP);
    }

    // ---------------------------------------------------------------- validations
    function test_RevertWhen_NotOperator() public {
        TuniSovereignLedger.PublicInputs memory p = _inputs(F.signalsA());
        TuniSovereignLedger.Proof memory pr = _proof(F.proofA());
        vm.prank(address(0xBAD));
        vm.expectRevert(TuniSovereignLedger.NotOperator.selector);
        ledger.settleGreenOrigin(p, pr, COOP);
    }

    function test_RevertWhen_InvalidPeriod() public {
        TuniSovereignLedger.PublicInputs memory p = _inputs(F.signalsA());
        p.periodEnd = p.periodStart;
        vm.expectRevert(TuniSovereignLedger.InvalidPeriod.selector);
        ledger.settleGreenOrigin(p, _proof(F.proofA()), COOP);
    }

    function test_RevertWhen_ZeroEmissionFactor() public {
        TuniSovereignLedger.PublicInputs memory p = _inputs(F.signalsA());
        p.emissionFactorMgPerKwh = 0;
        vm.expectRevert(TuniSovereignLedger.InvalidEmissionFactor.selector);
        ledger.settleGreenOrigin(p, _proof(F.proofA()), COOP);
    }

    function test_RevertWhen_ZeroBeneficiary() public {
        TuniSovereignLedger.PublicInputs memory p = _inputs(F.signalsA());
        TuniSovereignLedger.Proof memory pr = _proof(F.proofA());
        vm.expectRevert(TuniSovereignLedger.ZeroAddress.selector);
        ledger.settleGreenOrigin(p, pr, address(0));
    }

    function test_RevertWhen_ZeroVerifier() public {
        vm.expectRevert(TuniSovereignLedger.ZeroAddress.selector);
        new TuniSovereignLedger(IGroth16Verifier(address(0)));
    }

    // ---------------------------------------------------------------- token
    function test_TransferAndRetire() public {
        ledger.settleGreenOrigin(_inputs(F.signalsA()), _proof(F.proofA()), address(this));

        ledger.transfer(COOP, 5_000);
        _assertEq(ledger.balanceOf(COOP), 5_000, "transfer");
        ledger.retire(10_000, "compensation 2026");
        _assertEq(ledger.totalSupply(), 8_720, "supply after retire");
        _assertEq(ledger.totalRetired(), 10_000, "retired");

        vm.expectRevert(TuniSovereignLedger.InsufficientBalance.selector);
        ledger.retire(1_000_000, "trop");
    }

    function test_OperatorRotation() public {
        ledger.setOperator(COOP);
        TuniSovereignLedger.PublicInputs memory p = _inputs(F.signalsA());
        TuniSovereignLedger.Proof memory pr = _proof(F.proofA());
        vm.expectRevert(TuniSovereignLedger.NotOperator.selector);
        ledger.settleGreenOrigin(p, pr, COOP);
        vm.prank(COOP);
        ledger.settleGreenOrigin(p, pr, COOP);
    }

    // ---------------------------------------------------------------- fuzz
    /// Quelle que soit la modification d'un signal public, la preuve A ne fait émettre aucun token.
    function testFuzz_TamperedSignalNeverMints(uint8 index, uint256 delta) public {
        uint256 i = index % 7;
        uint256[7] memory s = F.signalsA();
        uint256 original = s[i];
        unchecked {
            s[i] = s[i] + delta;
        }
        if (s[i] == original) return; // delta multiple de 2^256 : rien n'a changé
        TuniSovereignLedger.PublicInputs memory p = _inputs(s);
        // Les conversions en uint64 peuvent tronquer : on compare au signal réellement envoyé.
        if (uint256(p.periodStart) == F.signalsA()[3] && uint256(p.periodEnd) == F.signalsA()[4] && i >= 3 && i <= 4) {
            return;
        }
        try ledger.settleGreenOrigin(p, _proof(F.proofA()), COOP) {
            revert("preuve acceptee pour des signaux modifies");
        } catch {}
        _assertEq(ledger.totalSupply(), 0, "no mint");
    }
}
