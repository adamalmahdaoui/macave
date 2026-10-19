"""db.py : couche PERSISTANCE (connexion SQLite, création des tables, transactions)."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from models import Vin

DOSSIER = Path(__file__).parent
CHEMIN_BASE = DOSSIER / "macave.db"
CHEMIN_SCHEMA = DOSSIER / "schema.sql"


def get_connection(chemin=CHEMIN_BASE):
    """Ouvre une connexion SQLite.

    Pour les tests, on peut passer ":memory:" (base temporaire en mémoire).
    """
    conn = sqlite3.connect(chemin)
    # row_factory : on accède aux colonnes par leur nom (ligne["nom"])
    conn.row_factory = sqlite3.Row
    # SQLite ignore les clés étrangères par défaut : on les active à chaque connexion
    conn.execute("PRAGMA foreign_keys = ON")
    # Fonction SQL "normaliser(...)" : permet de chercher sans tenir compte
    # des accents ni de la casse ("chateau" trouve "Château")
    conn.create_function("normaliser", 1, Vin.normaliser)
    return conn


def init_db(conn):
    """Crée les tables à partir de schema.sql (sans effet si elles existent déjà)."""
    conn.executescript(CHEMIN_SCHEMA.read_text(encoding="utf-8"))


@contextmanager
def transaction(conn):
    """Exécute un bloc "tout ou rien" (atomicité).

    Utilisation :
        with transaction(conn):
            ... plusieurs écritures ...

    - Si le bloc se termine normalement : COMMIT (tout est enregistré).
    - Si une exception survient : ROLLBACK (RIEN n'est enregistré), puis
      l'exception continue vers la couche web qui affichera le message.

    BEGIN IMMEDIATE réserve tout de suite l'écriture : pendant qu'on vérifie
    la capacité d'une étagère, personne d'autre ne peut la modifier.
    """
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
        conn.commit()
    except Exception:
        conn.rollback()
        raise
