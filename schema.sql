-- schema.sql : création des tables de MaCave
-- "IF NOT EXISTS" permet de relancer le script sans erreur.
-- Rappel : SQLite n'applique les clés étrangères que si on exécute
-- PRAGMA foreign_keys = ON à chaque connexion (c'est fait dans persistance.py).

CREATE TABLE IF NOT EXISTS utilisateur (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    identifiant TEXT NOT NULL UNIQUE COLLATE NOCASE,   -- "Adam" et "adam" = même identifiant
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    mot_de_passe_hash TEXT NOT NULL                    -- jamais le mot de passe en clair
);

-- Une cave par utilisateur (relation 1 pour 1 grâce à UNIQUE)
CREATE TABLE IF NOT EXISTS cave (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    utilisateur_id INTEGER NOT NULL UNIQUE REFERENCES utilisateur(id)
);

CREATE TABLE IF NOT EXISTS etagere (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cave_id INTEGER NOT NULL REFERENCES cave(id),
    nom TEXT NOT NULL COLLATE NOCASE,                  -- insensible à la casse
    capacite INTEGER NOT NULL CHECK (capacite > 0),
    UNIQUE (cave_id, nom)                              -- R2 : nom unique dans une cave
);

-- Référence partagée du catalogue (un vin, pas un exemplaire)
CREATE TABLE IF NOT EXISTS vin (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domaine TEXT NOT NULL,
    nom TEXT NOT NULL,
    type TEXT NOT NULL CHECK (type IN ('rouge','blanc','rose','effervescent')),
    millesime INTEGER CHECK (millesime IS NULL OR millesime BETWEEN 1800 AND 2100),
    region TEXT NOT NULL,
    description TEXT,
    photo TEXT,                                        -- chemin du fichier image
    cle_identite TEXT NOT NULL UNIQUE                  -- anti-doublon, calculée en Python
);

-- Exemplaire physique d'un vin
CREATE TABLE IF NOT EXISTS bouteille (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vin_id INTEGER NOT NULL REFERENCES vin(id),
    cave_id INTEGER NOT NULL REFERENCES cave(id),
    etagere_id INTEGER REFERENCES etagere(id),         -- NULL quand la bouteille est archivée
    prix_achat REAL NOT NULL CHECK (prix_achat >= 0),
    date_ajout TEXT NOT NULL,
    statut TEXT NOT NULL CHECK (statut IN ('en_stock','archivee')),
    date_sortie TEXT,
    -- Une bouteille en stock a une étagère, une archivée n'en a pas
    CHECK ((statut = 'en_stock' AND etagere_id IS NOT NULL)
        OR (statut = 'archivee'  AND etagere_id IS NULL))
);

-- Une évaluation par bouteille archivée (UNIQUE sur bouteille_id)
CREATE TABLE IF NOT EXISTS evaluation (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bouteille_id INTEGER NOT NULL UNIQUE REFERENCES bouteille(id),
    note INTEGER NOT NULL CHECK (note BETWEEN 0 AND 20),
    commentaire TEXT
);
