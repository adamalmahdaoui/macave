# 4. Séquence : archiver une bouteille avec une évaluation

[Retour au sommaire des diagrammes](README.md)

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
