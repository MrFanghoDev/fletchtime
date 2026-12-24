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

Une fenêtre permet de démarrer le serveur et d'ouvrir les pages. Sans écran, ou
par script : `fletchtime --headless` (`fletchtime --headless --help` pour les
[options](https://mrfanghodev.github.io/fletchtime/dev-guide/index.html)).

## Installation

FletchTime s'installe sur un seul appareil ; les écrans n'ont besoin que d'un
navigateur.

### Sur un PC Windows ou Linux : le programme tout prêt

Rien d'autre à installer :

1. Télécharge `FletchTime-...-windows.zip` ou `FletchTime-...-linux.tar.gz`
   dans la [dernière version publiée](https://github.com/MrFanghoDev/fletchtime/releases/latest).
2. Décompresse l'archive dans un dossier à toi.
3. Lance `FletchTime.exe` (Windows) ou `./FletchTime` (Linux).

**Sous Windows**, accepte l'alerte du pare-feu pour les **réseaux privés**, sinon
les écrans ne pourront pas se connecter. FletchTime utilise deux ports, **8000**
et **8765** : les deux doivent être accessibles.

**Pour mettre à jour**, décompresse la nouvelle version dans un nouveau dossier,
puis copie dedans `config/` et `web/assets/` de l'ancien. Le détail est dans
[Installer et mettre à jour](https://mrfanghodev.github.io/fletchtime/user-guide/installation.html).

### Avec Python 3.11 ou plus : macOS, Pydroid 3 (Android) ou un autre PC

```bash
pip install fletchtime
fletchtime
```

Lance toujours FletchTime depuis le même dossier : c'est là qu'il range tes
réglages. Il n'y a pas de programme tout prêt pour macOS.

### Pour contribuer, ou réutiliser le moteur dans un autre projet

Voir le [guide développeur](https://mrfanghodev.github.io/fletchtime/dev-guide/index.html)
et [CONTRIBUTING.md](CONTRIBUTING.md).

Chaque version publiée contient aussi le paquet Python (`.whl`, `.tar.gz`) et
sa documentation (`FletchTime-...-docs.tar.gz`, à décompresser puis ouvrir
`index.html`).

## Plusieurs salles de compétition sur un même PC

Une copie du dossier par salle, avec des ports différents :
[marche à suivre](https://mrfanghodev.github.io/fletchtime/user-guide/plusieurs-salles.html).

## Contribuer

Envie de proposer un correctif, une idée, ou juste signaler un bug ? Voir
[CONTRIBUTING.md](CONTRIBUTING.md) (français/anglais) -- processus
volontairement simple, flux classique fork/branche/Pull Request.

Merci aux membres du club qui ont testé l'outil et proposé des idées au
fil du développement -- voir [REMERCIEMENTS.md](REMERCIEMENTS.md).

Une faille de sécurité à signaler ? Voir [SECURITY.md](SECURITY.md) --
pas d'Issue publique pour ça.

## Documentation

- **Pour l'utiliser** :
  [guide utilisateur](https://mrfanghodev.github.io/fletchtime/user-guide/index.html),
  avec l'installation et le manuel. Le manuel et « Apprendre en 15 minutes » sont
  aussi dans l'application, sans Internet.
- **Découvrir FletchTime pour son club** :
  [premier-club](https://mrfanghodev.github.io/fletchtime/premier-club.html).
- **Pour y contribuer** :
  [guide développeur](https://mrfanghodev.github.io/fletchtime/dev-guide/index.html),
  sources dans `docs/`. En local :

  ```bash
  pip install -e ".[docs]"
  sphinx-build -b html docs docs/_build/html
  ```

  Tests, outils et publication d'une version : voir le
  [guide développeur](docs/dev-guide/index.md).
