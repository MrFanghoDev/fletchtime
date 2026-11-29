# Spec PyInstaller pour FletchTime -- exécutable autoporteur.
#
# Construction locale :
#   pip install pyinstaller websockets
#   pyinstaller fletchtime.spec
#
# Produit dist/FletchTime/ (mode --onedir : un dossier, pas un seul .exe) --
# démarrage quasi instantané, et surtout web/ et config/ restent des
# fichiers normaux, éditables à côté de l'exécutable (logo du club, packs
# de sons, réglages TOML...), pas enfouis dans une archive à extraire à
# chaque lancement comme le ferait --onefile.
#
# Les données propres à un club (logo, bannières, cibles, sons) ne sont PAS
# embarquées ici : elles sont bootstrapées au premier lancement, exactement
# comme pour une installation pip -- voir fletchtime.__main__.
#
# Le résultat est spécifique à l'OS sur lequel tourne PyInstaller : lancer
# ce spec sous Windows produit un .exe Windows, sous Linux un binaire Linux
# -- voir .github/workflows/build.yml qui construit les deux séparément
# via les runners windows-latest/ubuntu-latest de GitHub Actions.

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

project_root = Path(SPECPATH)

a = Analysis(
    [str(project_root / "src" / "fletchtime" / "__main__.py")],
    pathex=[str(project_root / "src")],
    binaries=[],
    datas=[
        (str(project_root / "src" / "fletchtime" / "web"), "web"),
        # Modèles de réglages seulement (jamais auth.toml/gui.toml d'un
        # config/ local de développeur) -- copiés à côté de l'exe au
        # premier lancement, voir fletchtime.__main__.CONFIG_TEMPLATES.
        *[
            (str(project_root / "config" / nom), "config")
            for nom in ("app.toml", "indoor.toml", "flint.toml")
        ],
        # customtkinter embarque ses thèmes (.json) et polices (.otf) comme
        # données de paquet -- PyInstaller ne les détecte pas tout seul,
        # d'où ce collect_data_files explicite (piège documenté par le
        # projet customtkinter lui-même).
        *collect_data_files("customtkinter"),
    ],
    # PIL._tkinter_finder : importé dynamiquement par PIL.ImageTk (donc par
    # CTkImage), jamais détecté par l'analyse statique de PyInstaller --
    # sans lui, l'exécutable gelé retombait en mode terminal avec "No
    # module named 'PIL._tkinter_finder'" dès l'ouverture de la fenêtre.
    hiddenimports=["websockets", "customtkinter", "PIL._tkinter_finder"],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FletchTime",
    debug=False,
    # Console gardée visible (voir fletchtime.gui._hide_console_on_windows,
    # qui la masque automatiquement une fois la fenêtre graphique lancée
    # avec succès) : sert de filet de sécurité si l'import de
    # fletchtime.gui échoue (ex. customtkinter cassé sur cette machine) --
    # fletchtime.__main__.main retombe alors sur le mode terminal, qui a
    # besoin d'une console pour être visible.
    console=True,
    upx=False,
    # Layout par défaut de PyInstaller 6 (contents_directory="_internal") :
    # DLL, bibliothèques et pages embarquées vont dans _internal/, et
    # l'archive n'expose que l'exécutable à la racine. Le code lit les
    # pages dans sys._MEIPASS (voir fletchtime.__main__._bundle_dir) ; les
    # données du club (config/, web/assets/, logs/) vivent à côté de l'exe,
    # créées au premier lancement. Ne pas remettre "." sans adapter le code.
    # Icône de l'exécutable (barre des tâches, explorateur de fichiers,
    # raccourci) -- fichier .ico multi-résolution (16 à 256px), généré à
    # partir de web/logo.svg. PyInstaller ignore ce paramètre sous Linux
    # (les .ico n'y ont pas de sens -- l'icône affichée dépend du
    # gestionnaire de fichiers/bureau, hors du contrôle de l'exécutable
    # lui-même), donc rien à prévoir de spécial pour cette plateforme.
    icon=str(project_root / "src" / "fletchtime" / "web" / "logo.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="FletchTime",
)
