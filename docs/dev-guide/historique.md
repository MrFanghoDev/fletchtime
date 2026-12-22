# Historique et pièges

Pourquoi FletchTime est fait ainsi, et ce qui a déjà mal tourné. À lire avant de
revenir sur un de ces choix ; pour travailler au quotidien, le
{doc}`guide développeur <index>` suffit.

## Choix de départ et alternatives écartées

- **Pourquoi pas un fork d'ArcheryClock ?** Le code source réel (Pascal,
  ~12 000 lignes dans un seul fichier, dispatch par chaînes de caractères
  scattered dans des dizaines d'endroits) rendait l'ajout d'un mode Flint
  risqué et difficile à maintenir. Repartir de zéro en Python a permis une
  architecture plus modulaire (un mode = une classe) dès le départ.
- **Pourquoi Pydroid 3 / développement mobile-only ?** Contrainte réelle du
  club : pas de PC disponible. Toutes les décisions de dépendances
  (`websockets` plutôt que FastAPI/uvicorn, `tomllib` stdlib plutôt que
  PyYAML) découlent de cette contrainte.
- **Pourquoi TOML plutôt que JSON/YAML pour la config ?** `tomllib` est dans
  la stdlib depuis Python 3.11 (donc disponible sur Pydroid sans rien
  installer) ; TOML est aussi plus lisible qu'un JSON pour un bénévole non
  développeur qui irait éditer le fichier à la main.
- **Pourquoi pas de formulaire d'upload pour le logo/bannières/sons ?**
  Simplicité : le dépôt de fichier dans un dossier + découverte automatique
  par listing de répertoire HTTP évite de construire et maintenir un
  formulaire d'upload, sans perdre en fonctionnalité pour l'usage réel du
  club.

## Empaquetage et fenêtre

### Le dossier `_internal/` (PyInstaller 6.0+)

Depuis cette version, un build `--onedir`
place par défaut tout son contenu (hors l'exécutable) dans un
sous-dossier `_internal/`. Depuis la v0.4.1 (issue #21), FletchTime garde
ce défaut : l'archive n'expose que l'exécutable et `_internal/`, au lieu
des 55 entrées à plat que produisait `contents_directory="."`.

Le code distingue donc deux dossiers :

- **embarqué** (pages `web/`, `_defaults/`, modèles `config/*.toml`) :
  lu via `sys._MEIPASS` (`fletchtime.__main__._bundle_dir()` et
  `_app_web_dir()`), jamais modifié par le club ;
- **données du club** (`config/`, `web/assets/`, `logs/`) : à côté de
  l'exécutable (`_data_root()`), créés au premier lancement par
  `ensure_directories`, qui copie aussi les modèles `app.toml`,
  `indoor.toml`, `flint.toml` s'ils manquent (liste explicite
  `CONFIG_TEMPLATES` : un `config/` local de développeur peut contenir
  `auth.toml`, un secret réel, qui ne doit jamais partir dans une archive).

Si le code se remet à chercher `web/` à côté de l'exe, le symptôme est
trompeur : le serveur démarre, la console affiche l'adresse normalement,
mais naviguer vers cette adresse n'affiche qu'un listing de répertoire
avec juste `assets/` dedans (le dossier bootstrapé), sans les pages de
l'appli -- **et ça touche même 127.0.0.1 sur la machine qui héberge le
serveur**, donc ce n'est pas un problème de pare-feu/réseau si ce symptôme
précis apparaît. `build.yml` contrôle la disposition de l'archive.

### Thèmes et polices de `customtkinter`

Cette bibliothèque embarque ses
thèmes (`.json`) et polices (`.otf`) comme données de paquet, que
PyInstaller ne détecte pas automatiquement (piège documenté par le projet
customtkinter lui-même). `fletchtime.spec` les inclut explicitement via
`collect_data_files("customtkinter")` -- sans ça, l'exécutable construit
plante au lancement de la fenêtre (thème introuvable), même si la
construction elle-même s'est terminée sans erreur apparente.

### macOS retiré de la matrice de build

Retiré après plusieurs tentatives de
correction infructueuses -- historique complet pour qui
voudrait reprendre l'investigation un jour.

Symptôme constaté sur plusieurs runs réels : `ModuleNotFoundError: No
module named 'fletchtime.runtime'` au lancement de l'exécutable macOS,
alors que ce module est importé sans condition en tête de
`fletchtime/__main__.py`. Windows et Linux n'ont jamais montré ce
problème.

Tentatives, dans l'ordre :
1. `collect_submodules("fletchtime")` dans `hiddenimports` -- sans effet,
   le journal de build ne montrait toujours aucune ligne `Analyzing
   hidden import` pour nos modules.
2. Ajout d'un `sys.path.insert(0, str(project_root / "src"))` avant cet
   appel (hypothèse : `collect_submodules` a besoin que le paquet soit
   importable au moment de l'interprétation du `.spec`, avant même la
   construction de l'objet `Analysis`) -- toujours sans effet visible
   dans le journal de build.
3. Liste explicite de chaque sous-module en dur dans `hiddenimports`,
   vérifiée par une comparaison automatique avec `pkgutil.walk_packages`
   (17 modules, correspondance exacte confirmée) -- **a corrigé Windows
   et Linux** (qui n'avaient pourtant jamais montré le problème...), mais
   **macOS a échoué à l'identique**, avec exactement la même erreur.

Ce dernier point est la donnée la plus importante : si une liste exhaustive
et vérifiée ne change rien, le problème n'est probablement pas une
histoire de modules manquants dans `hiddenimports` du tout, mais quelque
chose de plus profond et spécifique à macOS/ARM64 -- pistes non
explorées : la ré-écriture de version SDK et la re-signature ad-hoc que
PyInstaller effectue automatiquement sur EXE en fin de build macOS
(visibles dans le journal : *"Rewriting the executable's macOS SDK
version"*, *"Re-signing the EXE"*), qui pourraient corrompre ou exclure
une partie de l'archive Python embarquée sans que la construction
elle-même ne signale d'erreur.

Face à une cause qui résiste à plusieurs corrections ciblées et vérifiées,
et sans utilisateur macOS avéré à ce jour, la décision a été de **revenir
à `hiddenimports=["websockets", "customtkinter"]`** (la liste explicite
n'apportait aucun bénéfice réel à Windows/Linux, qui fonctionnaient déjà
sans elle -- seulement un risque de régression silencieuse si un nouveau
module est ajouté sans être ajouté à la liste) et de **retirer macOS de
la matrice** plutôt que de continuer à itérer à l'aveugle sans jamais
pouvoir tester sur une vraie machine. Réintroduire macOS nécessiterait de
reprendre cette investigation, idéalement avec accès à une vraie machine
macOS pour tester en dehors du cycle CI complet.

**Pourquoi le risque de module manquant reste important même sans
macOS** : le même problème, survenant sur `fletchtime.gui` plutôt que
`fletchtime.runtime`, échouerait **silencieusement** -- `fletchtime.gui`
est importé dans un `try/except` (voir `main()`), donc son absence
retomberait sur le mode terminal sans aucune erreur visible, sur Windows
et Linux aussi, sans que personne ne s'en aperçoive avant qu'un
utilisateur signale que la fenêtre ne s'ouvre jamais.

**Pour déboguer ce genre de souci sans attendre une vraie release** :
`build.yml` construit désormais aussi les exécutables sur chaque push
touchant à l'empaquetage (`src/`, `fletchtime.spec`, `pyproject.toml`),
sans publier de Release -- artefacts téléchargeables directement depuis
la page du run (section "Artifacts"). `fail-fast: false` reste en place
sur la matrice (utile même à deux plateformes).

### Pas de thème `customtkinter` entièrement personnalisé

Tenté une première fois pour reprendre la palette de marque de
l'appli -- a cassé la construction de la fenêtre en conditions réelles
(`KeyError: 'corner_radius'`) car le fichier fait à la main oubliait une
clé interne attendue par la version de `customtkinter` installée. Le
schéma exact de ces fichiers n'est pas garanti stable d'une version à
l'autre et est difficile à valider sans lancer réellement la fenêtre (pas
possible dans l'environnement où ce module est habituellement modifié,
voir plus bas). À la place, `fletchtime.gui._apply_brand_colors` part d'un
thème **intégré** ("dark-blue", garanti complet) et ne surcharge que les
valeurs de couleur déjà présentes -- jamais de clé nouvelle -- le tout
protégé par un `try/except` : en cas d'incompatibilité future, l'appli
retombe sur le thème intégré tel quel plutôt que de planter.

### La fenêtre et les tests

`fletchtime.gui` se vérifie à la main, sur un vrai
écran ou avec `Xvfb` : aucun test automatique ne l'ouvre. Ce qui est testé, c'est la
logique
qu'elle pilote : `fletchtime.runtime.ServerRuntime` (voir
`tests/test_runtime.py` -- démarrage, requête HTTP réelle, arrêt propre,
port libéré, redémarrage). Si tu modifies `fletchtime/gui.py`, un
lancement réel sur PC (et si possible sur Pydroid) reste nécessaire avant
de considérer le changement fiable -- l'exécution de `test.yml` ne le
détecterait pas (ni GitHub Actions, dont les runners n'ont pas
d'affichage graphique, ce qui est justement pourquoi `main()` propose un
mode `--headless`, utilisé par les tests de fumée de `build.yml`).

**Confirmé en conditions réelles** : Pydroid 3 refuse catégoriquement
d'ouvrir une fenêtre Tk quand le script est lancé depuis son **Terminal**
("GUI applications cannot be ran from terminal... Use IDE to run these
applications") -- l'échec se produit à la construction de `CTk()`
elle-même (`AttributeError` sur `createcommand`), pas à l'import de
`customtkinter`. `main()` intercepte donc une exception large (pas
seulement `ImportError`) autour de tout `run_gui()`, et
`fletchtime.gui.run_gui` arrête proprement tout serveur déjà démarré avant
de la laisser remonter -- sans ça, le repli en mode terminal se heurterait
à un port déjà occupé. Sur Pydroid, seul le bouton ▶️ Run de l'éditeur
(pas le Terminal) permet réellement d'ouvrir la fenêtre graphique.

### Une seule architecture par système

**Décision délibérée, pas un oubli, sur les architectures** : ne pas
construire d'artefact séparé par architecture (Windows/Linux ARM64) tant
qu'aucun utilisateur réel n'en a exprimé le besoin. Windows/Linux x86_64
couvrent l'écrasante majorité des PC de club ; Windows sait émuler x86_64
sur ARM64 nativement ; un besoin Linux ARM (ex. Raspberry Pi) passerait de
toute façon plus naturellement par `pip install fletchtime` (fonctionne
sur n'importe quelle architecture) que par un exécutable PyInstaller
dédié.

## Version et publication

### Historique git complet obligatoire

`setuptools_scm` a besoin de l'historique complet du
dépôt (tags compris) pour fonctionner -- un clone superficiel
(`actions/checkout` sans `fetch-depth: 0`) ne verrait aucun tag et
produirait une version de secours (`0.0.0`, voir `fallback_version` dans
`pyproject.toml`). Tous les workflows qui construisent le paquet
(`docs.yml`, `build.yml`) ont donc `fetch-depth: 0` sur leur étape de
checkout -- à ne pas retirer en pensant que c'est superflu.

### Version restée sur « dev » après une release

Deux pièges rencontrés en pratique (version affichée restée
sur "dev" après une vraie release, aussi bien dans le terminal du serveur
que dans la doc publiée) :

- **`build.yml` (exécutables PyInstaller)** : PyInstaller lit les
  sources directement via `pathex`, sans jamais "construire" le paquet --
  `setuptools_scm` ne se déclenche donc que si on installe explicitement
  le paquet (`pip install -e .`) *avant* `pyinstaller fletchtime.spec`,
  puisque c'est cette installation qui génère
  `src/fletchtime/_version.py` (voir `pyproject.toml`, `write_to`) que
  `fletchtime.__version__` lit ensuite. Sans cette étape, le fichier
  n'existe jamais et `fletchtime.__version__` retombe sur `"dev"` --
  même sur un vrai tag de release.
- **`docs.yml` (doc publiée sur GitHub Pages)** : ne se déclenchait qu'au
  push d'une branche (`branches: [main, master]`), jamais au push d'un
  tag -- taguer une release ne redéclenchait donc jamais ce workflow, et
  la doc publiée restait bloquée sur la version de développement du
  dernier push de branche. Ajout de `tags: ["v*.*.*"]` au déclencheur.
  Les filtres `paths` de ce même workflow ne s'appliquent de toute façon
  jamais aux push de tags (comportement documenté par GitHub) : un tag
  reconstruit donc toujours la doc, peu importe si `docs/`/`src/` ont
  changé depuis -- exactement ce qu'on veut ici.

### GitHub Pages : un même commit ne se déploie qu'une fois

Même après le correctif ci-dessus (`docs.yml`
déclenché sur les tags), la doc en ligne continuait par moments
d'afficher une version de développement (`X.Y.Z.devN`) au lieu de la
version propre du tag qu'on venait de pousser -- alors que l'archive
`.tar.gz` jointe à la Release, elle, avait toujours la bonne version.

Cause confirmée par le support GitHub lui-même (voir
[cette discussion officielle](https://github.com/orgs/community/discussions/145042)) :
**GitHub Pages ignore silencieusement un déploiement si ce même SHA de
commit a déjà été déployé auparavant** -- l'action `deploy-pages`
rapporte un succès, mais rien ne se passe réellement côté serveur. Or un
tag pointe presque toujours vers un commit déjà poussé séparément vers
`main` quelques instants plus tôt (`git push` puis, séparément, `git tag
&& git push --tags`) -- deux événements distincts, même SHA. Si le push
de branche avait déjà déclenché un déploiement pour ce SHA (calculant la
version de développement, puisqu'à ce moment le tag n'existait pas
encore), le déploiement du tag qui suivait était condamné à être ignoré,
quoi qu'on fasse côté minuterie/concurrence du workflow.

Ce n'était donc ni une course, ni un cache navigateur/CDN, ni un souci de
`setuptools_scm` -- ces trois pistes ont été explorées et corrigées en
cours de route (`cancel-in-progress: true`, navigation privée, diagnostic
de version) sans jamais résoudre le symptôme, précisément parce
qu'aucune n'attaquait la vraie cause.

**Correctif définitif** : `deploy-pages` ne se déclenche plus que sur un
tag ou un lancement manuel (`workflow_dispatch`), plus jamais sur un
simple push de branche -- le job `build` continue, lui, de tourner sur
chaque push pertinent (attrape une erreur de construction tôt), mais
seule l'étape de déploiement effectif est restreinte. Le SHA d'un tag
n'a ainsi jamais été déployé avant lui, éliminant le conflit à la racine.

**Conséquence assumée** : la doc publiée ne reflète plus en continu le
dernier commit de `main`, seulement la dernière version taguée -- voir
la note correspondante sur {doc}`../index`.
