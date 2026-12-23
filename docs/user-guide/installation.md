# Installer et mettre à jour

FletchTime s'installe sur **un seul appareil**. Les écrans et le poste de contrôle
n'ont besoin que d'un navigateur.

## Sur un PC : le programme tout prêt

Rien d'autre à installer. C'est le bon choix dans la plupart des cas.

1. Ouvre la page des
   [versions publiées](https://github.com/MrFanghoDev/fletchtime/releases/latest) et
   télécharge, tout en bas (« Assets »), `FletchTime-...-windows.zip` (Windows) ou
   `FletchTime-...-linux.tar.gz` (Linux).
2. Décompresse l'archive dans un dossier à toi, par exemple dans tes documents. Ne
   lance pas le programme depuis l'intérieur du zip.
3. Double-clique sur `FletchTime.exe` (`FletchTime` sous Linux).

Garde le dossier `_internal` à côté du programme : il en fait partie. Au premier
lancement, FletchTime crée aussi dans ce dossier :

| Dossier | Contenu |
|---|---|
| `config/` | Tes réglages |
| `web/assets/` | Le logo du club, les bannières, les images de cible, les sons |
| `logs/` | Le journal, utile en cas de problème |

### Autoriser FletchTime dans le pare-feu Windows

Au premier lancement, Windows demande s'il faut autoriser FletchTime : coche au moins
**Réseaux privés**, puis **Autoriser l'accès**. Sinon, tout marche sur le PC, mais les
tablettes ne peuvent pas s'y connecter.

Alerte fermée par erreur ? *Paramètres Windows → Confidentialité et sécurité →
Pare-feu Windows Defender → Autoriser une application via le pare-feu*, puis coche
`FletchTime.exe` pour les réseaux privés.

## Connecter les écrans

Relie chaque tablette, téléphone ou PC au même WiFi, puis ouvre dans son navigateur
l'adresse affichée dans la fenêtre de FletchTime.

Si une page s'ouvre mais reste sur « en attente de connexion », l'appareil n'atteint
qu'un des deux ports utilisés : il faut autoriser **8000** et **8765**.

## Mettre à jour

1. Ferme FletchTime.
2. Décompresse la nouvelle version dans un **nouveau** dossier.
3. Copie dedans `config/` et `web/assets/` de l'ancien dossier.
4. Lance la nouvelle version, puis recharge les pages ouvertes sur les écrans.

Évite de le faire le jour du concours, et garde l'ancien dossier jusqu'à avoir tout
vérifié.

## Avec Python : macOS, Android ou un autre PC

Il n'y a pas de programme tout prêt pour macOS. Avec Python 3.11 ou plus, ou sur
Android avec l'application Pydroid 3 (menu ☰ → Pip) :

```bash
pip install fletchtime
fletchtime
```

Lance toujours FletchTime depuis le même dossier : c'est là qu'il range tes réglages.
Pour mettre à jour : `pip install --upgrade fletchtime`.

Dans le Terminal de Pydroid, la fenêtre ne peut pas s'ouvrir : FletchTime affiche les
adresses en texte et fonctionne de la même façon.
