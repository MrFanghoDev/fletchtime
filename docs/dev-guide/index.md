# Guide développeur

Le mode d'emploi pour contribuer au projet : installer, tester, ajouter un mode,
publier. Les raisons des choix et les pièges rencontrés sont dans {doc}`historique`.

## Installation de l'environnement de développement

Il faut Python 3.11 ou plus. Trois dépendances : `websockets` pour le serveur,
`customtkinter` et `Pillow` pour la fenêtre (sans elles, FletchTime bascule en mode
terminal).

```bash
git clone https://github.com/MrFanghoDev/fletchtime.git
cd fletchtime
pip install -e ".[dev]"         # FletchTime, Black et Ruff
pip install -e ".[docs]"        # optionnel, pour construire cette doc
```

Aucun environnement virtuel n'est strictement nécessaire (le projet est
volontairement minimal en dépendances, y compris pour rester installable
depuis Pydroid 3 sur Android -- voir {doc}`historique`), mais rien
n'empêche d'en utiliser un si tu préfères isoler ton installation.

## Lancer les tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

ou, de façon équivalente et sans variable d'environnement à poser (pensé
pour tourner directement depuis Pydroid) :

```bash
python3 run_tests.py
```

Un scénario à part, `tests_navigateur/`, ouvre les pages dans un vrai Chrome
contre un vrai serveur (pause, urgence, coupure réseau, port modifié, son
bloqué...). La CI le lance à chaque push. En local, il demande Chrome :

```bash
pip install selenium websockets
PYTHONPATH=src python3 -m unittest discover -s tests_navigateur -v
```

Les captures du manuel se refont avec
`PYTHONPATH=src python3 tests_navigateur/captures.py`, à relancer quand une page
change d'aspect.

Toute modification du comportement d'une page web mérite d'y être couverte : les
tests de `tests/` ne voient pas ce que les pages affichent.

Tous les tests sont en `unittest` (stdlib), aucune dépendance de test à
installer. Le paquet `websockets` n'est pas nécessaire pour lancer les
tests : la logique serveur (`fletchtime.server.match_server`) est testée via
un faux client WebSocket (`FakeWebSocket` dans `tests/test_match_server.py`),
justement pour rester testable dans un environnement qui n'a pas accès au
réseau.

## Gestion de version (automatique depuis les tags git)

Aucune ligne `version = "..."` à maintenir dans `pyproject.toml` : la version
est dérivée automatiquement du tag git le plus proche par
[`setuptools_scm`](https://github.com/pypa/setuptools_scm) (voir la section
`[tool.setuptools_scm]` de `pyproject.toml`).

- Sur un commit qui correspond exactement à un tag (`v0.1.2`) : version
  `0.1.2`.
- Sur un commit quelconque entre deux tags : version de développement
  conforme PEP 440 incluant le nombre de commits depuis le dernier tag
  (ex. `0.1.3.dev4`) -- jamais en conflit avec une version déjà
  publiée sur PyPI/TestPyPI, sans bricolage manuel.

**Pour publier une nouvelle version** : il suffit de taguer et pousser --
```bash
git tag v0.1.3
git push --tags
```
`build.yml` et `docs.yml` s'occupent du reste (voir *Publication* plus bas).

À retenir : tout workflow qui construit le paquet doit récupérer l'historique complet
(`fetch-depth: 0`), et la doc en ligne n'est déployée que sur un tag. Le pourquoi est
dans {doc}`historique`.

## Publication (pour les mainteneurs)

Trois workflows GitHub Actions couvrent toute la chaîne, organisés par
type de production plutôt que par outil : `test.yml` (lint + tests),
`docs.yml` (doc Sphinx : construction, publication GitHub Pages,
archivage sur Release), `build.yml` (paquet Python + exécutables
PyInstaller).

- **TestPyPI** (essai avant publication réelle) : publication automatique
  via `.github/workflows/build.yml` (job `publish-testpypi`) à chaque push
  sur `main`/`master` qui touche au code. La version est dérivée
  automatiquement du tag git le plus proche par `setuptools_scm` (voir
  `pyproject.toml`) : sur un commit qui n'est pas exactement un tag, elle
  inclut le nombre de commits depuis ce tag (ex. `0.1.3.dev4`), donc
  jamais de conflit de version sur TestPyPI, sans bricolage manuel.
  Configuration ponctuelle sur
  [test.pypi.org/manage/account/publishing](https://test.pypi.org/manage/account/publishing/)
  -- **compte séparé de pypi.org**, à créer indépendamment sur
  [test.pypi.org](https://test.pypi.org). Le champ "Workflow name" doit
  être `build.yml`.

  Pour installer une version publiée sur TestPyPI et vérifier qu'elle
  fonctionne avant de publier pour de vrai :

  ```bash
  pip install --index-url https://test.pypi.org/simple/ \
              --extra-index-url https://pypi.org/simple/ \
              fletchtime
  ```

  Le `--extra-index-url` vers le vrai PyPI est nécessaire : TestPyPI ne
  contient que les paquets qu'on y a explicitement publiés, pas leurs
  dépendances -- sans ça, l'installation échouerait en
  cherchant `websockets` sur TestPyPI où il n'existe pas.

- **PyPI** (`pip install fletchtime`) : publication automatique via
  `.github/workflows/build.yml` (job `publish-pypi`, Trusted Publishing
  OIDC, sans jeton API) à chaque push d'un tag `vX.Y.Z`. Configuration ponctuelle
  nécessaire sur
  [pypi.org/manage/account/publishing](https://pypi.org/manage/account/publishing/)
  -- le champ "Workflow name" doit être `build.yml` (voir les commentaires
  en tête du fichier de workflow). À faire une fois que les essais sur
  TestPyPI sont concluants : contrairement à TestPyPI, un numéro de
  version publié sur PyPI ne peut plus jamais être réutilisé ni supprimé.
- **Doc en ligne** : publiée par `.github/workflows/docs.yml` à chaque tag. À activer
  une seule fois dans *Settings → Pages → Source : "GitHub Actions"*.
- **Exécutables** : construits au même moment et joints à la Release GitHub.

## Options de la ligne de commande (mode terminal)

`fletchtime --headless --help` (ou `python -m fletchtime --headless
--help`) affiche la liste complète, mais résumé ici pour référence
rapide -- voir `fletchtime/__main__.py`, `_build_arg_parser`.

| Option | Effet |
|---|---|
| `-h`, `--help` | Affiche l'aide et quitte. |
| `-V`, `--version` | Affiche la version et quitte. |
| `--headless`, `--no-gui` | Mode terminal, sans fenêtre graphique. |
| `-v`, `--verbose` | Affiche les journaux applicatifs (commandes reçues, (dé)connexions...) dans le terminal, pas seulement dans le fichier. |
| `-d`, `--debug` | Journalisation la plus détaillée possible, fichier compris -- implique `--verbose`. |
| `--http-port PORT` | Remplace le port HTTP configuré, pour cette exécution seulement. |
| `--ws-port PORT` | Remplace le port WebSocket configuré, pour cette exécution seulement. |

```{note}
`--http-port`/`--ws-port` **ne modifient jamais** `config/gui.toml` --
un remplacement ponctuel (utile pour un lancement scripté/CI, ou
plusieurs salles de compétition sur un même PC sans dossier séparé par
salle), pas un changement persistant. Pour un réglage durable, voir la
fenêtre graphique (section Ports) ou éditer `config/gui.toml`
directement.
```

**Niveaux de journalisation, fichier et terminal indépendants l'un de
l'autre** (voir `fletchtime.logging_setup.configure_logging`) : le
fichier de journal (`logs/fletchtime.log`) reste toujours à INFO par
défaut, quelle que soit la commande utilisée pour lancer FletchTime --
le diagnostic après-coup d'un concours ne doit pas dépendre de si
quelqu'un a pensé à ajouter `-v`. Seul le terminal respecte
`-v`/`--verbose` (silencieux par défaut, WARNING). `--debug` élève les
deux au niveau DEBUG.

## Architecture générale

Voir {doc}`../architecture` pour le détail complet. En résumé :

- `src/fletchtime/engine/` : le moteur de séquencement, pur Python, aucune
  dépendance. C'est la partie la plus testée et la plus stable du projet.
  Publiable seul (`from fletchtime.engine import ...`) sans le reste.
- `src/fletchtime/server/` : le serveur (WebSocket + HTTP statique + config
  TOML), construit par-dessus le moteur sans jamais le modifier.
- `src/fletchtime/web/` : les pages HTML/CSS/JS de l'application
  elles-mêmes (control.html, display.html...), incluses dans le paquet
  installé comme *package data* -- servies en lecture seule, jamais
  modifiées par un club.
- `src/fletchtime/__main__.py` : point d'entrée (`python -m fletchtime`),
  résout où vivent les pages de l'appli (dans le paquet) et où vivent les
  données du club (répertoire courant, ou à côté de l'exécutable si
  PyInstaller) -- voir sa docstring pour le détail de cette distinction.
- `web/assets/` (à la racine du dépôt, **pas** dans `src/`) : les données
  propres à un club (logo, bannières, images de cible, packs de sons) --
  doivent rester modifiables, jamais embarquées dans le paquet lui-même.
- `config/` : fichiers TOML lus/écrits par `config_store.py`, même logique
  que `web/assets/` (répertoire courant, pas dans le paquet).
- `docs/` : cette documentation (Sphinx + MyST). Elle a deux publics, **à ne pas
  mélanger** : « Utiliser FletchTime » (sans jargon ni commande inutile) et
  « Développer FletchTime ». Le manuel en ligne est copié de
  `src/fletchtime/web/manual.html` à la construction (`docs/conf.py`) : c'est ce
  fichier-là qu'il faut modifier.

### Réutiliser seulement le moteur

```python
from fletchtime.engine import IndoorMode, IndoorConfig, MatchEngine
engine = MatchEngine(IndoorMode(IndoorConfig()))
```

## Comment ajouter un nouveau mode de tir (`ShootingMode`)

1. Crée `src/fletchtime/engine/modes/ton_mode.py`, avec une classe qui hérite
   de `ShootingMode` (voir `modes/base.py`) et implémente
   `build_sequence() -> List[Step]`. Regarde `indoor.py`/`flint.py` comme
   modèles -- la logique de ton mode n'a besoin de rien connaître du réseau,
   du serveur, ni de l'affichage : elle ne fait que décrire, à l'avance, la
   liste ordonnée des `Step` (phases temporisées) du match.
2. Ajoute un dataclass de config (ex. `TonModeConfig`) avec `__post_init__`
   qui valide les valeurs (voir les validations existantes dans
   `IndoorConfig`/`FlintConfig` comme exemples : cohérence des durées, des
   listes de distances, etc.).
3. Écris les tests dans `tests/test_ton_mode.py` : ce sont des tests sur la
   liste de `Step` produite par `build_sequence()`, pas besoin de faire
   tourner de minuteur ni de serveur pour ça (voir `test_indoor_mode.py`,
   `test_flint_mode.py`).
4. Câble ton mode dans `src/fletchtime/server/match_server.py` (actions
   `start_<ton_mode>` dans `handle_command`, plus `load_<ton_mode>_config`/
   `save_<ton_mode>_config` dans `config_store.py` si tu veux qu'il soit
   configurable via `config.html`).
5. Ajoute les boutons/champs correspondants dans `src/fletchtime/web/control.html`
   et `src/fletchtime/web/config.html`.

**Pièges à éviter** :
- Ne mets aucun état mutable dans la classe `ShootingMode` elle-même --
  `build_sequence()` doit être une fonction pure, appelée une seule fois.
  Tout l'état vivant (position courante, pause, urgence) appartient à
  `MatchEngine`, qui rejoue la séquence produite.
- Un `Step` avec `duration=None` signifie "attente indéfinie" (utilisé pour
  la pause de fin de volée) -- l'engine ne décompte jamais ce genre de step,
  seul un `next()` manuel du responsable du chronométrage le fait avancer.
- Si ton mode a besoin d'un seuil d'alerte (orange) qui ne redémarre pas le
  décompte, utilise `orange_threshold`/`orange_sound_event` sur le `Step`
  plutôt que de créer un step séparé (voir `engine.py`,
  `_maybe_emit_orange_threshold_event`).

## Conventions de code

- Pas de dépendance ajoutée à la légère : toute nouvelle dépendance doit
  fonctionner de façon fiable sur Pydroid 3 (Android). En cas de doute,
  privilégier la stdlib ou un fallback pur Python.
- Tout en français, docstrings comprises. Une partie de `engine/` et `server/`
  garde ses anciennes docstrings en anglais.
- Un test qui échoue avant livraison n'est pas un problème -- c'est le
  système qui fonctionne. Ne pas contourner un test qui échoue sans
  comprendre pourquoi.

## Process de contribution

Projet encore jeune, pas de process lourd : ouvre une issue ou une PR sur
[GitHub](https://github.com/MrFanghoDev/fletchtime). Merci d'inclure des
tests pour tout changement de comportement dans `src/`.

## Pièges à connaître avant de modifier

Une ligne chacun ; l'explication et l'histoire complètes sont dans {doc}`historique`.

- **Exécutable** : les pages embarquées se lisent dans `sys._MEIPASS`, les données du
  club à côté de l'exécutable. Ne pas remettre `contents_directory="."`.
- **Exécutable et fenêtre** : garder `collect_data_files("customtkinter")` et l'import
  caché `PIL._tkinter_finder`, sinon la fenêtre ne s'ouvre pas.
- **Thème de la fenêtre** : surcharger des couleurs du thème intégré, jamais écrire un
  thème complet.
- **Fenêtre** : aucun test automatique ne l'ouvre. La lancer après toute modification
  de `gui.py`, sur un écran réel ou avec `Xvfb`.
- **Pydroid 3** : la fenêtre ne s'ouvre que par ▶️ Run dans l'éditeur, jamais depuis le
  Terminal.
- **macOS** : pas d'exécutable, faute de machine pour comprendre l'échec. Ne pas le
  remettre dans la CI sans vraie machine.
- **Pages web** : ne jamais écrire le port WebSocket en dur, le lire dans
  `/api/version`.
