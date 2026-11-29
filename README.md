# MaCave

Application web de gestion collaborative d'une cave à vin. Mini-projet ETRS711
(Conception et programmation orientée objet), Master.

Chaque utilisateur a une cave privée composée d'étagères. Il y range des
bouteilles, les déplace, les retire ou les archive après dégustation avec une
note et un commentaire. Le catalogue des vins et les avis sont partagés entre
tous les utilisateurs connectés.

Technologies : Python 3, Flask, SQLite, Jinja2, HTML et CSS (sans bibliothèque
externe), pytest.

Les diagrammes UML sont dans [docs/uml/](docs/uml/README.md), un fichier par diagramme :
cas d'utilisation, classes métier, classes services et persistance, deux séquences,
et le schéma relationnel en annexe.

## Installation

Python 3.9 ou plus récent.

Sous Windows :

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Si PowerShell refuse `venv\Scripts\activate` (« l'exécution de scripts est désactivée »),
utiliser directement le Python de l'environnement, sans l'activer :

```bash
venv\Scripts\python -m pip install -r requirements.txt
venv\Scripts\python app.py
```

Sous Linux ou macOS, la commande s'appelle souvent `python3` :

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Sur Ubuntu ou Debian, si la création de l'environnement échoue, installer d'abord le
paquet `python3-venv` (`sudo apt install python3-venv`).

## Initialiser la base

La base `macave.db` et ses tables sont créées automatiquement au premier
lancement, à partir de `schema.sql`.

Pour repartir d'une base remplie avec le jeu de démonstration :

```bash
python demo.py
```

Attention : cette commande efface la base existante. Elle crée :

- 2 comptes : `alice` / `motdepasse1` et `bob` / `motdepasse2` ;
- 3 étagères, 4 vins, des exemplaires identiques (5 « Château Montelena » chez alice) ;
- 3 évaluations du Château Montelena (16, 17 et 12) : la moyenne affichée est 15/20.

## Lancer l'application

```bash
python app.py
```

Puis ouvrir http://127.0.0.1:5000 dans un navigateur.

La clé des sessions vient de la variable d'environnement `MACAVE_SECRET_KEY`.
Si elle n'existe pas, une clé aléatoire est générée : les utilisateurs sont
alors déconnectés à chaque redémarrage. Aucun secret réel n'est écrit dans le dépôt
(`macave.db` et les photos envoyées sont ignorées par Git). Les comptes `alice` et `bob`
sont fictifs, uniquement pour la démonstration : ne pas réutiliser ces mots de passe.

## Lancer les tests

```bash
python -m pytest -v
```

25 tests, dans `tests/`. Ils couvrent :

- les règles métier : capacité, nom d'étagère unique, retrait, déplacement (occupation des
  deux étagères mise à jour, refus vers une étagère pleine), archivage avec note obligatoire,
  moyenne des notes, doublons de vins ;
- le contrôle d'accès : un utilisateur ne peut pas lire ni modifier les données d'un autre,
  mais les évaluations d'un vin sont visibles par tous les comptes ;
- la validation des notes (hors de 0 à 20, décimale, texte) ;
- la persistance : les données restent après un redémarrage ;
- les pages web : accès protégé, affichage des pages, message en cas de capacité dépassée.

Non testés : la validation détaillée des autres champs (prix, quantité, millésime),
les tris et la recherche.

## Architecture

Quatre couches, comme demandé par le sujet, dans cinq fichiers Python :

| Couche | Fichiers | Rôle |
|---|---|---|
| Interface | `templates/`, `static/style.css` | Pages HTML et formulaires |
| Web | `app.py` | Routes, sessions, lecture des formulaires, messages |
| Métier | `models.py` | Les 6 classes (Utilisateur, Cave, Etagere, Vin, Bouteille, Evaluation) et leurs règles |
| Métier | `services.py` | 3 services (comptes, cave, catalogue) qui enchaînent : charger, vérifier, enregistrer |
| Persistance | `persistance.py`, `schema.sql` | Une classe `BaseDeDonnees` : tout le SQL du projet |

Une couche n'appelle que celle du dessous. `models.py` et `services.py` ne contiennent
ni SQL ni Flask : les règles se testent avec pytest, sans serveur web.

Chaque action qui écrit dans la base est dans un bloc `with bd.conn:` (transaction
SQLite) : si une erreur survient, rien n'est enregistré.

## Modèle relationnel

Six tables : `utilisateur`, `cave`, `etagere`, `vin`, `bouteille`, `evaluation`.

- Un utilisateur a une seule cave (`cave.utilisateur_id` unique).
- `vin` est une référence partagée ; `bouteille` est un exemplaire physique privé.
- Une bouteille en stock a une étagère ; une bouteille archivée n'en a plus (contrainte `CHECK`).
- Une évaluation par bouteille archivée (`evaluation.bouteille_id` unique). L'auteur et le vin se retrouvent par la bouteille.
- L'occupation d'une étagère et la note moyenne d'un vin sont calculées, jamais stockées.

## Conventions retenues

- **Doublons de vins** : l'identité d'un vin est domaine + nom + type + millésime + région.
  Ces champs sont comparés sans majuscules, sans accents et sans espaces en trop
  (`Vin.normaliser`). Le résultat forme une clé `cle_identite` unique dans la base.
  Si la référence existe déjà, elle est réutilisée.
- **Note moyenne** : somme des notes divisée par leur nombre. Chaque dégustation compte pour 1,
  même si le même utilisateur goûte plusieurs fois le vin. Sans évaluation : « Non évalué ».
- **Tri par prix** : chaque exemplaire est trié avec son propre prix (une ligne par bouteille).
- **Valeurs absentes dans les tris** (vin sans millésime, vin non évalué) : toujours en fin de liste,
  dans les deux sens.
- **Historique** : la note est obligatoire à l'archivage, il n'y a donc pas de note absente.
- **Informations modifiables d'une bouteille** : son prix d'achat et son étagère (par déplacement).
  Une bouteille archivée ne peut plus être modifiée, retirée ou archivée à nouveau.
- **Contrôle d'accès** : un objet d'un autre utilisateur donne une page 404, comme un objet
  inexistant, pour ne pas révéler son existence.
- **Mot de passe** : 8 caractères minimum, enregistré haché (Werkzeug).

## Limites connues

- Pas de jeton CSRF ; le cookie de session est en `SameSite=Lax`.
- Photo d'étiquette : seule l'extension est contrôlée, pas le contenu du fichier.
  La photo ne peut être ajoutée qu'à la création de la référence.
- Une référence de vin ne peut pas être modifiée ni supprimée après sa création.
- Les vérifications (capacité, par exemple) sont faites avant l'écriture, dans la même
  transaction. Deux requêtes exactement simultanées sur la même étagère ne sont pas gérées
  (cas improbable pour une application locale à un utilisateur par cave).
- `bouteille.cave_id` et `etagere.cave_id` ne sont pas reliés par une contrainte de la base ;
  la couche métier garantit leur cohérence.
