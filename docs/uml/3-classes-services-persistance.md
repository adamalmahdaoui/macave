# 3. Diagramme de classes (services et persistance)

[Retour au sommaire des diagrammes](README.md)

Les trois services réalisent les actions complètes (vérifier, puis enregistrer). Ils ne
contiennent aucun SQL : ils appellent la classe `BaseDeDonnees` de `persistance.py`,
qui est le seul endroit où l'on écrit du SQL. Seules les méthodes principales sont dessinées.

```mermaid
classDiagram
    direction LR

    class CompteService {
        +creer_compte(identifiant, email, mot_de_passe) Utilisateur
        +authentifier(identifiant, mot_de_passe) Utilisateur
        +modifier_profil(utilisateur_id, email, nouveau_mot_de_passe)
    }
    class CaveService {
        +creer_etagere(utilisateur_id, nom, capacite) Etagere
        +ajouter_bouteilles(utilisateur_id, etagere_id, vin_id, quantite, prix_achat) list
        +deplacer_bouteille(utilisateur_id, bouteille_id, etagere_destination_id)
        +retirer_bouteille(utilisateur_id, bouteille_id)
        +archiver_bouteille(utilisateur_id, bouteille_id, note, commentaire) Evaluation
        +modifier_evaluation(utilisateur_id, evaluation_id, note, commentaire)
    }
    class CatalogueService {
        +creer_ou_trouver_vin(domaine, nom, type_vin, millesime, region) Vin
        +rechercher_vins(texte, type_vin, tri, ordre) list
        +stock_de(utilisateur_id, texte, type_vin, tri, ordre) list
        +historique(utilisateur_id, tri, ordre) list
        +fiche_vin(vin_id, utilisateur_id) dict
        +tableau_de_bord(utilisateur_id) dict
    }
    class BaseDeDonnees {
        +conn
        +trouver_etagere(utilisateur_id, etagere_id) Etagere
        +trouver_bouteille(utilisateur_id, bouteille_id) Bouteille
        +creer_bouteille(bouteille) int
        +enregistrer_bouteille(bouteille)
        +creer_evaluation(evaluation) Evaluation
        +rechercher_vins(texte, type_vin, tri, ordre) list
    }

    CompteService --> "1" BaseDeDonnees : bd
    CaveService --> "1" BaseDeDonnees : bd
    CatalogueService --> "1" BaseDeDonnees : bd
```

Chaque service garde un attribut `bd` (flèche pleine = association) : c'est l'objet
`BaseDeDonnees` qu'il utilise. Les services manipulent aussi les classes du diagramme 2
(`Etagere`, `Bouteille`, `Evaluation`...) pour appliquer les règles métier.
