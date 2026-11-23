"""demo.py : crée le jeu de démonstration demandé par le sujet.

Lancement :  python demo.py   (ATTENTION : efface la base macave.db existante)

Contenu : 2 utilisateurs, plusieurs étagères et vins, des exemplaires
identiques et des évaluations. Le vin "Château Montelena" reçoit les notes
16, 12 et 17 : sa moyenne communautaire affiche 15/20.
"""
from persistance import CHEMIN_BASE, BaseDeDonnees
from services import CatalogueService, CaveService, CompteService

CHEMIN_BASE.unlink(missing_ok=True)   # repart d'une base vide
bd = BaseDeDonnees(CHEMIN_BASE)       # crée le fichier et les tables

comptes = CompteService(bd)
cave = CaveService(bd)
catalogue = CatalogueService(bd)

# ---- Utilisateurs
alice = comptes.creer_compte("alice", "alice@exemple.fr", "motdepasse1")
bob = comptes.creer_compte("bob", "bob@exemple.fr", "motdepasse2")

# ---- Catalogue partagé
montelena = catalogue.creer_ou_trouver_vin(
    "Château Montelena", "Cabernet Sauvignon", "rouge", 1967, "Californie",
    "Cabernet de la Napa Valley.")
ott = catalogue.creer_ou_trouver_vin("Domaine Ott", "Château de Selle", "rose", 2022, "Provence")
ruinart = catalogue.creer_ou_trouver_vin("Ruinart", "Blanc de Blancs", "effervescent", None, "Champagne")
huet = catalogue.creer_ou_trouver_vin("Domaine Huet", "Le Haut-Lieu Sec", "blanc", 2019, "Loire")

# ---- Cave d'Alice
rouges = cave.creer_etagere(alice.id, "Rouges", 10)
fraicheur = cave.creer_etagere(alice.id, "Blancs et bulles", 6)
ids_alice = cave.ajouter_bouteilles(alice.id, rouges.id, montelena.id, 5, 45)   # 5 exemplaires identiques
cave.ajouter_bouteilles(alice.id, fraicheur.id, ruinart.id, 2, 62.5)
cave.ajouter_bouteilles(alice.id, fraicheur.id, huet.id, 1, 28)
cave.archiver_bouteille(alice.id, ids_alice[0], 16, "Encore très vivant.")
cave.archiver_bouteille(alice.id, ids_alice[1], 17, "Meilleur après une heure en carafe.")

# ---- Cave de Bob
etagere_bob = cave.creer_etagere(bob.id, "Cellier", 12)
ids_bob = cave.ajouter_bouteilles(bob.id, etagere_bob.id, montelena.id, 2, 50)
cave.ajouter_bouteilles(bob.id, etagere_bob.id, ott.id, 3, 24)
cave.archiver_bouteille(bob.id, ids_bob[0], 12, "Un peu fermé.")

bd.fermer()
print("Jeu de démonstration créé dans", CHEMIN_BASE.name)
print("Comptes : alice / motdepasse1   et   bob / motdepasse2")
print("Lancez ensuite : python app.py")
