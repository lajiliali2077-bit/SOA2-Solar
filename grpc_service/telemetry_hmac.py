"""
Signature HMAC-SHA256 des paquets de télémétrie (champ signature_hmac du .proto).

Le simulateur (ou un vrai compteur) signe chaque paquet avec une clé partagée
TELEMETRY_HMAC_KEY ; le serveur gRPC recalcule la signature et rejette le paquet si elle
ne correspond pas. Un paquet modifié en route (valeur, nœud, horodatage, étiquette) est donc refusé.

Le message signé est la concaténation canonique des champs, séparés par "|" :
    node_code|governorate|metric_type|repr(value)|iso_timestamp|0 ou 1
repr(float) est exact et identique des deux côtés (protobuf transporte un double IEEE 754).

Module sans Django : il est importé par le simulateur, le serveur et les tests.
"""
import hashlib
import hmac
import os

ENV_KEY = "TELEMETRY_HMAC_KEY"


def get_key():
    """Clé partagée lue dans l'environnement (.env) ; None si elle n'est pas définie."""
    raw = os.environ.get(ENV_KEY, "").strip()
    return raw.encode("utf-8") if raw else None


def canonical_message(node_code, governorate, metric_type, value, iso_timestamp, is_injected_anomaly):
    return "|".join([
        node_code,
        governorate,
        metric_type,
        repr(float(value)),
        iso_timestamp,
        "1" if is_injected_anomaly else "0",
    ]).encode("utf-8")


def sign_fields(key, **fields):
    return hmac.new(key, canonical_message(**fields), hashlib.sha256).hexdigest()


def packet_fields(packet):
    return {
        "node_code": packet.node_code,
        "governorate": packet.governorate,
        "metric_type": packet.metric_type,
        "value": packet.value,
        "iso_timestamp": packet.iso_timestamp,
        "is_injected_anomaly": packet.is_injected_anomaly,
    }


def sign_packet(key, packet):
    return sign_fields(key, **packet_fields(packet))


def verify_packet(key, packet):
    """True si la signature du paquet est valide (comparaison à temps constant)."""
    if not packet.signature_hmac:
        return False
    return hmac.compare_digest(sign_packet(key, packet), packet.signature_hmac)
