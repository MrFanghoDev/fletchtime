# Configuration file for the Sphinx documentation builder.
# https://www.sphinx-doc.org/en/master/usage/configuration.html

import shutil
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _pkg_version
from pathlib import Path

project = "FletchTime"
copyright = "2026, Les Aigles 77 / Archers Libres de Fontaine le Port"
author = "MrFanghoDev"
try:
    # Version dérivée du tag git via setuptools_scm (voir pyproject.toml) --
    # lue depuis le paquet installé, jamais codée en dur ici. Nécessite que
    # `pip install -e .` (ou équivalent) ait été fait avant de construire
    # cette doc, ce que fait déjà .github/workflows/docs.yml.
    release = _pkg_version("fletchtime")
except PackageNotFoundError:
    release = "dev"
version = release  # les deux valeurs Sphinx standard, identiques ici par simplicité

# -- General configuration ---------------------------------------------------

extensions = [
    "myst_parser",
    "sphinx.ext.autosectionlabel",
    "sphinx.ext.autodoc",  # documentation de l'API Python interne
    "sphinx.ext.napoleon",  # comprend les docstrings de style Google/NumPy
    "sphinx.ext.viewcode",  # lien "voir le code source" sur chaque objet documenté
    "sphinxcontrib.mermaid",  # diagrammes ```mermaid dans les fichiers .md
    "sphinx_design",  # cartes/grilles/onglets pour aérer la mise en page
]

# -- Documentation de l'API Python (autodoc) ----------------------------------
# Nécessite que le paquet fletchtime soit installé (pip install -e .) avant
# de construire la doc -- déjà fait par .github/workflows/docs.yml.
autodoc_member_order = "bysource"  # ordre du fichier source, pas alphabétique
autodoc_typehints = (
    "description"  # affiche les annotations de type dans la description, pas la signature
)
napoleon_google_docstring = True
napoleon_numpy_docstring = False

source_suffix = {
    ".rst": "restructuredtext",
    ".md": "markdown",
}

myst_enable_extensions = [
    "colon_fence",  # blocs ::: pour les admonitions (note, warning, etc.)
    "deflist",
    "fieldlist",
    "attrs_inline",
    "tasklist",
    "substitution",  # active {{ version }} etc. dans les fichiers .md
]

myst_substitutions = {"version": release}

exclude_patterns = ["_build", "Thumbs.db", ".DS_Store"]

language = "fr"

# Template maison (docs/_templates/page.html) -- ajoute le lien croisé
# vers fletchapps en pied de page (retour utilisateur, ticket #17), voir
# ce fichier pour le détail.
templates_path = ["_templates"]

# -- Options for HTML output --------------------------------------------------

html_theme = "furo"  # thème moderne, responsive, lisible sur mobile
html_static_path = ["_static"]
html_css_files = ["marque.css"]
html_title = f"FletchTime {release} — Documentation"
html_logo = "_static/logo.svg"
html_favicon = "_static/logo.svg"

# -- Manuel utilisateur -------------------------------------------------------
# Le manuel de l'application est publié tel quel dans manuel/ : une seule
# source, donc jamais de version en ligne en retard (fletchapps#11).
_WEB = Path(__file__).resolve().parent.parent / "src" / "fletchtime" / "web"


def _publier_manuel(app, exception):
    if exception or app.builder.name != "html":
        return
    cible = Path(app.outdir) / "manuel"
    cible.mkdir(exist_ok=True)
    page = (_WEB / "manual.html").read_text(encoding="utf-8")
    # Ici, "l'accueil" est le guide utilisateur, pas celui de l'application.
    if 'href="index.html"' not in page:
        raise RuntimeError("Lien de retour introuvable dans manual.html")
    page = page.replace('href="index.html"', 'href="../user-guide/index.html"')
    (cible / "manual.html").write_text(page, encoding="utf-8")
    for nom in ("i18n.js", "theme.js", "logo.svg"):
        shutil.copyfile(_WEB / nom, cible / nom)
    shutil.copytree(_WEB / "screenshots", cible / "screenshots", dirs_exist_ok=True)


def setup(app):
    app.connect("build-finished", _publier_manuel)
