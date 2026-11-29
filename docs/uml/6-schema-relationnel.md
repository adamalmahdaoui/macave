# 6. Annexe : schéma relationnel (base SQLite)

[Retour au sommaire des diagrammes](README.md)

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
