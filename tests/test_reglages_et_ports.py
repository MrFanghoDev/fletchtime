"""Non-régression du ticket #23, points 7 à 9 : réglages abîmés, port pris."""

from __future__ import annotations

import asyncio
import json
import socket
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fletchtime import runtime as module_runtime
from fletchtime.runtime import DemarrageImpossible, ServerRuntime
from fletchtime.server import config_store
from fletchtime.server.match_server import MatchServer

FICHIERS = ("INDOOR_TOML", "FLINT_TOML", "APP_TOML", "AUTH_TOML", "GUI_TOML", "MATCH_STATE_JSON")


class Client:
    def __init__(self) -> None:
        self.recus: list[dict] = []

    async def send(self, message: str) -> None:
        self.recus.append(json.loads(message))


def isoler(test: unittest.TestCase) -> Path:
    tmp = tempfile.TemporaryDirectory()
    test.addCleanup(tmp.cleanup)
    for nom in FICHIERS:
        chemin = Path(tmp.name) / getattr(config_store, nom).name
        patch = mock.patch.object(config_store, nom, chemin)
        patch.start()
        test.addCleanup(patch.stop)
    return Path(tmp.name)


class TestReglages(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.dossier = isoler(self)

    async def _cmd(self, serveur: MatchServer, **champs) -> list[dict]:
        client = Client()
        await serveur.register(client)
        await serveur.handle_command(json.dumps(champs), client)
        return client.recus

    async def test_reglage_invalide_refuse_de_demarrer_et_dit_pourquoi(self) -> None:
        for texte in ("shoot_time = 240,0\n", "shoot_time = 20.0\n", 'shoot_time = "240"\n'):
            with self.subTest(texte=texte):
                (self.dossier / "indoor.toml").write_text(texte)
                serveur = MatchServer()
                recus = await self._cmd(serveur, action="start_indoor")
                self.assertIsNone(serveur.engine)
                refus = [m for m in recus if m["type"] == "start_result"]
                self.assertEqual([m["file"] for m in refus], ["indoor.toml"])
                self.assertTrue(refus[0]["error"])
                self.assertIn("indoor.toml", recus[-1]["config_errors"])

    async def test_le_message_disparait_une_fois_le_fichier_repare(self) -> None:
        (self.dossier / "indoor.toml").write_text("shoot_time = \n")
        serveur = MatchServer()
        (self.dossier / "indoor.toml").write_text("shoot_time = 200.0\n")
        recus = await self._cmd(serveur, action="start_indoor")
        self.assertIsNotNone(serveur.engine)
        self.assertEqual(recus[-1]["config_errors"], {})

    async def test_la_page_de_configuration_s_ouvre_et_repare(self) -> None:
        for nom in ("indoor", "flint", "app"):
            (self.dossier / f"{nom}.toml").write_text("= cassé")
        serveur = MatchServer()
        recus = await self._cmd(serveur, action="get_config")
        self.assertEqual(recus[-1]["indoor"]["shoot_time"], 240.0)
        for nom in ("indoor", "flint", "app"):
            recus = await self._cmd(serveur, action="save_config", mode=nom, values={})
            self.assertTrue(any(m.get("ok") for m in recus), nom)
        self.assertEqual(serveur._erreurs_reglages, {})
        MatchServer()._payload_for(None)

    def test_marque_bom_acceptee(self) -> None:
        (self.dossier / "indoor.toml").write_bytes(b"\xef\xbb\xbfshoot_time = 200.0\n")
        self.assertEqual(config_store.load_indoor_config().shoot_time, 200.0)

    async def test_app_ou_gui_invalide_n_empeche_pas_de_demarrer(self) -> None:
        (self.dossier / "app.toml").write_text("sound_pack = classic\n")
        (self.dossier / "gui.toml").write_text("http_port = \n")
        serveur = MatchServer()
        self.assertEqual(serveur._sound_pack, "classic")
        self.assertEqual(config_store.load_gui_config()["http_port"], 8000)
        await self._cmd(serveur, action="start_indoor")
        self.assertIsNotNone(serveur.engine)

    async def test_mot_de_passe_illisible_verrouille_au_lieu_d_ouvrir(self) -> None:
        (self.dossier / "auth.toml").write_text('password = "oubli\n')
        serveur = MatchServer()
        recus = await self._cmd(serveur, action="start_indoor")
        self.assertIsNone(serveur.engine)
        self.assertIn("auth.toml", recus[0]["config_errors"])
        self.assertEqual(recus[-1]["type"], "auth_required")


class TestPorts(unittest.TestCase):
    def setUp(self) -> None:
        isoler(self)
        self.occupe = socket.socket()
        self.addCleanup(self.occupe.close)
        self.occupe.bind(("0.0.0.0", 0))
        self.occupe.listen()
        self.pris = self.occupe.getsockname()[1]
        with socket.socket() as libre:
            libre.bind(("0.0.0.0", 0))
            self.libre = libre.getsockname()[1]

    def _verifier_echec_propre(self, runtime: ServerRuntime) -> None:
        with self.assertRaises(DemarrageImpossible) as capture:
            runtime.start()
        self.assertEqual(capture.exception.port, self.pris)
        self.assertFalse(runtime.is_running)
        runtime.stop()  # ne lève pas

    def test_port_http_deja_pris(self) -> None:
        self._verifier_echec_propre(ServerRuntime(".", ".", self.pris, self.libre))

    def test_port_websocket_deja_pris(self) -> None:
        async def refuse(*_args, **_kwargs) -> None:
            await asyncio.sleep(0)
            raise OSError("address in use")

        with mock.patch.object(module_runtime, "run_ws_server", refuse):
            runtime = ServerRuntime(".", ".", self.libre, self.pris)
            self._verifier_echec_propre(runtime)
        with socket.socket() as sonde:  # le port HTTP a bien été rendu
            sonde.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sonde.bind(("0.0.0.0", self.libre))


if __name__ == "__main__":
    unittest.main()
