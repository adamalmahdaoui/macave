"""Test de persistance : les données survivent à un "redémarrage" de l'application."""
from db import get_connection, init_db
from services import CompteService, CaveService, CatalogueService


def test_donnees_conservees_apres_redemarrage(tmp_path):
    # tmp_path : dossier temporaire fourni par pytest (supprimé après le test)
    fichier = tmp_path / "test_macave.db"

    # --- 1re "exécution" de l'application : on crée des données puis on ferme
    conn = get_connection(fichier)
    init_db(conn)
    alice = CompteService(conn).creer_compte("alice", "alice@example.fr", "motdepasse1")
    cave = CaveService(conn)
    etagere = cave.creer_etagere(alice.id, "Rouges", 10)
    vin = CatalogueService(conn).creer_ou_trouver_vin("Dom", "Cuvée", "rouge", 2015, "Bordeaux")
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 3, 15)
    cave.archiver_bouteille(alice.id, ids[0], 16, "Très bon")
    conn.close()

    # --- 2e exécution : nouvelle connexion sur le même fichier, init_db relancé
    conn = get_connection(fichier)
    init_db(conn)                       # ne doit ni échouer ni effacer les données
    cave = CaveService(conn)
    catalogue = CatalogueService(conn)

    assert CompteService(conn).authentifier("alice", "motdepasse1").id == alice.id
    assert cave.etageres_de(alice.id)[0].occupation == 2          # 2 en stock
    assert len(catalogue.historique(alice.id)) == 1               # 1 dégustation
    assert catalogue.fiche_vin(vin.id, alice.id)["vin"].note_moyenne == 16
    conn.close()
