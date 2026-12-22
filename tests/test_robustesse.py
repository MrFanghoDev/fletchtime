"""Non-régression du ticket #23 : écran lent, urgence, pause, origine."""

from __future__ import annotations

import asyncio
import json
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from fletchtime.engine import IndoorConfig, IndoorMode, MatchEngine, Phase
from fletchtime.engine import engine as module_moteur
from fletchtime.server import config_store, match_server
from fletchtime.server.match_server import MatchServer
from fletchtime.server.ws_server import origine_autorisee

WEB = Path(__file__).resolve().parent.parent / "src" / "fletchtime" / "web"


class Client:
    def __init__(self) -> None:
        self.recus: list[dict] = []

    async def send(self, message: str) -> None:
        self.recus.append(json.loads(message))


class ClientBloque(Client):
    """Téléphone en veille : l'envoi ne se termine jamais."""

    def __init__(self) -> None:
        super().__init__()
        self.transport = mock.Mock()

    async def send(self, message: str) -> None:
        await asyncio.Event().wait()


class TestServeur(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patch = mock.patch.object(
            config_store, "MATCH_STATE_JSON", Path(tmp.name) / "match_state.json"
        )
        patch.start()
        self.addCleanup(patch.stop)
        self.serveur = MatchServer()
        self.sain = Client()

    async def _cmd(self, action: str, **champs) -> None:
        await self.serveur.handle_command(json.dumps({"action": action, **champs}), self.sain)

    async def test_un_client_bloque_ne_retarde_pas_les_autres(self) -> None:
        bloque = ClientBloque()
        await self.serveur.register(bloque)
        await self.serveur.register(self.sain)
        await self._cmd("start_indoor")
        avant = len(self.sain.recus)

        async def diffuser() -> None:
            for _ in range(20):
                await self.serveur.broadcast_state()

        # Pas de durée mesurée (une machine chargée fausserait le test) : avec
        # ces délais, attendre le client bloqué une seule fois durerait une heure.
        with (
            mock.patch.object(match_server, "ATTENTE_ENVOI", 3600),
            mock.patch.object(match_server, "DELAI_CLIENT_BLOQUE", 3600),
        ):
            await asyncio.wait_for(diffuser(), timeout=30)
        self.assertEqual(len(self.sain.recus) - avant, 20)

    async def test_un_client_bloque_finit_deconnecte(self) -> None:
        bloque = ClientBloque()
        await self.serveur.register(bloque)
        with mock.patch.object(match_server, "DELAI_CLIENT_BLOQUE", 0.0):
            await self.serveur.broadcast_state()
        bloque.transport.abort.assert_called_once()
        self.assertNotIn(bloque, self.serveur.clients)

    async def test_urgence_seules_reprise_et_arret_agissent(self) -> None:
        await self.serveur.register(self.sain)
        await self._cmd("start_indoor")
        await self._cmd("next")
        await self._cmd("emergency")
        for action in sorted(match_server.ACTIONS_BLOQUEES_EN_URGENCE):
            await self._cmd(action, unit=1, end=2)
            self.assertEqual(self.serveur.engine.current_state.phase, Phase.EMERGENCY, action)
        raisons = [m["type"] for m in self.sain.recus if m.get("reason") == "emergency"]
        self.assertEqual(sorted(raisons), ["goto_result", "undo_result"])
        await self._cmd("resume")
        self.assertEqual(self.serveur.engine.current_state.phase, Phase.GREEN)

    async def test_entrainement_sans_remplacer_un_match_et_repris_apres_plantage(self) -> None:
        await self.serveur.register(self.sain)
        await self._cmd("start_indoor")
        await self._cmd("start_training")
        self.assertEqual(self.sain.recus[-1]["active_mode"], "indoor")
        await self._cmd("stop")
        await self._cmd("start_training")
        await self._cmd("next")
        self.assertEqual(self.sain.recus[-1]["active_mode"], "training")
        self.assertEqual(self.sain.recus[-1]["state"]["time_left"], 30.0)
        repris = MatchServer()._payload_for(None)
        self.assertEqual(repris["active_mode"], "training")
        self.assertEqual(repris["state"]["total_ends"], 2)

    async def test_mauvais_mot_de_passe_fait_attendre(self) -> None:
        self.serveur._password = "secret"
        with mock.patch.object(match_server, "DELAI_MOT_DE_PASSE_FAUX", 0.05):
            debut = time.monotonic()
            await asyncio.gather(*(self._cmd("authenticate", password="non") for _ in range(4)))
        self.assertGreaterEqual(time.monotonic() - debut, 0.2)  # l'un après l'autre
        await self._cmd("authenticate", password="secret")
        self.assertTrue(self.sain.recus[-1]["ok"])


class TestMoteur(unittest.TestCase):
    def setUp(self) -> None:
        self.moteur = MatchEngine(IndoorMode(IndoorConfig()))
        self.moteur.next()

    def test_la_pause_est_dans_l_etat_et_next_la_leve(self) -> None:
        self.moteur.pause()
        self.assertTrue(self.moteur.current_state.paused)
        self.assertFalse(self.moteur.next().paused)
        self.assertEqual(self.moteur.tick(4).time_left, 6)

    def test_annuler_expire_pendant_un_tir_normal(self) -> None:
        self.assertEqual(self.moteur.undo_action(), "next")
        plus_tard = time.monotonic() + module_moteur.UNDO_WINDOW + 1
        with mock.patch.object(module_moteur.time, "monotonic", return_value=plus_tard):
            self.assertIsNone(self.moteur.undo_action())
            avant = self.moteur.current_state
            self.assertEqual(self.moteur.undo(), avant)

    def test_annuler_un_arret_reste_possible_plus_tard(self) -> None:
        self.moteur.stop()
        plus_tard = time.monotonic() + 3600
        with mock.patch.object(module_moteur.time, "monotonic", return_value=plus_tard):
            self.assertEqual(self.moteur.undo_action(), "stop")

    def test_annuler_ne_leve_jamais_une_urgence(self) -> None:
        self.moteur.emergency()
        self.assertIsNone(self.moteur.undo_action())
        self.assertEqual(self.moteur.undo().phase, Phase.EMERGENCY)


class TestOrigine(unittest.TestCase):
    def test_origines(self) -> None:
        for origin, host, attendu in (
            ("http://192.168.1.20:8000", "192.168.1.20:8765", True),
            ("http://127.0.0.1:8000", "127.0.0.1:8765", True),
            ("http://localhost:8000", "localhost:8765", True),
            ("http://pc-club:8000", "pc-club:8765", True),
            ("http://pc.local:8000", "pc.local:8765", True),
            ("http://[::1]:8000", "[::1]:8765", True),
            (None, "127.0.0.1:8765", True),
            ("https://site.example", "127.0.0.1:8765", False),
            ("http://site.example:8000", "site.example:8765", False),
            ("http://127.0.0.1:3000", "127.0.0.1:8765", False),
            ("http://127.0.0.1:8000", "192.168.1.20:8765", False),
            ("null", "127.0.0.1:8765", False),
            ("http://127.0.0.1:abc", "127.0.0.1:8765", False),
            ("http://127.0.0.1:8000", None, False),
        ):
            with self.subTest(origin=origin, host=host):
                self.assertEqual(origine_autorisee(origin, host, 8000), attendu)


class TestPages(unittest.TestCase):
    def test_aucune_page_n_ouvre_un_port_websocket_en_dur(self) -> None:
        for page in WEB.glob("*.html"):
            texte = page.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"new WebSocket\([^)]*\d{4}", texte), page.name)


if __name__ == "__main__":
    unittest.main()
