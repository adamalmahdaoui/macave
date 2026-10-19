# Guide du code MaCave : lire et comprendre tout le projet

Ce guide suit un ordre précis. Lis-le de haut en bas, une fois, avec les fichiers ouverts à côté.

---

## 1. Les fichiers et leur rôle

| Fichier | Rôle en une phrase | Contient du SQL ? |
|---|---|---|
| `schema.sql` | Crée les tables et leurs contraintes | oui (c'est sa fonction) |
| `db.py` | Ouvre la connexion SQLite, crée la base, gère les transactions | non |
| `models.py` | Les classes métier (Etagere, Bouteille...), leurs règles, les erreurs | **non** |
| `persistance.py` | Les DAO : une classe par table, tout le SQL de lecture et d'écriture | **oui, seulement ici** |
| `services.py` | Les opérations complètes (ajouter, archiver...) : règles + DAO + transactions | **non** |
| `app.py` | Les pages web : routes Flask, sessions, messages d'erreur | non |
| `templates/` | Les pages HTML (Jinja2) | non |
| `demo.py` | Crée des données d'exemple | non |
| `tests/` | Vérifient automatiquement les règles | non |

Un test (`tests/test_architecture.py`) vérifie qu'il n'y a pas de SQL dans `models.py`, `services.py` et `app.py`.

### Les 4 couches, de la plus proche de l'utilisateur à la plus proche des données

1. **Web** (`app.py` + `templates/`) : reçoit une demande, affiche une page.
2. **Services** (`services.py`) : organise une opération complète.
3. **Modèle** (`models.py`) : les classes qui connaissent leurs propres règles.
4. **Persistance** (`persistance.py`, `db.py`, `schema.sql`) : lit et écrit dans SQLite.

Règle : une couche appelle seulement celle du dessous. Une exception honnête : `app.py` importe `models.py` (pour les erreurs) et `db.py` (pour ouvrir la connexion).

---

## 2. Le vocabulaire en 8 mots

| Mot | Sens |
|---|---|
| **Classe** | Définition d'un type d'élément : ses informations et ses méthodes. |
| **Objet** | Un exemplaire précis créé depuis une classe. |
| **Attribut / Méthode** | Information de la classe / fonction de la classe. |
| **DAO** | Classe qui contient les requêtes SQL d'une table et renvoie des objets. |
| **Service** | Classe qui réalise une opération complète en utilisant les classes et les DAO. |
| **Route** | Fonction Flask liée à une adresse (URL). |
| **Transaction** | Groupe d'écritures : toutes réussissent, ou aucune n'est conservée. |
| **Session** | Données mémorisées entre deux pages pour reconnaître l'utilisateur connecté. |

---

## 3. Le trajet complet d'une action : archiver une bouteille

C'est l'exemple qui montre toutes les couches. Suis-le en ouvrant chaque fichier.

**Étape 1 : le navigateur envoie un formulaire** (`POST /bouteilles/12/archiver`, avec `note` et `commentaire`).

**Étape 2 : la route reçoit la demande** (`app.py`)
```python
@app.post("/bouteilles/<int:bouteille_id>/archiver")
@connexion_requise                       # refuse si personne n'est connecté
def archiver_bouteille(bouteille_id):
    _, erreur = executer(lambda: cave().archiver_bouteille(
        g.utilisateur.id, bouteille_id,
        request.form.get("note"), request.form.get("commentaire")))
```
La route ne décide rien : elle transmet au service, avec l'identifiant de l'utilisateur connecté (`g.utilisateur.id`).

**Étape 3 : le service organise l'opération** (`services.py`, `CaveService.archiver_bouteille`)
1. Il valide la note (`Evaluation.valider_note` : entier de 0 à 20, obligatoire).
2. Il ouvre une transaction.
3. Il demande la bouteille au DAO, **en précisant l'utilisateur** : si elle n'est pas à lui, le DAO ne la renvoie pas et le service lève `AccesInterdit` (règle R1).
4. Il appelle `bouteille.marquer_archivee(...)` : la règle R8 est dans la classe.
5. Il demande au DAO d'enregistrer l'archivage et de créer l'évaluation.
6. La transaction se valide (ou s'annule si une erreur survient).

**Étape 4 : la classe applique la règle** (`models.py`)
```python
def marquer_archivee(self, date_sortie):
    if not self.est_en_stock():
        raise RegleMetier("Cette bouteille est déjà archivée.")
    self.statut = STATUT_ARCHIVEE
    self.etagere_id = None          # n'occupe plus de place
    self.date_sortie = date_sortie
```
Cette méthode modifie seulement l'objet en mémoire.

**Étape 5 : le DAO écrit dans la base** (`persistance.py`)
```python
def enregistrer_archivage(self, bouteille):
    self.conn.execute(
        "UPDATE bouteille SET statut = ?, etagere_id = NULL, date_sortie = ? WHERE id = ?",
        (bouteille.statut, bouteille.date_sortie, bouteille.id))
```
Les `?` reçoivent les valeurs séparément : c'est ce qui empêche l'injection SQL.

**Étape 6 : la réponse.** Succès : message vert puis redirection vers l'historique. `RegleMetier` ou `DonneesInvalides` : message rouge. `AccesInterdit` : page 404.

---

## 4. Les fichiers un par un

### `schema.sql` : la base
- 6 tables : `utilisateur`, `cave`, `etagere`, `vin`, `bouteille`, `evaluation`.
- Contraintes importantes :
  - `UNIQUE (cave_id, nom)` : nom d'étagère unique par cave (R2).
  - `CHECK (capacite > 0)`, `CHECK (note BETWEEN 0 AND 20)`.
  - `cle_identite UNIQUE` sur `vin` : pas de doublon de référence.
  - Dans `bouteille` : une bouteille `en_stock` a une étagère, une `archivee` n'en a pas.
  - `evaluation.bouteille_id UNIQUE` : une évaluation par bouteille.
- `occupation` n'est dans aucune table : elle est calculée.

### `db.py`
- `get_connection()` : ouvre SQLite, active les clés étrangères, déclare la fonction SQL `normaliser` (recherche sans accents).
- `init_db()` : lit `schema.sql` et crée les tables si elles n'existent pas.
- `transaction()` : `BEGIN IMMEDIATE`, puis `COMMIT` si tout va bien, `ROLLBACK` si une exception survient. `BEGIN IMMEDIATE` bloque l'écriture pendant la vérification de capacité.

### `models.py`
- 6 classes : `Utilisateur`, `Cave`, `Etagere`, `Vin`, `Bouteille`, `Evaluation`.
- `@dataclass` écrit automatiquement la création des objets.
- Règles dans les classes : `Etagere.peut_accueillir`, `peut_reduire_a`, `est_vide`, `Bouteille.marquer_archivee`, `Evaluation.valider_note`, `Cave.occupation_globale` (renvoie `None` sans étagère, pas de division par zéro).
- `Vin.normaliser` supprime accents, espaces en trop et majuscules ; `Vin.calculer_cle` en fait la clé anti-doublon.
- 3 erreurs, filles de `ErreurMetier` :

| Erreur | Quand | Résultat affiché |
|---|---|---|
| `DonneesInvalides` | saisie incorrecte | message rouge |
| `RegleMetier` | règle de gestion violée | message rouge |
| `AccesInterdit` | objet inexistant ou d'un autre utilisateur | page 404 |

### `persistance.py`
- Classe mère `DAO` (garde la connexion), six classes filles, une par table.
- Les méthodes `..._de_utilisateur` filtrent par propriétaire dans la requête SQL : c'est le coeur de R1.
- Les tris utilisent une **liste blanche** (`TRI_VINS`, `TRI_STOCK`, `TRI_HISTORIQUE`) : le texte de l'utilisateur n'est jamais mis dans le SQL.
- Les valeurs absentes (NULL) sont placées en dernier dans les deux sens.
- `ContrainteViolee` : erreur technique levée quand la base refuse une écriture ; le service la traduit en message.

### `services.py`
- `CompteService` : inscription (compte et cave créés dans une même transaction), connexion, profil. Mot de passe haché avec Werkzeug, minimum 8 caractères.
- `CaveService` : étagères, bouteilles, évaluations. Toutes les méthodes reçoivent `utilisateur_id`.
- `CatalogueService` : références de vins, recherche, stock, historique, fiche d'un vin, tableau de bord.
- Aucun SQL : seulement des appels aux DAO.

### `app.py`
- `create_app()` crée l'application et la base au démarrage.
- `charger_utilisateur` (avant chaque requête) retrouve l'utilisateur depuis la session.
- `connexion_requise` protège les routes : redirection vers la connexion sinon.
- `executer()` attrape `DonneesInvalides` et `RegleMetier`, affiche le message et laisse passer `AccesInterdit` vers la page 404.
- Photo : extension contrôlée, nom de fichier aléatoire.
- Clé secrète : variable d'environnement `MACAVE_SECRET_KEY`, sinon générée au hasard.

### `templates/`
Chaque page étend `base.html` (menu, messages). Les routes envoient des variables (`bord`, `etageres`, `vins`...) que les templates affichent. Jinja protège contre l'injection de HTML (échappement automatique).

### `tests/`
- `test_regles_metier.py` : scénarios du sujet (capacité, retrait, déplacement, archivage, moyenne 16/12/17 = 15).
- `test_acces_et_donnees.py` : accès croisés refusés, données invalides, doublons, tri, tableau de bord.
- `test_persistance.py` : les données survivent à un redémarrage.
- `test_architecture.py` : séparation des couches, comportement des DAO.
- Chaque test reçoit une base temporaire neuve (voir `conftest.py`).

---

## 5. Où chaque règle du sujet est appliquée

| Règle | Où |
|---|---|
| R1 : ne voir que sa cave | requêtes `..._de_utilisateur` (DAO), erreur `AccesInterdit`, page 404 |
| R2 : nom d'étagère unique | `UNIQUE (cave_id, nom)` dans `schema.sql` |
| R3 et R7 : capacité | `Etagere.peut_accueillir`, appelée dans `ajouter_bouteilles` et `deplacer_bouteille` |
| R4 : capacité non réductible | `Etagere.peut_reduire_a`, dans `modifier_etagere` |
| R5 : étagère non vide non supprimable | `Etagere.est_vide`, dans `supprimer_etagere` |
| R6 : retrait d'un exemplaire | `retirer_bouteille` supprime une ligne |
| R8 : pas de double archivage | `Bouteille.marquer_archivee` et `evaluation.bouteille_id UNIQUE` |
| R9 et R10 : moyenne | `AVG(note)` dans `persistance.py` (chaque évaluation compte pour 1) |
| R11 : évaluation liée à auteur, vin, bouteille | clé étrangère vers la bouteille ; auteur et vin retrouvés par jointure |
| R12 : modifier seulement ses évaluations | `EvaluationDAO.trouver_de_utilisateur` |
| Opération atomique | `with transaction(self.conn)` dans les services |

---

## 6. Questions d'oral probables et réponses courtes

1. **Différence entre `Vin` et `Bouteille` ?** `Vin` est la référence partagée du catalogue ; `Bouteille` est un exemplaire privé avec son prix. 5 bouteilles identiques : 1 vin, 5 bouteilles.
2. **Pourquoi des classes et des tables ?** Les tables stockent ; les classes portent les règles. Exemple : `occupation` n'existe que dans la classe, calculée par le DAO.
3. **Pourquoi des DAO ?** Pour isoler tout le SQL dans un fichier et garder les règles dans les classes et les services.
4. **Pourquoi des services ?** Pour réaliser une opération complète : vérifier le propriétaire, appliquer la règle, enregistrer, dans une transaction.
5. **Comment garantissez-vous qu'un utilisateur ne voit pas la cave d'un autre ?** Chaque requête du DAO filtre sur le propriétaire ; sinon `AccesInterdit` et page 404. C'est testé.
6. **Comment évitez-vous les doublons de vins ?** Clé construite à partir de domaine, nom, type, millésime et région, normalisés (espaces, casse, accents), avec contrainte `UNIQUE`.
7. **Comment l'ajout multiple est-il atomique ?** Une transaction : la capacité est vérifiée avant les insertions ; en cas d'erreur, tout est annulé.
8. **Pourquoi pas d'ORM ?** Pour maîtriser le modèle relationnel et les transactions, comme le demande le sujet.
9. **Comment les mots de passe sont-ils protégés ?** Hachés avec Werkzeug, jamais stockés en clair.
10. **Que se passe-t-il sans évaluation ?** La moyenne est `None`, affichée « Non évalué », jamais 0.

---

## 7. Limites connues (à écrire dans le README)

- Pas de jeton CSRF ; le cookie de session est en `SameSite=Lax`.
- Photo : seule l'extension est contrôlée, pas le contenu du fichier.
- Une photo n'est enregistrée qu'à la création d'une référence.
- `bouteille.cave_id` et `etagere.cave_id` ne sont pas reliés par une contrainte de la base ; le service garantit la cohérence.
- Mot de passe : 8 caractères minimum (choix de l'équipe, le sujet ne précise pas).
- Note obligatoire et entière à l'archivage (choix de l'équipe).
- Le tri par prix porte sur chaque exemplaire.
- Un vin sans millésime est autorisé ; il est placé en dernier lors des tris.
- Bootstrap est chargé depuis Internet : sans connexion, l'interface perd son style.

---

## 8. Commandes utiles

```bash
pip install -r requirements.txt     # installe Flask et pytest
python demo.py                      # crée la base avec des données d'exemple
python app.py                       # lance le site : http://127.0.0.1:5000
python -m pytest -v                 # lance tous les tests
git status                          # ce qui a changé
git add <fichiers>                  # prépare un commit
git commit -m "Message clair"       # enregistre
git push                            # envoie sur GitHub ou GitLab
```
