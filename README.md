# MaCave - ETRS711 (Mini-projet Master Informatique)

**MaCave** est une application web multi-utilisateurs développée en Python (Flask) et SQLite. Elle permet à des amateurs de vin de gérer leur cave privée (étagères, stock, historique) et de partager leurs appréciations de dégustation avec la communauté.

Ce projet a été réalisé dans le cadre de l'évaluation du module ETRS711 (Conception et programmation orientée objet d'une application web).

---

## 🛠️ Installation et prérequis

Assurez-vous de disposer de **Python 3.8+** sur votre machine.

1. **Cloner le dépôt :**
   ```bash
   git clone <URL_DU_DEPOT>
   cd MaCave
   ```

2. **Créer et activer un environnement virtuel (recommandé) :**
   * Sous Linux/macOS :
     ```bash
     python3 -m venv venv
     source venv/bin/activate
     ```
   * Sous Windows :
     ```bash
     python -m venv venv
     venv\Scripts\activate
     ```

3. **Installer les dépendances :**
   ```bash
   pip install -r requirements.txt
   ```

---

## 🚀 Initialisation et Lancement

L'application gère automatiquement la création de la base de données relationnelle locale (`macave.db`) à son premier démarrage grâce au script `schema.sql`. Aucune action manuelle n'est requise.

**Pour lancer l'application :**
```bash
python app.py
```
Ouvrez ensuite votre navigateur à l'adresse : **http://127.0.0.1:5000**

*Note sur la sécurité :* Si la variable d'environnement `MACAVE_SECRET_KEY` n'est pas définie, l'application génère une clé aléatoire à chaque lancement. Les sessions actives seront donc déconnectées en cas de redémarrage du serveur, ce qui est le comportement attendu pour un environnement de développement sans secret stocké dans le code.

---

## 🧪 Exécution des tests

L'application est fournie avec une suite de tests automatisés couvrant les règles métier, les contrôles d'accès (règle R1) et la persistance des données.

Pour lancer les tests avec `pytest` :
```bash
pytest
```
Pour un affichage détaillé des tests exécutés :
```bash
pytest -v
```

---

## 📐 Choix de conception et Architecture

L'application suit une **architecture 3-tiers stricte** respectant les principes de la POO :

1. **Couche Modèle (`models.py`) - Métier pur :**
   Contient les *Dataclasses* Python (`Utilisateur`, `Vin`, `Bouteille`, `Etagere`, `Cave`). Ces classes ne sont pas anémiques : elles encapsulent les règles de gestion indépendantes de la base de données (ex: calcul de l'occupation d'une étagère, validation des notes, normalisation des chaînes pour éviter les doublons).
2. **Couche Service (`services.py`) - Orchestration et Persistance :**
   Cette couche gère les transactions SQLite et l'accès aux données. **Choix architectural fort :** nous n'utilisons pas d'ORM (Object-Relational Mapping). L'utilisation de requêtes SQL brutes permet un contrôle total sur l'atomicité des opérations complexes (ex: ajout multiple limitant les ajouts partiels) et sur les performances (sous-requêtes d'agrégation pour les notes moyennes). De plus, chaque méthode de service exige l'ID de l'utilisateur effectuant l'action pour garantir une vérification d'accès stricte côté serveur (Règle R1).
3. **Couche Web (`app.py`) - Présentation :**
   Gère uniquement le routage HTTP, les sessions, et l'interception des exceptions métier personnalisées (`AccesInterdit`, `RegleMetier`, `DonneesInvalides`) pour afficher des messages "Flash" explicites à l'utilisateur.

---

## 🗄️ Modèle Relationnel

La base de données repose sur les principes suivants :
* **utilisateur (1) -- (1) cave :** Un compte possède strictement une cave privée.
* **cave (1) -- (N) etagere :** Une cave est composée de plusieurs étagères (nom unique par cave).
* **vin (1) -- (N) bouteille :** **C'est le cœur du projet.** La table `vin` représente une référence du catalogue communautaire (domaine, nom, millésime), tandis que `bouteille` représente un exemplaire physique privé (prix, emplacement, statut).
* **bouteille (1) -- (1) evaluation :** Une bouteille archivée peut posséder (au maximum) une évaluation, qui impacte le catalogue communautaire.

L'intégrité est garantie par la base de données (contraintes `CHECK`, `UNIQUE`, `FOREIGN KEY` activées via pragma).

---

## 📖 Conventions retenues

* **Séparation stricte Stock/Catalogue :** Les entités physiques (`bouteilles`) ne sont consultables que par leur propriétaire.
* **Moyennes dynamiques :** La moyenne des notes d'un vin est calculée à la volée (par le moteur SQLite via `AVG`) pour assurer qu'elle soit toujours à jour. Sans évaluation, l'état remonté est `None` (affiché "Non évalué") et non 0.
* **Tri :** Le tri des historiques sans valeur (ex: vins sans millésime) place toujours ces éléments en fin de liste, conformément aux bonnes pratiques d'ergonomie.

---

## 🎭 Jeu de démonstration (pour l'évaluation)

Pour tester pleinement les scénarios exigés par le sujet, voici la marche à suivre suggérée :

1. **Création et Stockage :**
   * Créez un compte "Alice".
   * Dans "Mes Étagères", créez une étagère "Rouges" de capacité 10.
   * Ajoutez un nouveau vin (ex: *Château Montelena, Cabernet Sauvignon, 1967*) et renseignez **5 bouteilles identiques**. Vérifiez que l'occupation passe à 5/10.
   * Tentez d'ajouter 6 autres bouteilles de ce vin sur cette étagère : l'action doit être refusée (dépassement de capacité) sans aucun ajout partiel.
2. **Archivage et Évaluation communautaire :**
   * Depuis le stock, archivez l'une de ces bouteilles avec la note de 16/20 et un commentaire.
   * Le stock passe à 4/10. L'historique d'Alice affiche cette dégustation.
3. **Confidentialité et Multi-utilisateurs :**
   * Déconnectez-vous et créez un compte "Bob".
   * Vérifiez que le stock et le tableau de bord de Bob sont bien à zéro (il ne voit pas la cave d'Alice).
   * Allez dans le "Catalogue" : Bob peut voir le vin créé par Alice. Sur la fiche du vin, il peut voir la note de 16/20 et le commentaire d'Alice, **sans** voir dans quelle étagère la bouteille était stockée ni son prix d'achat.