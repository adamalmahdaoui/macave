"""demo.py : Script pour générer le jeu de démonstration exigé par le sujet."""
from db import get_connection, init_db
from services import CompteService, CaveService, CatalogueService
import os

if os.path.exists("macave.db"):
    os.remove("macave.db")

conn = get_connection()
init_db(conn)

comptes = CompteService(conn)
cave = CaveService(conn)
catalogue = CatalogueService(conn)

print("🍷 Initialisation du jeu de démonstration MaCave...")

alice = comptes.creer_compte("Alice", "alice@test.fr", "motdepasse1")
bob = comptes.creer_compte("Bob", "bob@test.fr", "motdepasse2")
print("- Utilisateurs 'Alice' et 'Bob' créés (Mdp: motdepasse1 / motdepasse2).")

vin1 = catalogue.creer_ou_trouver_vin("Château Cheval Blanc", "Grand Cru", "rouge", 2015, "Bordeaux", "Exceptionnel")
vin2 = catalogue.creer_ou_trouver_vin("Domaine Ott", "Château de Selle", "rose", 2022, "Provence", "")
vin3 = catalogue.creer_ou_trouver_vin("Ruinart", "Blanc de Blancs", "effervescent", None, "Champagne", "Sans millésime")
print("- 3 Vins ajoutés au catalogue communautaire.")

eta_alice_1 = cave.creer_etagere(alice.id, "Grands Crus", 12)
eta_alice_2 = cave.creer_etagere(alice.id, "À boire vite", 6)

ids_cheval = cave.ajouter_bouteilles(alice.id, eta_alice_1.id, vin1.id, 4, 150.0)
cave.ajouter_bouteilles(alice.id, eta_alice_2.id, vin2.id, 2, 25.50)

cave.archiver_bouteille(alice.id, ids_cheval[0], 18, "Un vin majestueux, parfait avec la viande.")
print("- Cave d'Alice remplie. 1 bouteille bue (Note : 18/20).")

eta_bob = cave.creer_etagere(bob.id, "Petite Cave", 10)
ids_cheval_bob = cave.ajouter_bouteilles(bob.id, eta_bob.id, vin1.id, 1, 145.0)

cave.archiver_bouteille(bob.id, ids_cheval_bob[0], 15, "Très bon, mais un peu jeune.")
print("- Cave de Bob remplie. 1 bouteille bue (Note : 15/20).")

conn.close()
print("\n✅ Terminé ! Le jeu de démo est prêt. Lancez 'python app.py'.")