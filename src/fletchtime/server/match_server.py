"""In-process state shared by every websocket connection: owns the
(optional) running :class:`MatchEngine`, ticks it on a timer, and
broadcasts its state to every connected client (control page and every
display page).

Deliberately dependency-free beyond the engine + stdlib json/asyncio, so
this stays easy to reason about on a phone.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import secrets
import time
from collections import deque
from dataclasses import asdict, dataclass, field, replace

from fletchtime.engine import (
    FlintConfig,
    FlintMode,
    IndoorConfig,
    IndoorMode,
    MatchEngine,
    MatchState,
)

from . import config_store

TICK_INTERVAL = 0.2  # seconds between engine ticks / broadcasts

# Match d'entraînement : tout l'enchaînement d'un Indoor en deux minutes et
# demie, sans lire ni toucher les réglages du club.
CONFIG_ENTRAINEMENT = IndoorConfig(
    series=1, ends_per_series=2, prep_time=5.0, shoot_time=30.0, orange_warning_time=10.0
)

# Envois (voir MatchServer._ecouler) : attente maximale d'un envoi normal,
# âge au-delà duquel un signal sonore n'est plus envoyé, et délai avant de
# déconnecter un client qui ne reçoit plus rien (il se reconnecte seul).
ATTENTE_ENVOI = 0.05
AGE_MAX_EVENEMENT = 2.0
DELAI_CLIENT_BLOQUE = 5.0

# Attente imposée après un mauvais mot de passe.
DELAI_MOT_DE_PASSE_FAUX = 1.0

# Pendant une urgence, seuls Reprise et Arrêt agissent sur le match : toute
# autre action lèverait l'urgence sans signal, ou resterait invisible.
ACTIONS_BLOQUEES_EN_URGENCE = frozenset(
    {
        "start_indoor",
        "start_flint",
        "start_training",
        "next",
        "restart",
        "goto",
        "undo",
        "pause",
        "play",
    }
)

logger = logging.getLogger("fletchtime.server")


@dataclass
class _Envoi:
    """File d'envoi d'un client. Les messages partent tous, dans l'ordre ;
    l'état, lui, n'est qu'un drapeau : seul le plus récent est utile."""

    messages: deque = field(default_factory=deque)
    etat_a_envoyer: bool = False
    tache: asyncio.Task | None = None
    debut: float = 0.0


# Actions qui changent l'état du match ou son affichage -- protégées par mot
# de passe si un mot de passe est configuré (voir _auth_required). Tout le
# reste (get_config, register_display, authenticate) reste toujours
# accessible sans authentification, y compris save_config (mode "app" pour
# changer le mot de passe lui-même doit rester joignable pour le définir la
# première fois -- voir _handle_config_action pour sa propre garde dédiée).
PROTECTED_ACTIONS = frozenset(
    {
        "start_indoor",
        "start_flint",
        "start_training",
        "next",
        "stop",
        "restart",
        "goto",
        "undo",
        "emergency",
        "resume",
        "pause",
        "play",
        "message",
        "set_language",
        "set_event_title",
    }
)


def _state_to_dict(state: MatchState) -> dict:
    data = asdict(state)
    data["phase"] = state.phase.value  # Enum -> plain string for JSON
    return data


class MatchServer:
    def __init__(self) -> None:
        self.engine: MatchEngine | None = None
        self.clients: set = set()
        self._envois: dict[object, _Envoi] = {}
        self._essais_mot_de_passe: dict[str, asyncio.Lock] = {}
        self._lock = asyncio.Lock()
        # Message global (toutes les lanes) -- indépendant de l'engine sur
        # le principe : un message ("Retard de 15 minutes...") doit rester
        # affichable même avant un match, entre deux matchs, ou après la fin.
        self._message: str | None = None
        # Messages ciblés sur une seule lane -- prennent le pas sur le
        # message global pour cette lane précise si les deux sont définis.
        self._lane_messages: dict[str, str] = {}
        # Langue de diffusion pour les écrans -- choisie par le responsable du chronométrage, envoyée
        # à tous les clients (control + display) pour que les libellés
        # statiques (phase, série/volée, etc.) s'affichent dans la bonne langue.
        self._language: str = "fr"
        # Titre de l'événement (ex. "Concours FFTL Indoor -- Février 2026"),
        # choisi par le responsable du chronométrage, affiché en permanence sur les écrans -- persiste
        # à travers les matchs, contrairement au message ponctuel.
        self._event_title: str | None = None
        # Lane déclarée par chaque écran d'affichage à la connexion (voir
        # action "register_display") -- absent pour les postes de contrôle,
        # qui ne s'enregistrent jamais comme lane.
        self._display_lanes: dict[object, str] = {}
        # Mode ("indoor"/"flint") du match actuellement chargé dans
        # self.engine, quel que soit son état (actif, pause, urgence) --
        # sert uniquement à bloquer la modification de la config de ce mode
        # tant qu'un match de ce type est en cours (voir _handle_config_action).
        self._current_mode_kind: str | None = None
        # Pack de sons actif + nombre de secondes du décompte final, tous
        # deux diffusés à tous les écrans -- chargés une fois au démarrage,
        # mis à jour via save_config("app", ...).
        # Réglages illisibles, par fichier -- diffusés au poste de contrôle.
        self._erreurs_reglages: dict[str, str] = {}
        self._charger_reglage(config_store.load_indoor_config)
        self._charger_reglage(config_store.load_flint_config)
        _app_config = self._charger_reglage(config_store.load_app_config) or dict(
            config_store.DEFAULT_APP_CONFIG
        )
        self._sound_pack: str = _app_config["sound_pack"]
        self._countdown_tick_seconds: int = _app_config["countdown_tick_seconds"]
        # Couleurs de fond par phase, diffusées à tous les écrans -- mêmes
        # valeurs que les couleurs auparavant figées dans le CSS de
        # display.html, personnalisables depuis la page de configuration
        # (voir config_store.DEFAULT_APP_CONFIG).
        self._phase_colors: dict[str, str] = {
            "red": _app_config["color_red"],
            "orange": _app_config["color_orange"],
            "green": _app_config["color_green"],
            "pause": _app_config["color_pause"],
            "emergency": _app_config["color_emergency"],
        }
        # Mot de passe protégeant les actions de contrôle et la
        # configuration -- vide = aucune protection (comportement historique
        # inchangé). Chargé une fois au démarrage, mis à jour via
        # save_config("auth", ...).
        # Fichier illisible : on ferme (mot de passe aléatoire) plutôt que
        # d'ouvrir le contrôle à tout le monde sans prévenir.
        _auth = self._charger_reglage(config_store.load_auth_config)
        self._password: str = _auth["password"] if _auth else secrets.token_hex(16)
        # Connexions ayant fourni le bon mot de passe (voir action
        # "authenticate") -- par connexion, pas persistant : rouvrir la page
        # (nouvelle connexion WebSocket) redemande le mot de passe.
        self._authenticated_connections: set = set()

        # Reprise après un plantage/redémarrage du serveur -- doit être fait
        # en dernier, une fois _countdown_tick_seconds chargé ci-dessus
        # (nécessaire pour reconstruire le moteur).
        self._try_restore_from_snapshot()

    def _charger_reglage(self, charger):
        """Résultat de ``charger()``, ou ``None`` si le fichier est invalide
        (l'erreur est alors retenue et journalisée)."""
        try:
            return charger()
        except config_store.ReglagesInvalides as exc:
            self._erreurs_reglages[exc.fichier] = exc.raison
            logger.error("Réglages invalides -- %s", exc)
            return None

    # -- connection lifecycle ---------------------------------------------

    async def register(self, websocket) -> None:
        self.clients.add(websocket)
        logger.info("Connexion établie (total: %d client(s))", len(self.clients))
        await self._reply(websocket, self._payload_for(websocket))

    async def unregister(self, websocket) -> None:
        lane = self._display_lanes.get(websocket)
        envoi = self._envois.get(websocket)
        if envoi is not None and envoi.tache is not None:
            envoi.tache.cancel()
        self._oublier(websocket)
        logger.info(
            "Connexion perdue%s (total: %d client(s) restant(s))",
            f" (lane={lane})" if lane else "",
            len(self.clients),
        )

    # -- authentication -------------------------------------------------------

    def _auth_required(self, websocket) -> bool:
        """True if this connection still needs to authenticate before being
        allowed to perform a protected action -- always False if no
        password is configured at all (default, fully open behaviour)."""
        return bool(self._password) and websocket not in self._authenticated_connections

    async def _reject_unauthenticated(self, websocket) -> None:
        await self._reply(websocket, {"type": "auth_required"})

    async def _handle_authenticate(self, data: dict, websocket) -> None:
        # Un essai à la fois par appareil, avec une attente après chaque
        # erreur : deviner le mot de passe en rafale devient impraticable,
        # sans pouvoir bloquer la connexion d'un autre appareil.
        adresse = getattr(websocket, "remote_address", None)
        verrou = self._essais_mot_de_passe.setdefault(
            str(adresse[0]) if adresse else "", asyncio.Lock()
        )
        async with verrou:
            propose = str(data.get("password") or "").encode()
            ok = not self._password or hmac.compare_digest(propose, self._password.encode())
            if ok and websocket is not None:
                self._authenticated_connections.add(websocket)
            if not ok:
                await asyncio.sleep(DELAI_MOT_DE_PASSE_FAUX)
        await self._reply(websocket, {"type": "auth_result", "ok": ok})

    # -- commands from /control ---------------------------------------------

    async def handle_command(self, raw_message: str, websocket=None) -> None:
        try:
            data = json.loads(raw_message)
        except json.JSONDecodeError:
            logger.warning("Message reçu invalide (pas du JSON) : %r", raw_message[:200])
            return
        action = data.get("action")

        # Ne jamais journaliser `data` tel quel : l'action "authenticate"
        # transporte le mot de passe en clair, qui n'a rien à faire dans un
        # fichier de log. Le nom de l'action et la lane (si connue) suffisent
        # amplement pour comprendre après coup ce qui s'est passé.
        lane = self._display_lanes.get(websocket)
        logger.info("Commande reçue : %s%s", action, f" (lane={lane})" if lane else "")

        if action == "authenticate":
            await self._handle_authenticate(data, websocket)
            return

        if action in ("get_config", "save_config"):
            await self._handle_config_action(action, data, websocket)
            return

        if action in PROTECTED_ACTIONS and self._auth_required(websocket):
            await self._reject_unauthenticated(websocket)
            return

        # Réponse à renvoyer au seul émetteur d'un goto (succès ou refus) --
        # sans elle, une cible absente était ignorée en silence et le bouton
        # semblait simplement ne rien faire.
        goto_reply: dict | None = None
        # Idem pour « Annuler » : sans réponse, un appui sans rien à annuler
        # semblerait ne rien faire.
        undo_reply: dict | None = None
        start_reply: dict | None = None

        en_urgence = self.engine is not None and self.engine.in_emergency
        if en_urgence and action in ACTIONS_BLOQUEES_EN_URGENCE:
            logger.info("%s refusé : urgence en cours", action)
            if action in ("goto", "undo"):
                refus = {"type": f"{action}_result", "ok": False, "reason": "emergency"}
                await self._reply(websocket, refus)
            return

        async with self._lock:
            if action == "start_indoor":
                try:
                    base = config_store.load_indoor_config()
                    overrides = {}
                    if "turn_mode" in data:
                        overrides["turn_mode"] = data["turn_mode"]
                    if "alternate" in data:
                        overrides["alternate_relay_order_each_series"] = bool(data["alternate"])
                    cfg = replace(base, **overrides) if overrides else base
                    self.engine = MatchEngine(
                        IndoorMode(cfg), countdown_tick_seconds=self._countdown_tick_seconds
                    )
                    self._current_mode_kind = "indoor"
                    self._erreurs_reglages.pop("indoor.toml", None)
                except (ValueError, TypeError) as exc:
                    start_reply = self._refus_demarrage("indoor.toml", exc)
            elif action == "start_flint":
                try:
                    base = config_store.load_flint_config()
                    overrides = {}
                    if "turn_mode" in data:
                        overrides["turn_mode"] = data["turn_mode"]
                    if "alternate" in data:
                        overrides["alternate_relay_order_each_unit"] = bool(data["alternate"])
                    cfg = replace(base, **overrides) if overrides else base
                    self.engine = MatchEngine(
                        FlintMode(cfg), countdown_tick_seconds=self._countdown_tick_seconds
                    )
                    self._current_mode_kind = "flint"
                    self._erreurs_reglages.pop("flint.toml", None)
                except (ValueError, TypeError) as exc:
                    start_reply = self._refus_demarrage("flint.toml", exc)
            elif action == "start_training":
                if self.engine is None or self.engine.current_state.finished:
                    self.engine = MatchEngine(
                        IndoorMode(CONFIG_ENTRAINEMENT),
                        countdown_tick_seconds=self._countdown_tick_seconds,
                    )
                    self._current_mode_kind = "training"
                else:
                    logger.info("Entraînement refusé : un match est en cours")
            elif action == "register_display":
                lane = str(data.get("lane", "")).strip()
                if lane and websocket is not None:
                    self._display_lanes[websocket] = lane
            elif action == "message":
                lane = str(data.get("lane") or "").strip()
                value = data.get("value") or None
                if lane:
                    if value is None:
                        self._lane_messages.pop(lane, None)
                    else:
                        self._lane_messages[lane] = value
                else:
                    self._message = value
                    # Un message "à tous" doit remplacer tout message ciblé
                    # existant -- sinon une lane restée sur un message ciblé
                    # ne verrait jamais le nouveau message global.
                    self._lane_messages.clear()
            elif action == "set_language":
                lang = data.get("value")
                if lang in ("fr", "en"):
                    self._language = lang
            elif action == "set_event_title":
                self._event_title = data.get("value") or None
            elif action == "goto" and self.engine is None:
                logger.info("goto ignoré : aucun match en cours")
                goto_reply = {"type": "goto_result", "ok": False, "reason": "no_match"}
            elif action == "undo" and self.engine is None:
                undo_reply = {"type": "undo_result", "ok": False, "reason": "no_match"}
            elif self.engine is not None:
                try:
                    if action == "next":
                        self.engine.next()
                    elif action == "stop":
                        self.engine.stop()
                    elif action == "restart":
                        self.engine.restart()
                    elif action == "goto":
                        goto_reply = self._goto(data)
                    elif action == "undo":
                        undone = self.engine.undo_action()
                        if undone is None:
                            undo_reply = {"type": "undo_result", "ok": False, "reason": "nothing"}
                        else:
                            self.engine.undo()
                            undo_reply = {"type": "undo_result", "ok": True, "action": undone}
                    elif action == "emergency":
                        self.engine.emergency()
                    elif action == "resume":
                        self.engine.resume()
                    elif action == "pause":
                        self.engine.pause()
                    elif action == "play":
                        self.engine.play()
                except ValueError:
                    pass  # e.g. goto target that doesn't exist -- ignore silently

            # Un seul point d'appel pour toutes les actions ci-dessus,
            # plutôt qu'un appel dispersé par action -- voir _save_snapshot,
            # qui efface d'elle-même l'instantané si le match est terminé
            # (fin naturelle ou stop() explicite), donc aucune logique
            # d'effacement séparée n'est nécessaire ici.
            self._save_snapshot()

        if start_reply is not None:
            await self._reply(websocket, start_reply)
        if goto_reply is not None and websocket is not None:
            await self._reply(websocket, goto_reply)
        if undo_reply is not None and websocket is not None:
            await self._reply(websocket, undo_reply)

        await self.broadcast_state()

    def _refus_demarrage(self, fichier: str, exc: Exception) -> dict:
        """Démarrer avec des durées par défaut que personne n'a choisies
        serait pire que ne pas démarrer : on refuse, et on dit pourquoi."""
        raison = str(exc)
        if isinstance(exc, config_store.ReglagesInvalides):
            fichier, raison = exc.fichier, exc.raison
            self._erreurs_reglages[fichier] = raison
        logger.error("Démarrage refusé -- %s : %s", fichier, raison)
        return {"type": "start_result", "ok": False, "file": fichier, "error": raison}

    def _goto(self, data: dict) -> dict:
        """Exécute un ``goto`` et renvoie la réponse à adresser à son seul
        émetteur (message ``goto_result``) : succès avec la position où on
        a atterri, ou refus avec la raison et ce qui existe réellement
        dans ce match (``bounds``). Journalise toujours le résultat, avec
        les valeurs demandées -- le journal ne disait jusqu'ici que
        « Commande reçue : goto »."""
        bounds = self.engine.goto_bounds()
        try:
            unit = int(data.get("unit", 1))
            end = int(data.get("end", 1))
            arrow = int(data.get("arrow", 0))
        except (TypeError, ValueError):
            logger.info("goto refusé : valeurs non numériques (%r)", data)
            return {"type": "goto_result", "ok": False, "reason": "invalid", "bounds": bounds}
        turn = str(data.get("turn") or "")
        requested = {"unit": unit, "end": end, "arrow": arrow, "turn": turn}
        try:
            state = self.engine.goto(
                unit_number=unit, end_number=end, arrow_in_end=arrow, turn=turn
            )
        except ValueError:
            logger.info("goto introuvable : %s", requested)
            return {
                "type": "goto_result",
                "ok": False,
                "reason": "not_found",
                "requested": requested,
                "bounds": bounds,
            }
        logger.info(
            "goto effectué : %s -> série %d, volée %d, relais %r, phase %s",
            requested,
            state.unit_number,
            state.end_number,
            state.current_turn,
            state.phase.value,
        )
        return {
            "type": "goto_result",
            "ok": True,
            "requested": requested,
            "unit": state.unit_number,
            "end": state.end_number,
            "total_ends": state.total_ends,
            "turn": state.current_turn,
            "arrow": state.arrow_in_end,
            "phase": state.phase.value,
        }

    # -- config get/save (no match-state broadcast involved) -----------------

    async def _handle_config_action(self, action: str, data: dict, websocket) -> None:
        """Handles get_config/save_config directly, without going through
        the usual broadcast_state() at the end of handle_command -- these
        don't change any match state, and broadcasting would overwrite the
        direct reply we just sent to the requesting client."""
        async with self._lock:
            if action == "get_config":
                reply: dict[str, object] = {
                    "type": "config",
                    "indoor": asdict(
                        self._charger_reglage(config_store.load_indoor_config) or IndoorConfig()
                    ),
                    "flint": asdict(
                        self._charger_reglage(config_store.load_flint_config) or FlintConfig()
                    ),
                    "app": self._charger_reglage(config_store.load_app_config)
                    or dict(config_store.DEFAULT_APP_CONFIG),
                    "auth": {"password_set": bool(self._password)},
                }
            else:
                mode = data.get("mode")
                values = data.get("values") or {}
                reply = {"type": "config_saved", "mode": mode}
                if self._auth_required(websocket):
                    reply["ok"] = False
                    reply["error"] = "auth_required"
                elif self._mode_in_progress(mode):
                    reply["ok"] = False
                    reply["error"] = "match_in_progress"
                else:
                    try:
                        if mode == "indoor":
                            saved = config_store.save_indoor_config(values)
                            reply["ok"] = True
                            reply["values"] = asdict(saved)
                        elif mode == "flint":
                            saved = config_store.save_flint_config(values)
                            reply["ok"] = True
                            reply["values"] = asdict(saved)
                        elif mode == "app":
                            saved = config_store.save_app_config(values)
                            self._sound_pack = saved["sound_pack"]
                            self._countdown_tick_seconds = saved["countdown_tick_seconds"]
                            self._phase_colors = {
                                "red": saved["color_red"],
                                "orange": saved["color_orange"],
                                "green": saved["color_green"],
                                "pause": saved["color_pause"],
                                "emergency": saved["color_emergency"],
                            }
                            reply["ok"] = True
                            reply["values"] = saved
                        elif mode == "auth":
                            saved = config_store.save_auth_config(values)
                            self._password = saved["password"]
                            reply["ok"] = True
                            # Ne jamais renvoyer le mot de passe en clair au client.
                            reply["values"] = {"password_set": bool(saved["password"])}
                        else:
                            reply["ok"] = False
                            reply["error"] = f"unknown mode {mode!r}"
                    except (ValueError, TypeError) as exc:
                        reply["ok"] = False
                        reply["error"] = str(exc)
        if reply.get("ok"):
            self._erreurs_reglages.pop(f"{reply['mode']}.toml", None)
        await self._reply(websocket, reply)
        if reply.get("ok") and reply.get("mode") == "app":
            # Le pack de sons s'applique immédiatement à tous les écrans déjà
            # connectés, contrairement à la config Indoor/Flint qui n'agit
            # qu'au prochain démarrage.
            await self.broadcast_state()

    def _mode_in_progress(self, mode: str) -> bool:
        """True if a match of this same mode is currently loaded and not
        finished (active, paused, or in emergency) -- saving new config
        values for that mode is blocked in that case, so nobody edits the
        rules of a competition while it's actually being shot."""
        return (
            self.engine is not None
            and self._current_mode_kind == mode
            and not self.engine.current_state.finished
        )

    # -- récupération après crash (instantané du match en cours) -----------

    def _save_snapshot(self) -> None:
        """Persiste l'état actuel du match, ou efface l'instantané s'il n'y
        a plus de match en cours (aucun engine, ou terminé -- fin
        naturelle ou stop() explicite) : rien à reprendre dans ce cas, un
        instantané qui traînerait redémarrerait un match déjà fini au
        prochain lancement."""
        if self.engine is None or self._current_mode_kind is None:
            config_store.clear_match_snapshot()
            return
        if self.engine.current_state.finished:
            config_store.clear_match_snapshot()
            return
        config_store.save_match_snapshot(
            {"mode_kind": self._current_mode_kind, "engine": self.engine.snapshot()}
        )

    def _try_restore_from_snapshot(self) -> None:
        """Best-effort, silencieux : toute reprise ratée (config changée
        depuis le plantage rendant l'index invalide, fichier corrompu,
        etc.) efface l'instantané et laisse le serveur démarrer sans match
        en cours, exactement comme sans plantage préalable -- ne doit
        jamais empêcher le démarrage du serveur."""
        snapshot = config_store.load_match_snapshot()
        if snapshot is None:
            return
        mode_kind = snapshot.get("mode_kind")
        engine_snapshot = snapshot.get("engine")
        if mode_kind not in ("indoor", "flint", "training") or not isinstance(
            engine_snapshot, dict
        ):
            config_store.clear_match_snapshot()
            return
        try:
            if mode_kind == "indoor":
                mode = IndoorMode(config_store.load_indoor_config())
            elif mode_kind == "training":
                mode = IndoorMode(CONFIG_ENTRAINEMENT)
            else:
                mode = FlintMode(config_store.load_flint_config())
            steps_len = len(mode.build_sequence())
            index = engine_snapshot.get("index")
            if not isinstance(index, int) or not (0 <= index < steps_len):
                raise ValueError("index hors bornes -- config modifiée depuis le plantage")
            self.engine = MatchEngine(
                mode,
                countdown_tick_seconds=self._countdown_tick_seconds,
                restore=engine_snapshot,
            )
            self._current_mode_kind = mode_kind
        except Exception:
            config_store.clear_match_snapshot()

    # -- background ticking -------------------------------------------------

    async def tick_loop(self) -> None:
        # Mesure le temps réellement écoulé entre deux ticks plutôt que de
        # supposer que TICK_INTERVAL s'est écoulé pile -- asyncio.sleep()
        # ne dort jamais exactement la durée demandée (dépend de la
        # granularité de l'ordonnanceur du système, plus grossière sous
        # Windows que sous Linux), et cette petite erreur, répétée à
        # chaque tick, dérive de façon perceptible sur une volée longue
        # (mesuré : plusieurs secondes d'écart sur 45s de walk-up Flint).
        # time.monotonic() n'est jamais affecté par un ajustement de
        # l'horloge système (contrairement à time.time()), ce qui compte
        # ici puisqu'on mesure un intervalle, pas une heure absolue.
        last_tick = time.monotonic()
        while True:
            try:
                await asyncio.sleep(TICK_INTERVAL)
                now = time.monotonic()
                elapsed = now - last_tick
                last_tick = now
                events = []
                async with self._lock:
                    if self.engine is not None:
                        self.engine.tick(elapsed)
                        events = self.engine.pop_pending_events()
                        if events:
                            state = self.engine.current_state
                            for event in events:
                                # countdown_tick exclu volontairement : se
                                # déclenche une fois par seconde dans les
                                # dernières secondes de CHAQUE volée --
                                # noierait le journal sans valeur diagnostique
                                # ajoutée (le passage à l'orange, lui, est déjà
                                # journalisé séparément via warning_orange).
                                if event == "countdown_tick":
                                    continue
                                logger.info(
                                    "Transition : %s (unité %d, volée %d%s, phase=%s)",
                                    event,
                                    state.unit_number,
                                    state.end_number,
                                    f", {state.current_turn}" if state.current_turn else "",
                                    state.phase.value,
                                )
                        # À chaque tick (~5x/seconde), pas seulement
                        # périodiquement : un instantané périodique trop
                        # espacé (auparavant toutes les 5s) peut être visible
                        # par les écrans -- en cas de redémarrage du serveur,
                        # la reprise se fait alors sur un temps plus ANCIEN
                        # que ce que l'écran affichait déjà (extrapolé
                        # localement pendant la coupure, voir display.html et
                        # docs/architecture.md), provoquant un retour en
                        # arrière visible du chrono affiché. Écrire un petit
                        # JSON à chaque tick reste bon marché (fichier local,
                        # quelques dizaines d'octets) -- réduit la fenêtre de
                        # péremption à ~200ms, imperceptible.
                        self._save_snapshot()
                await self.broadcast_state()
                if events:
                    await self._broadcast({"type": "events", "events": events})
            except asyncio.CancelledError:
                # Laisse la vraie annulation (arrêt propre du serveur, voir
                # ServerRuntime.stop) se propager normalement -- ne doit
                # surtout pas être avalée par le except Exception ci-dessous
                # (CancelledError hérite de BaseException depuis Python
                # 3.8, donc `except Exception` ne l'attraperait de toute
                # façon pas, mais autant être explicite).
                raise
            except Exception:
                # Ne doit JAMAIS arrêter la boucle silencieusement : sans
                # ce filet, une exception imprévue ici tuait la boucle de
                # décompte pour de bon, sans aucune erreur visible nulle
                # part -- le reste du serveur (connexions, réponse aux
                # commandes) continuait de fonctionner normalement à côté,
                # donc rien ne semblait "en panne" du point de vue d'un
                # client connecté, sinon un chrono figé indéfiniment.
                # Cause précise jamais identifiée avec certitude (voir
                # docs/architecture.md) -- ce filet capture la trace
                # complète pour la prochaine occurrence, et continue au
                # tick suivant plutôt que de laisser tout le décompte
                # mourir en silence.
                logger.exception("Erreur inattendue dans la boucle de décompte")

    # -- broadcasting ---------------------------------------------------------

    async def broadcast_state(self) -> None:
        """Envoie l'état courant à chaque client, chacun avec son propre
        contenu (un écran peut avoir un message ciblé, voir
        :meth:`_payload_for`)."""
        for ws in list(self.clients):
            self._envoi_pour(ws).etat_a_envoyer = True
        await self._ecouler(list(self.clients))

    async def _broadcast(self, payload: dict) -> None:
        clients = list(self.clients)
        for ws in clients:
            self._envoi_pour(ws).messages.append((time.monotonic(), payload))
        await self._ecouler(clients)

    async def _reply(self, websocket, payload: dict) -> None:
        """Envoie ``payload`` à un seul client (jamais en diffusion)."""
        if websocket is None:
            return
        self._envoi_pour(websocket).messages.append((time.monotonic(), payload))
        await self._ecouler([websocket])

    def _envoi_pour(self, websocket) -> _Envoi:
        return self._envois.setdefault(websocket, _Envoi())

    async def _ecouler(self, clients: list) -> None:
        """Lance l'envoi vers chaque client, sans jamais attendre un client
        lent : un seul téléphone en veille figeait sinon le chrono de tous
        les autres écrans (ticket #23). Un client déjà occupé n'est pas
        attendu ; il recevra l'état le plus récent quand il se débloquera,
        ou sera déconnecté après :data:`DELAI_CLIENT_BLOQUE`."""
        nouvelles = []
        for ws in clients:
            envoi = self._envoi_pour(ws)
            if envoi.tache is None:
                envoi.debut = time.monotonic()
                envoi.tache = asyncio.create_task(self._vider(ws, envoi))
                nouvelles.append(envoi.tache)
            elif time.monotonic() - envoi.debut > DELAI_CLIENT_BLOQUE:
                logger.warning("Client bloqué : déconnecté pour ne pas gêner les autres")
                envoi.tache.cancel()
                self._oublier(ws)
                # abort() et non close() : une fermeture polie attendrait la
                # réponse d'un appareil qui, justement, ne répond plus.
                transport = getattr(ws, "transport", None)
                if transport is not None:
                    transport.abort()
        if nouvelles:
            await asyncio.wait(nouvelles, timeout=ATTENTE_ENVOI)

    async def _vider(self, ws, envoi: _Envoi) -> None:
        try:
            while envoi.messages or envoi.etat_a_envoyer:
                if envoi.messages:
                    poste_a, payload = envoi.messages.popleft()
                    # Un signal sonore en retard tromperait les archers.
                    if (
                        payload["type"] == "events"
                        and time.monotonic() - poste_a > AGE_MAX_EVENEMENT
                    ):
                        continue
                else:
                    envoi.etat_a_envoyer = False
                    payload = self._payload_for(ws)
                await ws.send(json.dumps(payload))
                envoi.debut = time.monotonic()
            envoi.tache = None
        except Exception:
            self._oublier(ws)

    def _oublier(self, ws) -> None:
        self.clients.discard(ws)
        self._display_lanes.pop(ws, None)
        self._authenticated_connections.discard(ws)
        self._envois.pop(ws, None)

    def _payload_for(self, websocket) -> dict:
        state_dict = _state_to_dict(self.engine.current_state) if self.engine is not None else None
        lane = self._display_lanes.get(websocket)
        message = (
            self._lane_messages.get(lane) if lane and lane in self._lane_messages else self._message
        )

        def _lane_sort_key(lane: str):
            return (0, int(lane)) if lane.isdigit() else (1, lane)

        connected_lanes = sorted(
            {lane for lane in self._display_lanes.values() if lane != "apercu"},
            key=_lane_sort_key,
        )
        match_in_progress = self.engine is not None and not self.engine.current_state.finished
        return {
            "type": "state",
            "state": state_dict,
            "message": message,
            "language": self._language,
            "event_title": self._event_title,
            "connected_lanes": connected_lanes,
            "active_mode": self._current_mode_kind if match_in_progress else None,
            "sound_pack": self._sound_pack,
            "countdown_tick_seconds": self._countdown_tick_seconds,
            "phase_colors": self._phase_colors,
            "auth_required": self._auth_required(websocket),
            # Cibles que « Aller à... » peut atteindre dans ce match (la
            # page de contrôle s'en sert pour borner les champs et afficher
            # ce qui existe) -- None tant qu'aucun match n'est lancé.
            "goto_bounds": self.engine.goto_bounds() if self.engine is not None else None,
            # Ce que « Annuler » annulerait ("next", "stop", "restart",
            # "goto") ou None -- les pages grisent le bouton quand il n'y a
            # rien à annuler et affichent ce qui serait défait.
            "config_errors": self._erreurs_reglages,
            "undo_action": self.engine.undo_action() if self.engine is not None else None,
        }
