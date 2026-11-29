# 5. Séquence : ajouter plusieurs bouteilles identiques

[Retour au sommaire des diagrammes](README.md)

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
