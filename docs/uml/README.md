# Diagrammes UML de MaCave

Un fichier par diagramme. Chaque fichier contient la **source** du diagramme
(langage Mermaid, un format texte) : GitHub le dessine directement quand on ouvre
le fichier, il n'y a donc pas d'image à tenir à jour à côté.

Pour modifier un diagramme ou l'exporter en image (PNG, SVG) pour un rapport :
copier son bloc de texte dans https://mermaid.live, puis utiliser « Actions ».

Les diagrammes correspondent au code final (`models.py`, `services.py`, `persistance.py`).

| Diagramme | Ce qu'il montre |
|---|---|
| [1. Cas d'utilisation](1-cas-utilisation.md) | Qui peut faire quoi : le visiteur et l'utilisateur connecté. |
| [2. Diagramme de classes (modèle métier)](2-classes-metier.md) | Les 6 classes du sujet (`models.py`), avec attributs typés, méthodes et multiplicités. |
| [3. Diagramme de classes (services et persistance)](3-classes-services-persistance.md) | Les 3 services (`services.py`) et la classe `BaseDeDonnees` (`persistance.py`). |
| [4. Séquence : archiver une bouteille avec une évaluation](4-sequence-archivage.md) | Archiver une bouteille avec une évaluation, étape par étape. |
| [5. Séquence : ajouter plusieurs bouteilles identiques](5-sequence-ajout-multiple.md) | Ajouter plusieurs bouteilles identiques, tout ou rien. |
| [6. Annexe : schéma relationnel (base SQLite)](6-schema-relationnel.md) | Annexe (pas de l'UML) : les tables réelles de `schema.sql`. |
