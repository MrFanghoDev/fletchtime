<img src="https://mrfanghodev.github.io/fletchtime/_static/logo.svg" width="80" height="80" alt="FletchTime logo">

[![Documentation](https://img.shields.io/badge/GitHub%20Pages-Documentation-d1a13d?logo=github)](https://mrfanghodev.github.io/fletchtime/)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml)
[![Licence](https://img.shields.io/github/license/MrFanghoDev/fletchtime)](LICENSE)
[![Tests](https://github.com/MrFanghoDev/fletchtime/actions/workflows/test.yml/badge.svg?branch=master)](https://github.com/MrFanghoDev/fletchtime/actions/workflows/test.yml)
[![PyPI](https://img.shields.io/pypi/v/fletchtime)](https://pypi.org/project/fletchtime/)

# FletchTime

**[Lire la documentation en ligne](https://mrfanghodev.github.io/fletchtime/)**

Logiciel open source de gestion du temps pour compétitions d'archerie FFTL
(Indoor et Flint), pensé pour être simple à déployer sur un réseau local
multi-écrans et à paramétrer sans compétences techniques.

**Première fois ?** Installe-le, puis ouvre « Apprendre en 15 minutes » depuis la
page d'accueil de l'application.

Se lance avec une fenêtre graphique (démarrage/arrêt du serveur, liens
rapides vers les pages, journal réseau) sur toutes les plateformes, y
compris Pydroid 3. Ajoute `--headless` pour retrouver l'ancien mode
terminal (aussi utilisé automatiquement si la fenêtre ne peut pas se
charger, ex. `customtkinter` absent).

En mode terminal, `fletchtime --headless --help` liste toutes les
options -- notamment `-v`/`--verbose` et `-d`/`--debug` (plus de détail
dans le journal), et `--http-port`/`--ws-port` pour remplacer les ports
configurés le temps d'un seul lancement (ex. plusieurs salles de
compétition sur un même PC via un script, sans dossier séparé par salle
-- voir plus bas pour l'approche par copie de dossier).

## Installation

Trois façons d'obtenir et faire tourner FletchTime, selon ton matériel --
toutes lancent le **même** serveur complet (contrôle + affichage + tout le
nécessaire), pas juste un morceau :

### 1. `pip install fletchtime` -- Android (Pydroid 3), PC, n'importe où avec Python

```bash
pip install fletchtime    # menu ☰ → Pip → chercher "fletchtime" sur Pydroid
python -m fletchtime       # ou juste : fletchtime
```

Les données propres à ton club (logo, bannières, images de cible, packs de
sons, réglages) se créent automatiquement dans le dossier **depuis lequel tu
lances la commande** au premier démarrage -- lance-la toujours depuis le
même dossier pour retrouver tes réglages d'une fois sur l'autre.

Sans passer par PyPI (depuis un clone du dépôt) :

```bash
git clone https://github.com/MrFanghoDev/fletchtime.git && cd fletchtime
pip install -e .
python run_server.py       # raccourci équivalent à `python -m fletchtime`
```

### 2. Exécutable autoporteur (Windows / Linux) -- PC dédié, sans Python

Télécharge `FletchTime-<version>-windows.zip` ou
`FletchTime-<version>-linux.tar.gz` (ex. `FletchTime-v0.4.1-windows.zip`)
depuis les [Releases GitHub](https://github.com/MrFanghoDev/fletchtime/releases),
décompresse, lance `FletchTime.exe` (Windows) ou `./FletchTime` (Linux).
Aucune installation de Python nécessaire. Depuis la v0.4.1, l'archive ne
contient que l'exécutable et un dossier `_internal/` (le programme
lui-même : ne pas y toucher). Les dossiers `config/`, `web/assets/...` et `logs/` sont créés
automatiquement à côté de l'exécutable au premier lancement s'ils manquent :
c'est là que le club met ses réglages, son logo et ses sons.

**Mise à jour** : décompresse la nouvelle version dans un dossier neuf, puis
recopie-y `config/` et `web/assets/` de l'ancienne. (Avant la v0.4.1,
l'archive posait tous les fichiers du programme à plat à côté de
l'exécutable : en décompressant par-dessus une ancienne installation, les
anciens fichiers restent en place sans gêner, mais un dossier neuf est plus
propre.)

**Pas d'exécutable macOS pour l'instant** : après plusieurs tentatives de
correction infructueuses sur un bug d'empaquetage reproductible
(`ModuleNotFoundError` au lancement), retiré de la matrice de build --
voir `docs/dev-guide/historique.md` pour le détail de l'investigation. Sur
macOS, installe via `pip install fletchtime` (option 1 ci-dessus) en
attendant.

Chaque Release inclut aussi `FletchTime-<version>-docs.tar.gz` : la
documentation technique (Sphinx) telle qu'elle était pour ce tag précis --
contrairement à la version publiée sur GitHub Pages (toujours la dernière
version publiée), utile pour consulter la doc correspondant exactement à une
version installée. Décompresse et ouvre `index.html`.

Le wheel et le sdist (`fletchtime-<version>-py3-none-any.whl`,
`fletchtime-<version>.tar.gz`) sont eux aussi joints à chaque Release --
permet d'installer le paquet directement depuis GitHub
(`pip install fletchtime-<version>-py3-none-any.whl`) sans dépendre de
PyPI.

**Windows -- pare-feu** : au premier lancement, Windows affiche une alerte
"Le Pare-feu Windows Defender a bloqué certaines fonctionnalités de cette
application" -- coche au moins **Réseaux privés** puis clique **Autoriser
l'accès**. Sans ça, le serveur démarre normalement et fonctionne depuis
l'appareil qui l'héberge, mais reste **injoignable depuis les autres
appareils** (tablettes/PC de pas de tir) sur le même réseau WiFi. Si
l'alerte a été fermée par erreur ou n'est jamais apparue : *Paramètres
Windows → Confidentialité et sécurité → Pare-feu Windows Defender →
Autoriser une application via le pare-feu* -- coche `FletchTime.exe` pour
les réseaux privés.

**Ports réseau utilisés** : **8000** en HTTP (pages web) et **8765** en
WebSocket (synchronisation temps réel) par défaut -- deux ports séparés,
tous deux nécessaires, modifiables (fenêtre graphique, `config/gui.toml`,
ou `--http-port`/`--ws-port` en ligne de commande). Si le serveur tourne
dans un conteneur/VM (Docker, WSL2...), les deux doivent être redirigés
vers l'hôte, pas seulement le port HTTP : sans le port WebSocket, les
pages se chargent normalement mais restent bloquées sur "en attente de
connexion" indéfiniment (la synchronisation temps réel ne peut jamais
s'établir).

Pour construire ces exécutables toi-même :
voir `.github/workflows/build.yml` et `fletchtime.spec` (PyInstaller). Un
`git tag v0.1.0 && git push --tags` déclenche la construction et publie les
deux archives automatiquement.

### 3. `import fletchtime.engine` -- pour réutiliser juste le moteur de séquencement

Le moteur (`fletchtime.engine`, pur Python, zéro dépendance) est aussi
utilisable seul dans un autre projet, sans le serveur ni les pages web :

```python
from fletchtime.engine import IndoorMode, IndoorConfig, MatchEngine
engine = MatchEngine(IndoorMode(IndoorConfig()))
```

## Plusieurs salles de compétition sur un même PC

Chaque installation de FletchTime (dossier `pip install`, ou dossier de
l'exécutable autoporteur) fait tourner **une seule salle** -- son propre
match, sa propre urgence, sa propre config. Pour plusieurs salles en
parallèle sur le même PC :

1. **Copie le dossier FletchTime une fois par salle** (ex. `salle-A/`,
   `salle-B/`) -- ça isole automatiquement `config/` (temps de tir,
   urgence...), les journaux, et l'instantané de récupération après
   plantage : chaque copie a sa propre urgence, indépendante des autres.
2. Dans la fenêtre de chaque copie, section **Ports (HTTP/WS)** : donne
   des ports différents à chaque salle (ex. salle A garde `8000`/`8765`
   par défaut, salle B passe à `8001`/`8766`) -- **Appliquer** redémarre
   le serveur automatiquement si besoin.
3. Lance chaque copie séparément. Les écrans de chaque salle se
   connectent à l'adresse (IP + port) affichée dans la fenêtre de leur
   salle respective.

**Windows** : le pare-feu autorise généralement par chemin d'exécutable --
avec des copies de dossier séparées, prévoir de valider l'alerte une fois
par copie au premier lancement.

## Contribuer

Envie de proposer un correctif, une idée, ou juste signaler un bug ? Voir
[CONTRIBUTING.md](CONTRIBUTING.md) (français/anglais) -- processus
volontairement simple, flux classique fork/branche/Pull Request.

Merci aux membres du club qui ont testé l'outil et proposé des idées au
fil du développement -- voir [REMERCIEMENTS.md](REMERCIEMENTS.md).

Une faille de sécurité à signaler ? Voir [SECURITY.md](SECURITY.md) --
pas d'Issue publique pour ça.

## Documentation

- **Apprendre en 15 minutes** et **manuel utilisateur** : dans l'application,
  depuis sa page d'accueil. Fonctionnent sans Internet.
- **Découvrir FletchTime pour son club** :
  [premier-club](https://mrfanghodev.github.io/fletchtime/premier-club.html).
- **Documentation développeur** :
  [mrfanghodev.github.io/fletchtime](https://mrfanghodev.github.io/fletchtime/)
  (dernière version publiée), sources dans `docs/`. En local :

  ```bash
  pip install -e ".[docs]"
  sphinx-build -b html docs docs/_build/html
  ```

  Tests, outils et publication d'une version : voir le
  [guide développeur](docs/dev-guide/index.md).
