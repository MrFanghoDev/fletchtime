# Feuille de route

Ce qui a été livré, et pourquoi, se trouve dans les
[notes de version](https://github.com/MrFanghoDev/fletchtime/releases) et les
[tickets fermés](https://github.com/MrFanghoDev/fletchtime/issues?q=is%3Aissue+is%3Aclosed).
Cette page ne garde que ce qui reste à faire et ce qui a été écarté.

## Où en est le projet

Moteur Indoor et Flint, serveur temps réel, écrans, poste de contrôle, télécommande,
sons, fenêtre graphique, exécutables Windows/Linux, paquet PyPI, manuel et page
d'apprentissage : livrés et utilisables.

## À décider avec la FFTL

Écarts relevés avec le règlement IFAA 2021-2022 (ticket #23) :

- volée d'essai non comptée, de 3 minutes au plus ;
- temps du walk-up : 45 s par flèche aujourd'hui, 3 minutes par volée dans le
  règlement ;
- correction du temps restant à la reprise d'une urgence : demandée par
  {doc}`specifications`, prévue dans le moteur, pas encore dans les pages ;
- pause de 15 minutes entre deux unités Flint, et rattrapage de flèches après une
  panne de matériel.

## À améliorer

- **Première utilisation en concours** : jusqu'ici, seulement de petites parties avec
  quelques archers.
- Essais sur de vrais téléphones en veille et sous Windows.
- Code commun aux pages web (connexion, mot de passe), aujourd'hui recopié.
- `MatchServer.handle_command` à découper.

## Écarté volontairement

- **Application installable (PWA)** : pas utile pour l'usage réel du club.
- **Exécutable macOS** : bug d'empaquetage jamais résolu, sans machine pour le
  reproduire ; `pip install fletchtime` fonctionne. Voir {doc}`dev-guide/historique`.
- **Documentation versionnée en ligne** : chaque Release contient l'archive de sa doc.
- **Serveur sur Android sans Pydroid** : les téléphones servent d'écrans, un PC héberge.
- **HTTPS et liste blanche d'adresses** : disproportionnés sur un réseau de concours.
