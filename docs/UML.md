# Diagrammes UML de MaCave

Ce fichier contient les **sources** des diagrammes (langage Mermaid, un format
texte). GitHub les dessine directement quand on ouvre ce fichier : pas d'image à
tenir à jour à côté.

Pour modifier un diagramme ou l'exporter en image (PNG, SVG) pour un rapport :
copier son bloc de texte dans https://mermaid.live, puis utiliser « Actions ».

Les diagrammes correspondent au code final (`models.py`, `services.py`, `persistance.py`).

---

## 1. Cas d'utilisation

Qui peut faire quoi. Un visiteur peut seulement créer un compte ou se connecter.
Toutes les autres actions demandent d'être connecté.

```mermaid
flowchart LR
    V(["Visiteur"])
    U(["Utilisateur connecté"])

    subgraph MaCave
        direction TB
        I([S'inscrire])
        C([Se connecter])
        P([Gérer son profil])
        E([Gérer ses étagères])
        A([Ajouter des bouteilles identiques])
        R([Créer une référence de vin])
        D([Déplacer une bouteille])
        M([Modifier le prix d'une bouteille])
        X([Retirer une bouteille])
        H([Archiver une bouteille après dégustation])
        N([Noter et commenter])
        S([Consulter son stock, son historique, son tableau de bord])
        K([Consulter le catalogue et les avis])
    end

    V --- I
    V --- C
    U --- P
    U --- E
    U --- A
    U --- D
    U --- M
    U --- X
    U --- H
    U --- S
    U --- K
    R -. "«étendre»" .-> A
    H -. "«inclure»" .-> N
```

- **inclure** : archiver une bouteille oblige à saisir une note.
- **étendre** : en ajoutant des bouteilles, on peut créer une nouvelle référence si le vin n'existe pas.

---

## 2. Diagramme de classes (modèle métier)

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

---

## 3. Diagramme de classes (services et persistance)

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

---

## 4. Séquence : archiver une bouteille avec une évaluation

```mermaid
sequenceDiagram
    actor U as Utilisateur
    participant W as app.py (route)
    participant S as CaveService
    participant B as Bouteille
    participant D as BaseDeDonnees

    U->>W: envoie note et commentaire
    W->>S: archiver_bouteille(utilisateur_id, bouteille_id, note, commentaire)
    S->>S: valider la note (entier de 0 à 20)
    S->>D: début de transaction (with bd.conn)
    S->>D: trouver_bouteille(utilisateur_id, bouteille_id)
    D-->>S: objet Bouteille
    S->>B: marquer_archivee(date du jour)
    alt bouteille déjà archivée
        B-->>S: erreur RegleMetier
        S->>D: annuler (rollback)
        S-->>W: erreur
        W-->>U: message rouge
    else bouteille en stock
        S->>D: enregistrer_bouteille(bouteille)
        S->>D: creer_evaluation(evaluation)
        S->>D: valider (commit)
        S-->>W: évaluation créée
        W-->>U: message vert, page Historique
    end
```

Les deux écritures (bouteille + évaluation) sont dans **une seule transaction** : tout est enregistré, ou rien.

---

## 5. Séquence : ajouter plusieurs bouteilles identiques

```mermaid
sequenceDiagram
    actor U as Utilisateur
    participant W as app.py (route)
    participant S as CaveService
    participant E as Etagere
    participant D as BaseDeDonnees

    U->>W: étagère, vin, quantité, prix
    W->>S: ajouter_bouteilles(utilisateur_id, etagere_id, vin_id, quantite, prix)
    S->>S: valider quantité (entier > 0) et prix (>= 0)
    S->>D: début de transaction (with bd.conn)
    S->>D: trouver_etagere(utilisateur_id, etagere_id)
    D-->>S: objet Etagere (avec son occupation)
    S->>E: peut_accueillir(quantite)
    alt place insuffisante
        E-->>S: faux
        S->>D: annuler (rollback)
        S-->>W: erreur "Capacité dépassée"
        W-->>U: message rouge, aucune bouteille ajoutée
    else place suffisante
        E-->>S: vrai
        loop quantite fois
            S->>D: creer_bouteille(bouteille) (même vin_id)
        end
        S->>D: valider (commit)
        W-->>U: message vert
    end
```

---

## 6. Annexe : schéma relationnel (base SQLite)

Ce n'est pas un diagramme UML, mais il montre les tables réelles de `schema.sql`.

```mermaid
erDiagram
    utilisateur ||--|| cave : possede
    cave ||--o{ etagere : contient
    cave ||--o{ bouteille : detient
    etagere |o--o{ bouteille : range
    vin ||--o{ bouteille : reference
    bouteille ||--o| evaluation : "donne lieu a"

    utilisateur {
        int id PK
        text identifiant UK
        text email UK
        text mot_de_passe_hash
    }
    cave {
        int id PK
        int utilisateur_id FK,UK
    }
    etagere {
        int id PK
        int cave_id FK
        text nom "unique dans la cave"
        int capacite "> 0"
    }
    vin {
        int id PK
        text domaine
        text nom
        text type
        int millesime "peut etre vide"
        text region
        text description
        text photo
        text cle_identite UK
    }
    bouteille {
        int id PK
        int vin_id FK
        int cave_id FK
        int etagere_id FK "vide si archivee"
        real prix_achat
        text date_ajout
        text statut "en_stock ou archivee"
        text date_sortie
    }
    evaluation {
        int id PK
        int bouteille_id FK,UK
        int note "0 a 20"
        text commentaire
    }
```
