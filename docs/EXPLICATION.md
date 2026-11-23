# Expliquer MaCave à l'oral

Ce document sert à préparer l'oral. Il suit l'ordre dans lequel on présente le projet.

## 1. Le projet en trois phrases

- Chaque utilisateur a une cave privée, composée d'étagères, dans lesquelles il range des bouteilles.
- Un **vin** est une référence du catalogue, partagée par tous. Une **bouteille** est un exemplaire
  physique de ce vin, qui appartient à un seul utilisateur.
- Quand on boit une bouteille, on l'archive avec une note de 0 à 20. Les notes de tous les
  utilisateurs donnent la moyenne affichée sur la fiche du vin.

## 2. Les fichiers

| Fichier | Ce qu'il contient |
|---|---|
| `models.py` | Les 6 classes : `Utilisateur`, `Cave`, `Etagere`, `Vin`, `Bouteille`, `Evaluation`, et les erreurs (`DonneesInvalides`, `RegleMetier`, `AccesInterdit`) |
| `services.py` | 3 classes : `CompteService`, `CaveService`, `CatalogueService`. Une méthode = une action de l'utilisateur |
| `persistance.py` | 1 classe : `BaseDeDonnees`. Une méthode = une requête SQL |
| `schema.sql` | La création des 6 tables |
| `app.py` | Les routes Flask : une route = une adresse du site |
| `templates/` | Les pages HTML |
| `tests/` | Les tests pytest |
| `demo.py` | Crée le jeu de démonstration (alice et bob) |

## 3. Le chemin d'une action : archiver une bouteille

C'est l'exemple à savoir dérouler. Toutes les autres actions suivent le même chemin.

1. **Page** : l'utilisateur remplit la note et le commentaire, et clique.
2. **`app.py`**, route `archiver_bouteille` : elle lit le formulaire et appelle
   `cave().archiver_bouteille(utilisateur_id, bouteille_id, note, commentaire)`.
3. **`services.py`**, `CaveService.archiver_bouteille` :
   - `Evaluation.valider_note(note)` vérifie que la note est un entier de 0 à 20 ;
   - `with self.bd.conn:` ouvre une transaction ;
   - `charger_bouteille(...)` demande la bouteille à la base, **seulement si elle appartient à cet utilisateur** (R1) ;
   - `bouteille.marquer_archivee(date)` : la **classe Bouteille** refuse si elle est déjà archivée (R8),
     sinon elle passe au statut « archivée » et quitte son étagère ;
   - `bd.enregistrer_bouteille(...)` et `bd.creer_evaluation(...)` écrivent dans la base.
4. **Fin du bloc `with`** : les deux écritures sont enregistrées ensemble. Si une erreur
   a eu lieu, aucune n'est enregistrée.
5. **`app.py`** affiche un message vert, ou rouge en cas d'erreur.

Le diagramme de séquence n°4 de `docs/UML.md` montre exactement ce chemin.

## 4. Où se trouve chaque règle du sujet

| Règle | Où | Comment |
|---|---|---|
| R1 accès privé | `persistance.py` : `trouver_etagere`, `trouver_bouteille` | la requête contient `c.utilisateur_id = ?` ; sinon `AccesInterdit`, donc page 404 |
| R2 nom d'étagère unique | `schema.sql` | `UNIQUE (cave_id, nom)` |
| R3 capacité | `Etagere.peut_accueillir` | occupation + nombre <= capacité |
| R4 réduire la capacité | `Etagere.peut_reduire_a` | nouvelle capacité >= occupation |
| R5 supprimer une étagère | `Etagere.est_vide` | refus si elle contient des bouteilles |
| R6 retirer 1 bouteille sur 5 | `CaveService.retirer_bouteille` | supprime une seule ligne de `bouteille` |
| R7 déplacement | `Bouteille.deplacer_vers` | vérifie la place dans l'étagère de destination |
| R8 archivage | `Bouteille.marquer_archivee`, `verifier_en_stock` | refuse une bouteille déjà archivée |
| R9, R10 moyenne | `persistance.py` : `NOTE_MOYENNE` | `AVG(note)` sur toutes les évaluations du vin |
| R11 évaluation liée | `schema.sql` | `evaluation.bouteille_id` ; la bouteille donne le vin et l'auteur |
| R12 modifier sa note | `BaseDeDonnees.trouver_evaluation` | ne trouve que les évaluations de l'utilisateur |
| Tout ou rien | `services.py` | `with self.bd.conn:` |
| Pas de doublon de vin | `Vin.calculer_cle` | domaine, nom, type, millésime, région, sans accents, majuscules ni espaces en trop |

## 5. Questions probables et réponses courtes

**Pourquoi des classes si les données sont dans des tables ?**
Les tables stockent. Les classes vérifient les règles : `Etagere.peut_accueillir()`,
`Bouteille.marquer_archivee()`. La base renvoie des objets, et ce sont eux qui décident.

**Pourquoi séparer `models.py`, `services.py` et `persistance.py` ?**
Pour que chaque fichier ait un seul rôle. Les règles se testent sans base de données
et sans serveur web, comme le demande le sujet.

**Différence entre Vin et Bouteille ?**
Vin = référence commune (Château Montelena 1967). Bouteille = un exemplaire avec son prix
et son étagère. 5 bouteilles identiques = 5 objets `Bouteille` et 1 seul `Vin`.

**Pourquoi l'occupation n'est pas une colonne de la table ?**
Elle est calculée en comptant les bouteilles en stock (`COUNT`). Une valeur calculée ne peut
pas devenir fausse.

**Comment évitez-vous les doublons de vins ?**
`Vin.calculer_cle` fabrique une clé à partir de domaine, nom, type, millésime et région,
sans accents, sans majuscules et sans espaces en trop. La colonne `cle_identite` est `UNIQUE`.
Si la clé existe déjà, on réutilise le vin.

**Que se passe-t-il si on ajoute 6 bouteilles dans une étagère à 5/10 ?**
`peut_accueillir(6)` renvoie faux, une `RegleMetier` est levée, aucune bouteille n'est ajoutée,
et la page affiche « Capacité dépassée ».

**Comment est protégé l'accès aux données d'un autre utilisateur ?**
Chaque requête qui charge une étagère, une bouteille ou une évaluation filtre sur
l'utilisateur connecté. Si rien n'est trouvé, la page renvoie une erreur 404, même en tapant l'URL.

**Comment sont stockés les mots de passe ?**
Hachés avec `generate_password_hash` (Werkzeug), jamais en clair.

**Sans évaluation, quelle note s'affiche ?**
`AVG` renvoie `NULL`, donc `None` en Python, et la page affiche « Non évalué », jamais 0.

**Comment trier sans risque d'injection SQL ?**
Le critère de tri reçu dans l'URL est cherché dans un dictionnaire de colonnes autorisées
(`TRI_VINS`, `TRI_STOCK`, `TRI_HISTORIQUE`). Un critère inconnu est refusé.

## 6. Commandes

```bash
pip install -r requirements.txt
python demo.py          # crée la base de démonstration (efface l'ancienne)
python app.py           # lance le site sur http://127.0.0.1:5000
python -m pytest -v     # lance les tests
```
