"""
Client MCP de l'agent (Rôle 4) : appelle les outils du serveur SolarGridMCP (Rôle 2).

Le graphe LangGraph est synchrone, alors que le client MCP (SDK `mcp`) est asynchrone et lance le
serveur dans un sous-processus (transport stdio). McpSession fait le pont : elle ouvre UNE session
MCP dans un fil d'exécution (thread) dédié avec sa propre boucle asyncio, puis expose `call(...)`,
une méthode ordinaire que les noeuds du graphe peuvent appeler.

    with McpSession() as mcp:
        prevision = mcp.call("forecast_peak_load", {"feeder_id": 1, "horizon_hours": 24})

Erreurs :
  - le serveur ne démarre pas  -> McpUnavailable (l'agent repasse alors en appel direct) ;
  - un outil répond is_error   -> McpToolError (erreur métier, ex. green_kwh > quota_kwh).
"""
import asyncio
import os
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SERVER = ROOT / "mcp_server" / "solargrid_mcp.py"
START_TIMEOUT_S = float(os.environ.get("AGENT_MCP_START_TIMEOUT", "60"))
CALL_TIMEOUT_S = float(os.environ.get("AGENT_MCP_CALL_TIMEOUT", "120"))


class McpUnavailable(RuntimeError):
    """Le serveur MCP n'a pas pu être lancé ou a cessé de répondre."""


class McpToolError(RuntimeError):
    """L'outil a répondu une erreur (is_error = True)."""


class McpSession:
    def __init__(self, server_script=DEFAULT_SERVER, python=sys.executable):
        self.server_script = Path(server_script)
        self.python = python
        self._loop = None
        self._thread = None
        self._client = None
        self._ready = threading.Event()
        self._stop = None
        self._error = None
        self.tool_names = []

    # --- ouverture et fermeture -------------------------------------------------
    def __enter__(self):
        if not self.server_script.exists():
            raise McpUnavailable(f"serveur MCP introuvable : {self.server_script}")
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, name="mcp-client", daemon=True)
        self._thread.start()
        asyncio.run_coroutine_threadsafe(self._session(), self._loop)
        if not self._ready.wait(START_TIMEOUT_S):
            self.close()
            raise McpUnavailable(f"le serveur MCP n'a pas répondu en {START_TIMEOUT_S:.0f} s")
        if self._error is not None:
            self.close()
            raise McpUnavailable(f"échec du démarrage du serveur MCP : {self._error}")
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    async def _session(self):
        from mcp import Client, StdioServerParameters

        self._stop = asyncio.Event()
        # env complet : par défaut le client stdio ne transmet que PATH, HOME... Dans Docker, DATABASE_URL
        # et les autres réglages viennent de l'environnement (pas d'un fichier .env) : sans eux, le serveur
        # s'arrête au démarrage de Django et l'agent repasse en appel direct (correctif d'intégration, Rôle 1).
        params = StdioServerParameters(command=self.python, args=[str(self.server_script)], cwd=str(ROOT),
                                       env=dict(os.environ))
        try:
            async with Client(params) as client:
                self._client = client
                self.tool_names = [tool.name for tool in (await client.list_tools()).tools]
                self._ready.set()
                await self._stop.wait()  # la session reste ouverte jusqu'à close()
        except BaseException as exc:  # noqa: BLE001 : on transmet l'erreur au fil principal
            self._error = exc
            self._ready.set()
        finally:
            self._client = None

    def close(self):
        if self._loop is None:
            return
        if self._stop is not None:
            self._loop.call_soon_threadsafe(self._stop.set)
        # laisser le temps à la session de se fermer proprement (arrêt du sous-processus)
        for _ in range(50):
            if self._client is None:
                break
            threading.Event().wait(0.1)
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=5)
        self._loop = None

    # --- appel d'un outil -------------------------------------------------------
    def call(self, name: str, arguments: dict) -> dict:
        if self._client is None:
            raise McpUnavailable("session MCP fermée")
        future = asyncio.run_coroutine_threadsafe(self._client.call_tool(name, arguments), self._loop)
        try:
            result = future.result(timeout=CALL_TIMEOUT_S)
        except TimeoutError as exc:
            raise McpUnavailable(f"l'outil {name} n'a pas répondu en {CALL_TIMEOUT_S:.0f} s") from exc
        if result.is_error:
            message = result.content[0].text if result.content else "erreur sans message"
            raise McpToolError(f"{name} : {message}")
        return result.structured_content
