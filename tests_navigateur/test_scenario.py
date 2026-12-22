"""Scénario dans un vrai navigateur, contre un vrai serveur FletchTime.

À part de ``tests/`` : demande Chrome et ``selenium``, et dure plus longtemps.
Couvre ce que les tests unitaires ne voient pas -- ce que les pages affichent
réellement, surtout quand quelque chose tourne mal (voir ticket #23).

    pip install selenium websockets
    PYTHONPATH=src python -m unittest discover -s tests_navigateur -v

``FLETCHTIME_CHROME`` et ``FLETCHTIME_CHROMEDRIVER`` indiquent d'autres
exécutables si Selenium ne les trouve pas seul.
"""

from __future__ import annotations

import http.server
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

SRC = Path(__file__).resolve().parent.parent / "src"
ATTENTE = 15


def port_libre() -> int:
    with socket.socket() as sonde:
        sonde.bind(("127.0.0.1", 0))
        return sonde.getsockname()[1]


def ouvrir_chrome() -> webdriver.Chrome:
    options = webdriver.ChromeOptions()
    for argument in ("headless=new", "no-sandbox", "disable-dev-shm-usage", "disable-gpu"):
        options.add_argument(f"--{argument}")
    options.add_argument("--window-size=1280,720")
    options.set_capability("goog:loggingPrefs", {"browser": "ALL"})
    if chrome := os.environ.get("FLETCHTIME_CHROME"):
        options.binary_location = chrome
    return webdriver.Chrome(
        options=options, service=Service(os.environ.get("FLETCHTIME_CHROMEDRIVER"))
    )


class TestScenario(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.chrome = ouvrir_chrome()
        cls.addClassCleanup(cls.chrome.quit)

    def setUp(self) -> None:
        dossier = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(dossier.cleanup)
        self.dossier = Path(dossier.name)
        # Jamais 8765 : un port laissé en dur dans une page doit se voir.
        self.http, self.ws = port_libre(), port_libre()
        self.demarrer_serveur()
        self.addCleanup(self.couper_serveur)
        self.addCleanup(self.chrome.get, "about:blank")
        self.chrome.get_log("browser")  # vide la console

    # -- outils ---------------------------------------------------------------

    def demarrer_serveur(self) -> None:
        self.serveur = subprocess.Popen(
            [sys.executable, "-m", "fletchtime", "--headless"]
            + ["--http-port", str(self.http), "--ws-port", str(self.ws)],
            cwd=self.dossier,
            env={**os.environ, "PYTHONPATH": str(SRC)},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        fin = time.monotonic() + ATTENTE
        while time.monotonic() < fin:
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{self.http}/api/version", timeout=1)
                return
            except OSError:
                time.sleep(0.1)
        self.fail("le serveur ne répond pas")

    def couper_serveur(self) -> None:
        """Coupure brutale, comme une panne de courant ou de réseau."""
        self.serveur.send_signal(signal.SIGKILL)
        self.serveur.wait()

    def ouvrir(self, page: str) -> None:
        self.chrome.get(f"http://127.0.0.1:{self.http}/{page}")
        self.attendre("return typeof ws !== 'undefined' ? ws.readyState === 1 : isConnected")

    def js(self, script: str):
        return self.chrome.execute_script(script)

    def attendre(self, script: str, message: str = "") -> None:
        WebDriverWait(self.chrome, ATTENTE, 0.1).until(
            lambda _: self.js(script), message or f"jamais vrai : {script}"
        )

    def commander(self, *actions: str) -> None:
        """Commandes envoyées depuis la page ouverte, par sa propre adresse."""
        self.chrome.execute_async_script(
            """
            const [port, actions, fini] = arguments;
            const s = new WebSocket("ws://" + location.hostname + ":" + port);
            s.onopen = () => actions.forEach((a) => s.send(JSON.stringify({action: a})));
            let recus = 0;
            s.onmessage = () => { if (++recus > actions.length) { s.close(); fini(); } };
            """,
            self.ws,
            list(actions),
        )

    def appuyer(self, identifiant: str) -> None:
        self.attendre(f"return !document.getElementById('{identifiant}').disabled")
        self.chrome.find_element(By.ID, identifiant).click()

    def verifier_console(self) -> None:
        erreurs = [
            ligne["message"]
            for ligne in self.chrome.get_log("browser")
            if ligne["level"] == "SEVERE" and "assets/club/logo" not in ligne["message"]
        ]
        self.assertEqual(erreurs, [])

    # -- scénarios -------------------------------------------------------------

    def test_telecommande_demarrer_next_annuler_urgence(self) -> None:
        self.ouvrir("remote.html")
        ligne = "document.getElementById('state-line')"
        self.js("FletchGuard.setMode('off')")
        for bouton, phase in (
            ("start-indoor-btn", "red"),
            ("next-btn", "green"),
            ("undo-btn", "red"),
            ("next-btn", "green"),
            ("emergency-btn", "emergency"),
        ):
            self.appuyer(bouton)
            self.attendre(f"return {ligne}.dataset.phase === '{phase}'", f"{bouton} -> {phase}")
        # Pendant une urgence, rien d'autre ne doit pouvoir la lever.
        for bouton in ("next-btn", "undo-btn", "pause-btn"):
            self.assertTrue(self.js(f"return document.getElementById('{bouton}').disabled"), bouton)
        self.appuyer("resume-btn")
        self.attendre(f"return {ligne}.dataset.phase === 'green'")
        self.verifier_console()

    def test_appui_trop_court_sans_effet(self) -> None:
        self.ouvrir("remote.html")
        self.js("FletchGuard.setMode('hold')")
        self.appuyer("start-indoor-btn")
        self.attendre("return document.getElementById('toast').classList.contains('hint')")
        self.assertTrue(self.js("return lastState === null"))

    def test_pause_visible_et_figee_meme_pendant_une_coupure(self) -> None:
        self.ouvrir("display.html?lane=1")
        self.commander("start_indoor", "next", "pause")
        self.attendre("return root.className === 'phase-pause'", "la pause ne se voit pas")
        chrono = self.js("return timeEl.textContent")
        self.couper_serveur()
        self.attendre("return !isConnected")
        time.sleep(2.5)
        self.assertEqual(self.js("return timeEl.textContent"), chrono)
        self.assertEqual(self.js("return root.className"), "phase-pause")

    def test_urgence_reste_a_l_ecran_pendant_une_coupure(self) -> None:
        self.ouvrir("display.html?lane=1")
        self.commander("start_indoor", "next", "emergency")
        self.attendre("return root.className === 'phase-emergency'")
        self.couper_serveur()
        self.attendre("return !isConnected")
        time.sleep(0.5)
        self.assertEqual(self.js("return root.className"), "phase-emergency")
        self.assertEqual(self.js("return idleEl.style.display"), "none")

    def test_chrono_continue_pendant_une_coupure_puis_se_recale(self) -> None:
        self.ouvrir("display.html?lane=1")
        self.commander("start_indoor", "next")
        self.attendre("return root.className === 'phase-green'")
        avant = int(self.js("return timeEl.textContent"))
        self.couper_serveur()
        self.attendre(f"return Number(timeEl.textContent) <= {avant - 2}")
        self.demarrer_serveur()
        self.attendre("return isConnected && root.className === 'phase-green'")
        self.assertLess(int(self.js("return timeEl.textContent")), avant)

    def test_configuration_lue_sur_un_port_modifie(self) -> None:
        self.ouvrir("config.html")
        self.attendre("return document.getElementById('indoor-shoot_time').value === '240'")
        self.verifier_console()

    def test_reglage_abime_explique_sur_le_poste_de_controle(self) -> None:
        (self.dossier / "config" / "indoor.toml").write_text("shoot_time = 240,0\n")
        self.ouvrir("control.html")
        self.js("FletchGuard.setMode('off')")
        self.appuyer("start-indoor-btn")
        self.attendre(
            "return document.getElementById('config-errors').textContent.includes('indoor.toml')"
        )

    def test_son_bloque_signale_puis_debloque_au_toucher(self) -> None:
        self.ouvrir("display.html?lane=1")
        bandeau = "document.getElementById('sound-hint').style.display"
        self.attendre(f"return {bandeau} === 'block'")
        self.chrome.find_element(By.ID, "root").click()
        self.attendre(f"return {bandeau} === 'none'")

    def test_apprentissage_et_match_d_entrainement(self) -> None:
        self.chrome.get(f"http://127.0.0.1:{self.http}/learn.html")
        cases = self.chrome.find_elements(By.CSS_SELECTOR, "[data-step]")
        self.assertGreater(len(cases), 15)
        self.assertEqual(self.js("return [...document.querySelectorAll('[data-i18n]')]"
                                 ".filter((e) => !e.textContent.trim()).length"), 0)  # fmt: skip
        cases[0].click()
        self.chrome.refresh()
        self.assertTrue(self.js("return document.querySelector('[data-step]').checked"))
        self.js("resetSteps()")
        self.ouvrir("control.html")
        self.appuyer("start-training-btn")
        self.ouvrir("display.html?lane=1")
        self.attendre("return eventTitleBannerEl.textContent === 'ENTRAÎNEMENT'")
        self.assertEqual(self.js("return lastPayload.state.total_ends"), 2)

    def test_page_etrangere_refusee(self) -> None:
        class Muet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *_args) -> None:
                pass

        etranger = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Muet)
        threading.Thread(target=etranger.serve_forever, daemon=True).start()
        self.addCleanup(etranger.server_close)
        self.addCleanup(etranger.shutdown)
        self.chrome.get(f"http://127.0.0.1:{etranger.server_port}/")
        code, recus = self.chrome.execute_async_script(
            """
            const [port, fini] = arguments;
            const s = new WebSocket("ws://127.0.0.1:" + port);
            let recus = 0;
            s.onopen = () => s.send('{"action": "start_indoor"}');
            s.onmessage = () => { if (++recus > 3) s.close(); };
            s.onclose = (e) => fini([e.code, recus]);
            """,
            self.ws,
        )
        self.assertEqual((code, recus), (1008, 0))


if __name__ == "__main__":
    unittest.main()
