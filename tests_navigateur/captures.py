"""Refait les captures d'écran du manuel, depuis le vrai FletchTime.

PYTHONPATH=src python tests_navigateur/captures.py
"""

from __future__ import annotations

import time
from pathlib import Path

from test_scenario import TestScenario

SORTIE = Path(__file__).resolve().parent.parent / "src/fletchtime/web/screenshots"


class Captures(TestScenario):
    def runTest(self) -> None:
        self.ouvrir("control.html")
        self.js("localStorage.setItem('fletchtime_theme', 'dark')")
        self.js("send({action: 'set_event_title', value: 'Concours Indoor -- Février'})")
        self.capturer("index.html", 1100, 1080, "index")
        self.capturer("config.html", 1100, 760, "config")
        self.ouvrir("display.html?lane=1")
        self.js("document.getElementById('root').click()")
        self.commander("start_indoor", "next")
        self.attendre("return root.className === 'phase-green'")
        self.chrome.find_element("id", "root").click()
        self.capturer(None, 1280, 720, "display")
        self.chrome.switch_to.new_window("tab")
        self.capturer("control.html", 1100, 1500, "control")

    def capturer(self, page: str | None, largeur: int, hauteur: int, nom: str) -> None:
        self.chrome.execute_cdp_cmd(
            "Emulation.setDeviceMetricsOverride",
            {"width": largeur, "height": hauteur, "deviceScaleFactor": 1, "mobile": False},
        )
        if page:
            self.chrome.get(f"http://127.0.0.1:{self.http}/{page}")
        time.sleep(2)
        if nom == "index":  # jamais la vraie adresse de la machine dans le dépôt
            self.js("document.getElementById('lan-url').textContent = 'http://192.168.1.20:8000/'")
            self.js("document.getElementById('lan-line').hidden = false")
            self.js("document.getElementById('footer-version').textContent = ''")
        self.chrome.save_screenshot(str(SORTIE / f"{nom}.png"))


if __name__ == "__main__":
    import unittest

    resultat = unittest.TextTestRunner().run(unittest.TestSuite([Captures()]))
    raise SystemExit(not resultat.wasSuccessful())
