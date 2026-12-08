# myKindleManager

Petite application Windows pour gérer le contenu d'une liseuse Kindle branchée en USB,
sans risquer d'abîmer ce qu'il y a dessus.

## Ce qu'elle fait

- **Voir** les livres, documents et dictionnaires, avec titre, auteur, format et taille.
- **Ajouter** des livres par glisser-déposer ou via un sélecteur : AZW3, MOBI, PDF, TXT,
  et EPUB, converti automatiquement en AZW3 si [Calibre](https://calibre-ebook.com) est installé.
- **Supprimer** un livre : il part, avec son dossier `.sdr` (position de lecture, notes),
  dans une corbeille **sur le PC**, d'où on peut le remettre sur la Kindle.
- **Nettoyer** les dossiers `.sdr` orphelins : notes dont le livre n'est plus là,
  ou anciennes versions d'un livre renommé par Amazon.
- **Éjecter** proprement la Kindle.

## Sécurités

- L'appli n'écrit **que** dans `documents/`. `system/`, les dictionnaires et `My Clippings.txt`
  sont protégés dans le code (`kindle_manager/safety.py`).
- Un livre et son `.sdr` ne sont jamais séparés. Pour les livres Amazon au format KFX,
  le `.sdr` contient une partie du livre.
- Les copies passent par un fichier temporaire, sont vérifiées, puis renommées.
  Un câble débranché en pleine copie ne laisse pas de fichier à moitié écrit.
- Rien n'est retiré de la Kindle avant d'avoir été copié et vérifié dans la corbeille
  (`%LOCALAPPDATA%\KindleManager\corbeille`).
- Pas de place suffisante (marge de 20 Mo) : la copie est refusée.

## Lancer

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

## Tests

Les tests tournent sur une fausse Kindle créée dans un dossier temporaire :

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Organisation

| Fichier | Rôle |
|---|---|
| `app.py` | Ouvre la fenêtre (pywebview) et gère le glisser-déposer |
| `kindle_manager/device.py` | Détection de la Kindle, modèle, espace, éjection |
| `kindle_manager/library.py` | Lecture du contenu, regroupement livre + `.sdr` |
| `kindle_manager/metadata.py` | Titre, auteur, détection des dictionnaires |
| `kindle_manager/operations.py` | Ajout, corbeille, restauration |
| `kindle_manager/safety.py` | Garde-fous d'écriture |
| `kindle_manager/convert.py` | Conversion EPUB → AZW3 via Calibre |
| `kindle_manager/ui/index.html` | Interface |
