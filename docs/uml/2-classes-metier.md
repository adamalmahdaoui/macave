# 2. Diagramme de classes (modèle métier)

[Retour au sommaire des diagrammes](README.md)

Les 6 classes de `models.py`, avec leurs attributs typés, leurs méthodes principales et les multiplicités.

```mermaid
classDiagram
    direction LR

    class Utilisateur {
        +int id
        +str identifiant
        +str email
        +str mot_de_passe_hash
        +verifier_mot_de_passe(mot_de_passe: str) bool
    }
    class Cave {
        +int id
        +capacite_totale() int
        +nombre_bouteilles() int
        +nombre_references() int
        +valeur_stock() float
        +occupation_globale() float
    }
    class Etagere {
        +int id
        +str nom
        +int capacite
        +int occupation
        +places_libres() int
        +taux_occupation() float
        +peut_accueillir(nombre: int) bool
        +peut_reduire_a(capacite: int) bool
        +est_vide() bool
    }
    class Vin {
        +int id
        +str domaine
        +str nom
        +str type
        +int millesime
        +str region
        +str description
        +str photo
        +str cle_identite
        +float note_moyenne
        +normaliser(texte: str)$ str
        +calculer_cle(domaine, nom, type, millesime, region)$ str
    }
    class Bouteille {
        +int id
        +float prix_achat
        +str date_ajout
        +str statut
        +str date_sortie
        +est_en_stock() bool
        +verifier_en_stock(action: str)
        +deplacer_vers(destination: Etagere)
        +changer_prix(prix: float)
        +marquer_archivee(date_sortie: str)
    }
    class Evaluation {
        +int id
        +int note
        +str commentaire
        +valider_note(valeur)$ int
        +modifier(note: int, commentaire: str)
    }

    Utilisateur "1" -- "1" Cave : possède
    Cave "1" *-- "0..*" Etagere : composée de
    Cave "1" -- "0..*" Bouteille : détient
    Etagere "0..1" -- "0..*" Bouteille : range
    Vin "1" -- "0..*" Bouteille : référence de
    Bouteille "1" -- "0..1" Evaluation : donne lieu à
```

À retenir :

- **Vin** = la référence du catalogue, partagée par tous. **Bouteille** = un exemplaire physique, privé.
  5 bouteilles identiques = 5 objets `Bouteille` reliés à **1 seul** `Vin`.
- **Composition** (losange plein) entre `Cave` et `Etagere` : une étagère n'existe pas sans sa cave.
- `occupation` et `note_moyenne` sont **calculées**, elles ne sont pas enregistrées dans la base.
- Une bouteille archivée n'a plus d'étagère (`0..1`), mais reste dans la cave pour l'historique.
- Les méthodes soulignées sur le dessin (`$` dans le texte) sont statiques : on les appelle sur la classe, sans objet (`Vin.normaliser(...)`).
