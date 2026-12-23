```{image} _static/logo.svg
:alt: FletchTime
:width: 140px
:align: center
```

[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](https://github.com/MrFanghoDev/fletchtime/blob/master/pyproject.toml)
[![Licence](https://img.shields.io/github/license/MrFanghoDev/fletchtime)](https://github.com/MrFanghoDev/fletchtime/blob/master/LICENSE)
[![Tests](https://github.com/MrFanghoDev/fletchtime/actions/workflows/test.yml/badge.svg?branch=master)](https://github.com/MrFanghoDev/fletchtime/actions/workflows/test.yml)
[![PyPI](https://img.shields.io/pypi/v/fletchtime)](https://pypi.org/project/fletchtime/)

# Fletch[Time]{.marque}

Logiciel de gestion du temps pour compétitions d'archerie FFTL (Indoor et Flint),
open source, développé pour un usage club puis partagé avec la fédération.

::::{grid} 1 2 2 2
:gutter: 3

:::{grid-item-card} 🏹 Je veux l'utiliser
:link: user-guide/index
:link-type: doc

Installer, connecter les écrans, conduire un concours. Aucune connaissance technique
nécessaire.
:::

:::{grid-item-card} 🔧 Je veux y contribuer
:link: dev-guide/index
:link-type: doc

Lancer le code et les tests, comprendre l'architecture, ajouter un mode, publier.
:::

::::

Première visite ? {doc}`premier-club` présente FletchTime en une page.

```{toctree}
:hidden:
:maxdepth: 2
:caption: Utiliser FletchTime

premier-club
user-guide/index
```

```{toctree}
:hidden:
:maxdepth: 2
:caption: Développer FletchTime

dev-guide/index
specifications
architecture
api-reference
```

```{toctree}
:hidden:
:maxdepth: 1
:caption: Le projet

roadmap
dev-guide/historique
remerciements
```

## En bref

::::{grid} 2
:gutter: 3

:::{grid-item-card} 🎛️ Contrôle
Une interface web unique, pilotée depuis un seul appareil (le responsable
du chronométrage).
:::

:::{grid-item-card} 📺 Affichage
Multi-écrans en réseau local, un navigateur suffit sur chaque tablette/PC
de pas de tir.
:::

:::{grid-item-card} 🏹 Modes supportés
Indoor et Flint (IFAA / FFTL).
:::

:::{grid-item-card} 🎯 Objectif
Se préparer et se piloter sans compétence technique.
:::

::::

## Liens utiles

- **Code source** : [github.com/MrFanghoDev/fletchtime](https://github.com/MrFanghoDev/fletchtime)
- **Releases** (exécutables Windows/Linux, historique des versions) :
  [github.com/MrFanghoDev/fletchtime/releases](https://github.com/MrFanghoDev/fletchtime/releases)

```{note}
Ce site correspond à la dernière **version publiée**. La documentation d'une version
précédente est jointe à sa Release GitHub : télécharge
`FletchTime-<version>-docs.tar.gz`, décompresse-la, puis ouvre `index.html`.
```

---

*Version {{ version }}*
