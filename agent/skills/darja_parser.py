"""
DarjaDialectParserSkill (Rôle 4) : transforme une commande en darija tunisienne en intention structurée.

La darija est écrite de trois façons : en arabizi (lettres latines et chiffres : 3 = ع, 7 = ح, 9 = ق,
5 = خ), en arabe, ou mélangée de français. Le parseur reconnaît des mots-clés dans les trois écritures.

    parse_darja(text) -> {
        "intent": "SHIFT_PUMPS" | "OVERLOAD_ALERT" | "STATUS_QUERY" | "UNKNOWN",
        "governorate": "TOZEUR" | "KEBILI" | "TATAOUINE" | "SFAX" | None,
        "node_code": "TOZ-001" ou None,
        "urgent": bool,
        "time_hint": "EVENING" | "SOLAR_WINDOW" | None,   # moment évoqué dans la phrase
        "matched": [mots-clés reconnus],                   # pour expliquer la décision
        "confidence": 0..1,
        "method": "rules" | "rules+llm",
    }

Méthode : règles déterministes d'abord (testables, sans réseau). Si l'intention ou le gouvernorat
manque et qu'un LLM est fourni, on lui demande de compléter, et on n'accepte que des valeurs de la
liste autorisée : le LLM ne peut pas inventer un gouvernorat ou une intention.
"""
import json
import re
import unicodedata

SKILL_NAME = "DarjaDialectParserSkill"
INTENTS = ("SHIFT_PUMPS", "OVERLOAD_ALERT", "STATUS_QUERY")
NODE_PREFIX = {"TOZEUR": "TOZ", "KEBILI": "KEB", "TATAOUINE": "TAT", "SFAX": "SFX"}

GOVERNORATES = {
    "TOZEUR": ("tozeur", "touzer", "tozer", "touzeur", "توزر"),
    "KEBILI": ("kebili", "kbili", "gbeli", "gbili", "9bili", "qbili", "قبلي"),
    "TATAOUINE": ("tataouine", "tatouine", "tataouin", "tatawin", "تطاوين"),
    "SFAX": ("sfax", "sfaks", "صفاقس"),
}
PUMP_WORDS = ("pompe", "pompa", "pomba", "bomba", "motour", "moteur", "motor", "mada5a", "مضخة", "مضخه", "بومبة",
              "موتور", "pump")
SHIFT_WORDS = ("7arrek", "7arrak", "7arrakha", "7arkha", "harrek", "bedel", "baddel", "beddel", "a5er", "akher",
               "decale", "decaler", "deplace", "deplacer", "shift", "rja3", "حرك", "بدل", "أخر", "اخر")
POWER_WORDS = ("courant", "kahraba", "ka7raba", "dhaw", "dhou", "edhaw", "electricite", "steg", "الضو", "الكهرباء",
               "ضو", "كهرباء")
CUT_WORDS = ("t9ass", "ta9ta3", "t9atta3", "9ta3", "n9ta3", "tay7", "ta7", "coupe", "coupure", "panne",
             "surcharge", "tsaker", "ye5demch", "te5demch", "yekhdemch", "5ser", "5sret", "يقص", "تقص", "قطع",
             "طاح", "انقطع", "ماتخدمش", "مايخدمش")
STATUS_WORDS = ("chnowa", "chnoua", "chnia", "kifech", "kifach", "9addech", "qaddech", "9adech", "etat", "status",
                "wadh3", "wadh3iya", "chbih", "شنوة", "شنية", "كيفاش", "قداش", "وضعية")
URGENT_WORDS = ("urgent", "3ajel", "3ajla", "fissa3", "fisa3", "tawa", "darouri", "vite", "توا", "ضروري", "عاجل",
                "فيسع")
EVENING_WORDS = ("lil", "lila", "3chia", "3chiya", "mgharba", "soir", "nuit", "ليل", "عشية", "مغرب")
SOLAR_WORDS = ("9ayla", "qayla", "nhar", "midi", "chams", "chmes", "soleil", "solaire", "القايلة", "النهار", "شمس")

NODE_RE = re.compile(r"\b(toz|keb|tat|sfx)\s*[-_ ]?\s*0*(\d{1,3})\b")


def _normalize(text: str) -> str:
    """Minuscules, sans accents latins (« décaler » -> « decaler ») ; l'arabe est conservé."""
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def _words(text: str) -> list:
    return re.findall(r"[\w؀-ۿ]+", text)


def _found(words: list, text: str, keywords) -> list:
    """Mots-clés présents : mot entier pour l'alphabet latin, sous-chaîne pour l'arabe (préfixes و، ال...)."""
    hits = []
    for key in keywords:
        if re.search(r"[؀-ۿ]", key):
            if key in text:
                hits.append(key)
        elif key in words:
            hits.append(key)
    return hits


def parse_rules(text: str) -> dict:
    norm = _normalize(text)
    words = _words(norm)
    hit = {name: _found(words, norm, kws) for name, kws in {
        "pump": PUMP_WORDS, "shift": SHIFT_WORDS, "power": POWER_WORDS, "cut": CUT_WORDS,
        "status": STATUS_WORDS, "urgent": URGENT_WORDS, "evening": EVENING_WORDS, "solar": SOLAR_WORDS,
    }.items()}

    governorate = next((gov for gov, names in GOVERNORATES.items() if _found(words, norm, names)), None)
    node_code = None
    node = NODE_RE.search(norm)
    if node:
        node_code = f"{node.group(1).upper()}-{int(node.group(2)):03d}"
        prefix_gov = {v: k for k, v in NODE_PREFIX.items()}[node.group(1).upper()]
        governorate = governorate or prefix_gov

    if hit["pump"] and (hit["shift"] or hit["solar"]):
        intent = "SHIFT_PUMPS"
    elif hit["cut"] or (hit["power"] and hit["urgent"]):
        intent = "OVERLOAD_ALERT"
    elif hit["status"]:
        intent = "STATUS_QUERY"
    elif hit["pump"] or hit["power"]:
        intent = "OVERLOAD_ALERT" if hit["evening"] else "STATUS_QUERY"
    else:
        intent = "UNKNOWN"

    time_hint = "SOLAR_WINDOW" if hit["solar"] else ("EVENING" if hit["evening"] else None)
    matched = sorted({w for group in hit.values() for w in group})
    found = [intent != "UNKNOWN", governorate is not None, bool(matched)]
    return {
        "intent": intent,
        "governorate": governorate,
        "node_code": node_code,
        "urgent": bool(hit["urgent"]),
        "time_hint": time_hint,
        "matched": matched,
        "confidence": round(sum(found) / len(found), 2),
        "method": "rules",
    }


LLM_SYSTEM = ("Tu comprends la darija tunisienne (arabizi, arabe, français). Réponds UNIQUEMENT par un objet JSON "
              '{"intent": ..., "governorate": ...} avec intent parmi SHIFT_PUMPS, OVERLOAD_ALERT, STATUS_QUERY, '
              "UNKNOWN et governorate parmi TOZEUR, KEBILI, TATAOUINE, SFAX ou null.")


def parse_darja(text: str, llm=None) -> dict:
    """Point d'entrée de la skill. `llm(system, user, max_tokens) -> str | None` est facultatif."""
    if not text or not text.strip():
        raise ValueError("Commande vide")
    result = parse_rules(text)
    if llm is None or (result["intent"] != "UNKNOWN" and result["governorate"]):
        return result

    answer = llm(LLM_SYSTEM, text[:500], 150)
    match = re.search(r"\{.*\}", answer or "", re.S)
    try:
        data = json.loads(match.group(0)) if match else {}
    except ValueError:
        data = {}
    completed = False
    if result["intent"] == "UNKNOWN" and data.get("intent") in INTENTS:
        result["intent"], completed = data["intent"], True
    if not result["governorate"] and data.get("governorate") in GOVERNORATES:
        result["governorate"], completed = data["governorate"], True
    if completed:
        result["method"] = "rules+llm"
        result["confidence"] = round(min(1.0, result["confidence"] + 0.2), 2)
    return result
