"""Disposition de l'exécutable PyInstaller (layout ``_internal/`` par défaut).

Empaqueté, FletchTime distingue deux dossiers :

- ce que PyInstaller embarque (pages ``web/``, ``_defaults/``, modèles de
  réglages) -> ``sys._MEIPASS``, soit ``<exe>/_internal/`` ;
- ce que le club modifie (``config/``, ``web/assets/``, ``logs/``) -> à côté
  de l'exécutable, créé au premier lancement.

Le rendu réel (vrai build, serveur qui répond) se vérifie à part ; ces
tests-ci attrapent seulement une confusion entre les deux dossiers.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fletchtime import __main__ as principal


class TestDossiersGeles(unittest.TestCase):
    def test_pages_dans_le_contenu_embarque_donnees_a_cote_de_l_exe(self) -> None:
        exe = Path("/opt/FletchTime/FletchTime.exe")
        embarque = Path("/opt/FletchTime/_internal")
        with (
            mock.patch.object(sys, "frozen", True, create=True),
            mock.patch.object(sys, "executable", str(exe)),
            mock.patch.object(sys, "_MEIPASS", str(embarque), create=True),
        ):
            self.assertEqual(principal._app_web_dir(), embarque / "web")
            self.assertEqual(principal._data_root(), exe.resolve().parent)


class TestPremierLancement(unittest.TestCase):
    def _fabriquer_contenu_embarque(self, racine: Path) -> Path:
        web = racine / "_internal" / "web"
        (web / "_defaults" / "targets").mkdir(parents=True)
        (web / "_defaults" / "targets" / "x.svg").write_text("<svg/>")
        config = racine / "_internal" / "config"
        config.mkdir()
        for nom in ("app.toml", "indoor.toml", "flint.toml", "auth.toml"):
            (config / nom).write_text(f"# modèle {nom}\n")
        return web

    def test_gele_copie_les_modeles_a_cote_de_l_exe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            racine = Path(tmp)
            web = self._fabriquer_contenu_embarque(racine)
            with mock.patch.object(sys, "frozen", True, create=True):
                principal.ensure_directories(racine, web)
            presents = sorted(p.name for p in (racine / "config").iterdir())
            # auth.toml (secret possible) n'est jamais un modèle à distribuer.
            self.assertEqual(presents, ["app.toml", "flint.toml", "indoor.toml"])
            self.assertTrue((racine / "web" / "assets" / "targets" / "x.svg").is_file())

    def test_gele_n_ecrase_pas_un_reglage_du_club(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            racine = Path(tmp)
            web = self._fabriquer_contenu_embarque(racine)
            (racine / "config").mkdir()
            (racine / "config" / "indoor.toml").write_text("series = 9\n")
            with mock.patch.object(sys, "frozen", True, create=True):
                principal.ensure_directories(racine, web)
            self.assertEqual((racine / "config" / "indoor.toml").read_text(), "series = 9\n")

    def test_hors_gele_ne_copie_aucun_modele(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            racine = Path(tmp)
            web = self._fabriquer_contenu_embarque(racine)
            principal.ensure_directories(racine, web)
            self.assertEqual(list((racine / "config").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
