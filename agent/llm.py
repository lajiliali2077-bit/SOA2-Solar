"""
Modèle de langage de l'agent (Rôle 4) : Groq, offre gratuite, API compatible OpenAI.

Rôle du LLM dans l'agent (schéma Plan-and-Solve) :
  - écrire le PLAN de l'agent au début de l'exécution ;
  - écrire l'EXPLICATION finale destinée aux membres de la coopérative.
Les DÉCISIONS critiques (seuil de 92 %, quota, nouvelle tentative, escalade) restent déterministes :
le LLM ne peut ni les changer ni inventer des chiffres (voir langgraph_agent.py).

Sans clé (GROQ_API_KEY absente ou laissée à la valeur d'exemple), sans réseau ou en cas d'erreur,
chat() renvoie None et l'agent garde son texte déterministe : il fonctionne sans LLM.

Variables (.env, jamais commité) : GROQ_API_KEY, GROQ_MODEL (défaut openai/gpt-oss-20b),
AGENT_LLM=off pour couper le LLM.
"""
import logging
import os

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "openai/gpt-oss-20b"   # modèle de production Groq disponible sur l'offre gratuite
REASONING_EXTRA_TOKENS = 400            # les modèles gpt-oss "réfléchissent" avant de répondre
TIMEOUT_S = 20

log = logging.getLogger("agent.llm")


def _api_key():
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key or "your_free_groq" in key or os.environ.get("AGENT_LLM", "on").lower() == "off":
        return None
    return key


def model_name() -> str:
    return os.environ.get("GROQ_MODEL", DEFAULT_MODEL)


def is_configured() -> bool:
    return _api_key() is not None


def chat(system: str, user: str, max_tokens: int = 350) -> str | None:
    """Réponse texte du LLM, ou None si le LLM n'est pas disponible (jamais d'exception)."""
    key = _api_key()
    if key is None:
        return None
    try:
        import requests

        body = {"model": model_name(), "temperature": 0.2, "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if "gpt-oss" in body["model"]:  # réflexion courte, et assez de jetons pour la réponse
            body.update(reasoning_effort="low", max_tokens=max_tokens + REASONING_EXTRA_TOKENS)
        response = requests.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json=body,
            timeout=TIMEOUT_S,
        )
        if response.status_code != 200:
            log.warning("LLM Groq : réponse HTTP %s (%s) : texte déterministe conservé",
                        response.status_code, response.text[:120])
            return None
        text = response.json()["choices"][0]["message"]["content"].strip()
        return text or None
    except Exception as exc:  # réseau, quota gratuit dépassé, clé refusée... : on continue sans LLM
        log.warning("LLM Groq indisponible (%s) : texte déterministe conservé", type(exc).__name__)
        return None
