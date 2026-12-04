pragma circom 2.1.6;

// Preuve d'origine verte (Rôle 5, SolarSouk-STEG Track 7) : Groth16 sur BN254.
//
// Entrées PRIVÉES (jamais révélées) : green_wh, salt.
// Entrées PUBLIQUES : node_hash, period_start, period_end, quota_wh, factor_mg_per_kwh.
// Sorties PUBLIQUES : commitment, co2_grams.
//
// Le circuit prouve, sans révéler green_wh ni salt :
//   1. commitment = Poseidon(green_wh, node_hash, period_start, period_end, salt)
//   2. green_wh <= quota_wh
//   3. co2_grams = floor(green_wh * factor_mg_per_kwh / 1 000 000)   (tokens carbone émis)
//
// Ordre des signaux publics pour snarkjs et pour le contrat (sorties d'abord) :
//   [commitment, co2_grams, node_hash, period_start, period_end, quota_wh, factor_mg_per_kwh]

include "node_modules/circomlib/circuits/poseidon.circom";
include "node_modules/circomlib/circuits/comparators.circom";
include "node_modules/circomlib/circuits/bitify.circom";

template GreenOrigin() {
    signal input green_wh;
    signal input salt;

    signal input node_hash;
    signal input period_start;
    signal input period_end;
    signal input quota_wh;
    signal input factor_mg_per_kwh;

    signal output commitment;
    signal output co2_grams;

    // Bornes de taille : sans elles, LessEqThan et la division seraient fausses
    // à cause du repliement modulo p (corps fini). 2^40 Wh = 1,1 milliard de kWh.
    component greenBits = Num2Bits(40);
    greenBits.in <== green_wh;
    component quotaBits = Num2Bits(40);
    quotaBits.in <== quota_wh;
    component factorBits = Num2Bits(32);
    factorBits.in <== factor_mg_per_kwh;
    component startBits = Num2Bits(64);
    startBits.in <== period_start;
    component endBits = Num2Bits(64);
    endBits.in <== period_end;

    // 1. Engagement
    component hasher = Poseidon(5);
    hasher.inputs[0] <== green_wh;
    hasher.inputs[1] <== node_hash;
    hasher.inputs[2] <== period_start;
    hasher.inputs[3] <== period_end;
    hasher.inputs[4] <== salt;
    commitment <== hasher.out;

    // 2. Borne
    component withinQuota = LessEqThan(40);
    withinQuota.in[0] <== green_wh;
    withinQuota.in[1] <== quota_wh;
    withinQuota.out === 1;

    // 3. CO2 = division entière : product = co2 * 1e6 + reste, avec 0 <= reste < 1e6.
    //    product < 2^72 et co2 < 2^53 : aucun repliement possible, le quotient est unique.
    signal product <== green_wh * factor_mg_per_kwh;
    signal remainder;
    co2_grams <-- product \ 1000000;
    remainder <-- product % 1000000;
    product === co2_grams * 1000000 + remainder;

    component remainderBits = Num2Bits(20);
    remainderBits.in <== remainder;
    component remainderSmall = LessThan(20);
    remainderSmall.in[0] <== remainder;
    remainderSmall.in[1] <== 1000000;
    remainderSmall.out === 1;
    component co2Bits = Num2Bits(53);
    co2Bits.in <== co2_grams;
}

component main {public [node_hash, period_start, period_end, quota_wh, factor_mg_per_kwh]} = GreenOrigin();
