"""Garde-fous statiques sur la page télécommande (web/remote.html).

La page elle-même se vérifie avec un vrai navigateur (voir CLAUDE.md :
rendu réel, pas relecture) ; ces tests-ci attrapent seulement les dérives
bêtes qu'aucun rendu ne montre tout de suite : une action que le serveur ne
protège pas par mot de passe, une clé de traduction absente d'une langue.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from fletchtime.server.match_server import PROTECTED_ACTIONS

DOSSIER_WEB = Path(__file__).resolve().parent.parent / "src" / "fletchtime" / "web"
REMOTE = (DOSSIER_WEB / "remote.html").read_text(encoding="utf-8")
CONTROL = (DOSSIER_WEB / "control.html").read_text(encoding="utf-8")
I18N = (DOSSIER_WEB / "i18n.js").read_text(encoding="utf-8")

# Les neuf commandes de la télécommande -- et rien d'autre : pas de goto,
# pas de message, pas de réglage (c'est le rôle du poste de contrôle).
ACTIONS_ATTENDUES = {
    "start_indoor",
    "start_flint",
    "next",
    "pause",
    "play",
    "stop",
    "undo",
    "emergency",
    "resume",
}

# Boutons à appui long (voir press-guard.js). JAMAIS Urgence : un délai sur un
# signal de danger est pire qu'une urgence accidentelle, qui se reprend ;
# jamais non plus ce qui est sans risque (Pause, Reprendre, Reprise).
BOUTONS_PROTEGES = {"start-indoor-btn", "start-flint-btn", "next-btn", "stop-btn", "undo-btn"}
BOUTONS_TOUJOURS_IMMEDIATS = {"emergency-btn", "pause-btn", "play-btn", "resume-btn"}


def _cles_par_langue() -> dict[str, set[str]]:
    debut_en = I18N.index("\n  en: {")
    blocs = {"fr": I18N[:debut_en], "en": I18N[debut_en:]}
    return {langue: set(re.findall(r"^\s{4}(\w+):", bloc, re.M)) for langue, bloc in blocs.items()}


class TestPageTelecommande(unittest.TestCase):
    def test_envoie_exactement_les_neuf_commandes_prevues(self) -> None:
        envoyees = set(re.findall(r"press\(\{action:\s*'(\w+)'\}\)", REMOTE))
        self.assertEqual(envoyees, ACTIONS_ATTENDUES)

    def test_toutes_ses_commandes_sont_protegees_par_mot_de_passe(self) -> None:
        # Une commande absente de PROTECTED_ACTIONS serait exécutée sans
        # authentification même quand un mot de passe est configuré.
        self.assertEqual(ACTIONS_ATTENDUES - PROTECTED_ACTIONS, set())

    def test_chaque_bouton_a_sa_place_dans_le_pave(self) -> None:
        for identifiant in (
            "start-indoor-btn",
            "start-flint-btn",
            "next-btn",
            "pause-btn",
            "play-btn",
            "stop-btn",
            "undo-btn",
            "emergency-btn",
            "resume-btn",
        ):
            self.assertIn(f'id="{identifiant}"', REMOTE)
            self.assertRegex(REMOTE, rf"#{identifiant}\s*\{{\s*grid-area:")

    def test_les_cles_de_traduction_utilisees_existent_en_fr_et_en(self) -> None:
        utilisees = set(re.findall(r'data-i18n(?:-placeholder)?="(\w+)"', REMOTE))
        utilisees |= set(re.findall(r't\(currentLanguage,\s*"(\w+)"\)', REMOTE))
        utilisees |= set(re.findall(r'"(remotePhase\w+)"', REMOTE))
        self.assertTrue(utilisees)
        cles = _cles_par_langue()
        for langue, definies in cles.items():
            self.assertEqual(
                sorted(utilisees - definies), [], f"clés absentes de la langue {langue!r}"
            )

    # -- sécurité des appuis, annuler, droitier / gaucher --------------------------

    @staticmethod
    def _boutons_gardes(html: str) -> set[str]:
        return {
            m.group(1)
            for m in re.finditer(r'<button\b[^>]*\bid="([\w-]+)"[^>]*\bdata-guard\b', html)
        } | {
            m.group(1)
            for m in re.finditer(r'<button\b[^>]*\bdata-guard\b[^>]*\bid="([\w-]+)"', html)
        }

    def test_seuls_les_boutons_a_risque_ont_l_appui_long_sur_la_telecommande(self) -> None:
        self.assertEqual(self._boutons_gardes(REMOTE), BOUTONS_PROTEGES)

    def test_urgence_et_les_boutons_sans_risque_restent_immediats_partout(self) -> None:
        for page, html in (("remote.html", REMOTE), ("control.html", CONTROL)):
            gardes = self._boutons_gardes(html)
            self.assertEqual(
                gardes & BOUTONS_TOUJOURS_IMMEDIATS, set(), f"{page} : bouton sans risque protégé"
            )

    def test_le_poste_de_controle_protege_ses_boutons_a_risque(self) -> None:
        gardes = self._boutons_gardes(CONTROL)
        for bouton in (
            "start-indoor-btn",
            "start-flint-btn",
            "next-btn",
            "stop-btn",
            "restart-btn",
            "undo-btn",
            "goto-btn",
        ):
            self.assertIn(bouton, gardes)

    def test_les_deux_pages_chargent_le_script_de_l_appui_long(self) -> None:
        for html in (REMOTE, CONTROL):
            self.assertIn('<script src="press-guard.js"></script>', html)
        self.assertTrue((DOSSIER_WEB / "press-guard.js").is_file())

    def test_annuler_est_une_action_protegee_par_mot_de_passe(self) -> None:
        self.assertIn("undo", PROTECTED_ACTIONS)

    def test_les_noms_d_actions_annulables_sont_tous_traduits(self) -> None:
        # Ce que le moteur peut annoncer via undo_action() doit avoir un
        # libellé dans les deux langues (« Annulé : Next »...).
        from fletchtime.engine import IndoorConfig, IndoorMode, MatchEngine

        engine = MatchEngine(IndoorMode(IndoorConfig(series=1, ends_per_series=2)))
        annulables = set()
        for action in (engine.next, engine.restart, lambda: engine.goto(1, 2), engine.stop):
            action()
            annulables.add(engine.undo_action())
        self.assertEqual(annulables, {"next", "restart", "goto", "stop"})
        for langue, definies in _cles_par_langue().items():
            manquantes = {f"undoWhat_{a}" for a in annulables} - definies
            self.assertEqual(manquantes, set(), f"langue {langue!r}")

    def test_les_cles_des_reglages_et_d_annuler_existent_en_fr_et_en(self) -> None:
        voulues = {
            "undo", "undoNothing", "undoNoMatch", "undoDone", "guardHint", "guardTitle",
            "guardHold", "guardOff", "guardHelp", "handTitle", "handRight", "handLeft",
            "remoteSettings", "remoteSettingsClose",
        }  # fmt: skip
        for langue, definies in _cles_par_langue().items():
            self.assertEqual(voulues - definies, set(), f"langue {langue!r}")

    @staticmethod
    def _rangees(bloc: str) -> list[list[str]]:
        return [ligne.split() for ligne in re.findall(r'"([a-z ]+)"', bloc)]

    def test_la_grille_gauchere_est_le_miroir_exact_de_la_grille_droitiere(self) -> None:
        # Quatre blocs grid-template-areas : portrait droitier, paysage
        # droitier, portrait gaucher, paysage gaucher (dans cet ordre).
        blocs = re.findall(r"grid-template-areas:((?:\s*\"[a-z ]+\"\s*)+);", REMOTE)
        self.assertEqual(len(blocs), 4)
        droitier_p, droitier_l, gaucher_p, gaucher_l = map(self._rangees, blocs)
        self.assertEqual([r[::-1] for r in droitier_p], gaucher_p)
        self.assertEqual([r[::-1] for r in droitier_l], gaucher_l)
        for rangees in (droitier_p, droitier_l, gaucher_p, gaucher_l):
            zones = [z for r in rangees for z in r]
            self.assertEqual({"si", "sf", "nx", "pa", "pl", "st", "un", "em", "rs"}, set(zones))

    def test_le_panneau_de_controle_renvoie_vers_la_telecommande(self) -> None:
        self.assertIn('href="remote.html"', CONTROL)
        self.assertIn('data-i18n="remoteLink"', CONTROL)

    def test_pas_de_navigation_parasite_sur_la_telecommande(self) -> None:
        # Un lien vers l'extérieur (pied de page, GitHub...) sur une page
        # tout écran faite pour être tapée sans regarder est un piège :
        # seul le retour vers le poste de contrôle doit y figurer.
        liens = re.findall(r'<a\s[^>]*href="([^"]+)"', REMOTE)
        self.assertEqual(liens, ["control.html"])


if __name__ == "__main__":
    unittest.main()
