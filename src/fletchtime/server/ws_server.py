"""WebSocket endpoint: one connection handler shared by /control and every
/display client. Uses only the base ``websockets.serve`` + send/recv API
(stable across recent library versions), deliberately avoiding the
combined HTTP+WS-on-one-port trick whose API has shifted between
``websockets`` releases -- see docs/architecture.md for why HTTP (static
pages) is served separately by ``fletchtime.server.http_static``.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
from collections.abc import Callable
from urllib.parse import urlsplit

from .match_server import MatchServer

logger = logging.getLogger("fletchtime.server")


# Suffixes réservés aux réseaux locaux, qu'aucun site Internet ne peut avoir.
SUFFIXES_LOCAUX = (".local", ".lan", ".home", ".home.arpa", ".localhost")


def _nom_local(nom: str) -> bool:
    """Adresse IP, nom de machine sans point, ou nom de réseau local."""
    try:
        ipaddress.ip_address(nom)
        return True
    except ValueError:
        return "." not in nom or nom.endswith(SUFFIXES_LOCAUX)


def origine_autorisee(origin: str | None, host: str | None, http_port: int | None) -> bool:
    """La connexion vient-elle d'une page servie par ce FletchTime ?

    Le navigateur annonce toujours le site d'origine (``Origin``), sans que
    la page puisse le falsifier. Sans ce contrôle, n'importe quel site ouvert
    sur un appareil du réseau pouvait piloter le match. L'exigence d'un nom
    local bloque aussi un site qui ferait pointer son propre nom vers ce PC.
    Pas d'``Origin`` : un programme, pas une page web -- accepté.
    """
    if origin is None:
        return True
    try:
        source, cible = urlsplit(origin), urlsplit(f"//{host or ''}")
        port = source.port or 80
        nom = source.hostname
        meme_machine = nom == cible.hostname
    except ValueError:
        return False
    return (
        source.scheme == "http"
        and bool(nom)
        and meme_machine
        and _nom_local(nom)
        and (http_port is None or port == http_port)
    )


async def run_ws_server(
    port: int,
    stop_event: asyncio.Event | None = None,
    server_state: MatchServer | None = None,
    http_port: int | None = None,
    on_ready: Callable[[], None] | None = None,
) -> None:
    # Import différé (pas en tête de fichier) : permet d'importer ce module
    # -- et fletchtime.runtime, qui en dépend -- sans que `websockets` soit
    # installé, utile pour les tests (voir test.yml, qui ne l'installe pas
    # volontairement). Seul un vrai démarrage du serveur en a besoin.
    import websockets

    server_state = server_state if server_state is not None else MatchServer()
    stop_event = stop_event if stop_event is not None else asyncio.Event()

    async def handler(websocket, *_args):
        # *_args absorbs the optional "path" positional argument some
        # websockets versions still pass to the handler.
        # .request (websockets récents) ou .request_headers (anciens).
        requete = getattr(websocket, "request", None)
        entetes = requete.headers if requete is not None else websocket.request_headers
        origin = entetes.get("Origin")
        if not origine_autorisee(origin, entetes.get("Host"), http_port):
            logger.warning("Connexion refusée : origine étrangère %r", origin)
            await websocket.close(1008, "origine refusee")
            return
        await server_state.register(websocket)
        try:
            async for message in websocket:
                await server_state.handle_command(message, websocket)
        except websockets.exceptions.ConnectionClosed:
            # Expected when a phone/tablet screen locks or the browser tab
            # is backgrounded: Android suspends network activity, the
            # client stops answering keepalive pings, and the connection
            # times out. Not an error condition worth a traceback, mais
            # utile à journaliser : distingue une perte de connexion réseau
            # abrupte d'une fermeture normale (onglet fermé proprement),
            # voir aussi le journal générique de MatchServer.unregister.
            logger.warning("Perte de connexion réseau détectée (WiFi, veille...)")
        finally:
            await server_state.unregister(websocket)

    tick_task = asyncio.create_task(server_state.tick_loop())
    try:
        async with websockets.serve(
            handler,
            "0.0.0.0",
            port,
            ping_interval=20,
            ping_timeout=20,
        ):
            if on_ready is not None:
                on_ready()
            # Sans stop_event fourni (usage historique : Ctrl+C dans un
            # terminal), ceci équivaut à `await asyncio.Future()` -- tourne
            # indéfiniment jusqu'à l'annulation de la tâche. Avec un
            # stop_event (voir fletchtime.runtime.ServerRuntime), permet un
            # arrêt propre déclenché depuis un autre thread (ex. bouton
            # "Arrêter" de la fenêtre graphique).
            await stop_event.wait()
    finally:
        tick_task.cancel()
