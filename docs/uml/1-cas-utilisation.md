# 1. Cas d'utilisation

[Retour au sommaire des diagrammes](README.md)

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
