"""Test de persistance : les données survivent à un "redémarrage" de l'application."""
from persistance import BaseDeDonnees
from services import CompteService, CaveService, CatalogueService


# Ici, pas de base en mémoire : on utilise un vrai fichier, pour pouvoir le fermer et le rouvrir
def test_donnees_conservees_apres_redemarrage(tmp_path):
    # tmp_path : dossier temporaire fourni par pytest (supprimé après le test)
    fichier = tmp_path / "test_macave.db"

    # --- 1re "exécution" de l'application : on crée des données puis on ferme
    bd = BaseDeDonnees(fichier)
    alice = CompteService(bd).creer_compte("alice", "alice@example.fr", "motdepasse1")
    cave = CaveService(bd)
    etagere = cave.creer_etagere(alice.id, "Rouges", 10)
    vin = CatalogueService(bd).creer_ou_trouver_vin("Dom", "Cuvée", "rouge", 2015, "Bordeaux")
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 3, 15)   # 3 bouteilles
    cave.archiver_bouteille(alice.id, ids[0], 16, "Très bon")            # 1 bue, notée 16
    bd.fermer()

    # --- 2e exécution : on rouvre le même fichier (les tables sont recréées "si besoin")
    bd = BaseDeDonnees(fichier)         # ne doit ni échouer ni effacer les données
    cave = CaveService(bd)
    catalogue = CatalogueService(bd)

    # On vérifie que tout est encore là : compte, étagère, bouteilles, dégustation, moyenne
    assert CompteService(bd).authentifier("alice", "motdepasse1").id == alice.id
    assert cave.etageres_de(alice.id)[0].occupation == 2          # 2 en stock
    assert len(catalogue.historique(alice.id)) == 1               # 1 dégustation
    assert catalogue.fiche_vin(vin.id, alice.id)["vin"].note_moyenne == 16
    bd.fermer()
