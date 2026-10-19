"""Tests : contrôle d'accès (R1, R12), données invalides, doublons, tri, tableau de bord."""
import pytest

from models import AccesInterdit, DonneesInvalides


# ------------------------------------------------------------ comptes
def test_mot_de_passe_stocke_haché_jamais_en_clair(conn, alice):
    ligne = conn.execute(
        "SELECT mot_de_passe_hash FROM utilisateur WHERE id = ?", (alice.id,)).fetchone()
    assert "motdepasse1" not in ligne["mot_de_passe_hash"]


def test_connexion_correcte_et_incorrecte(comptes, alice):
    assert comptes.authentifier("ALICE", "motdepasse1").id == alice.id   # casse ignorée
    with pytest.raises(DonneesInvalides):
        comptes.authentifier("alice", "mauvais")


def test_identifiant_et_email_uniques(comptes, alice):
    with pytest.raises(DonneesInvalides):
        comptes.creer_compte("Alice", "autre@example.fr", "motdepasse1")
    with pytest.raises(DonneesInvalides):
        comptes.creer_compte("autre", "ALICE@example.fr", "motdepasse1")


def test_creation_de_compte_donne_une_cave_privee_accessible(cave, alice):
    assert cave.etageres_de(alice.id) == []        # cave vide mais accessible


# ------------------------------------------------------------ contrôle d'accès (R1)
def test_second_utilisateur_ne_voit_pas_le_stock_du_premier(cave, catalogue, alice, bob, etagere, vin):
    cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 3, 10)
    assert catalogue.stock_de(bob.id) == []                    # stock privé
    assert cave.etageres_de(bob.id) == []
    assert catalogue.tableau_de_bord(bob.id)["nombre_bouteilles"] == 0


def test_second_utilisateur_ne_peut_rien_modifier_chez_le_premier(cave, bob, alice, etagere, vin):
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 2, 10)
    etagere_bob = cave.creer_etagere(bob.id, "Cave", 5)

    with pytest.raises(AccesInterdit):
        cave.contenu_etagere(bob.id, etagere.id)               # consulter
    with pytest.raises(AccesInterdit):
        cave.ajouter_bouteilles(bob.id, etagere.id, vin.id, 1, 10)
    with pytest.raises(AccesInterdit):
        cave.modifier_etagere(bob.id, etagere.id, "Piraté", 99)
    with pytest.raises(AccesInterdit):
        cave.supprimer_etagere(bob.id, etagere.id)
    with pytest.raises(AccesInterdit):
        cave.deplacer_bouteille(bob.id, ids[0], etagere_bob.id)
    with pytest.raises(AccesInterdit):
        cave.retirer_bouteille(bob.id, ids[0])
    with pytest.raises(AccesInterdit):
        cave.archiver_bouteille(bob.id, ids[0], 10)
    assert cave.etageres_de(alice.id)[0].occupation == 2       # rien n'a changé


def test_on_ne_modifie_que_ses_propres_evaluations(cave, alice, bob, etagere, vin):   # R12
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 1, 10)
    evaluation = cave.archiver_bouteille(alice.id, ids[0], 14)
    with pytest.raises(AccesInterdit):
        cave.modifier_evaluation(bob.id, evaluation.id, 0)


def test_evaluations_communautaires_visibles_par_tous_sans_reveler_la_cave(
        cave, catalogue, alice, bob, etagere, vin):
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 2, 33)
    cave.archiver_bouteille(alice.id, ids[0], 18, "Superbe")

    fiche_bob = catalogue.fiche_vin(vin.id, bob.id)
    assert fiche_bob["evaluations"][0]["note"] == 18
    assert fiche_bob["evaluations"][0]["auteur"] == "alice"
    assert fiche_bob["mes_exemplaires"] == []                  # il ne voit pas le stock d'Alice
    # Aucune information de cave (étagère, prix) dans l'évaluation publiée
    assert set(fiche_bob["evaluations"][0]) == {
        "evaluation_id", "note", "commentaire", "date_sortie", "auteur_id", "auteur"}


# ------------------------------------------------------------ données invalides
@pytest.mark.parametrize("quantite", [0, -3, "abc", 2.5, "", None, True])
def test_quantite_invalide_refusee(cave, alice, etagere, vin, quantite):
    with pytest.raises(DonneesInvalides):
        cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, quantite, 10)
    assert cave.etageres_de(alice.id)[0].occupation == 0


@pytest.mark.parametrize("capacite", [0, -1, "x", 1.5, ""])
def test_capacite_invalide_refusee(cave, alice, capacite):
    with pytest.raises(DonneesInvalides):
        cave.creer_etagere(alice.id, "Test", capacite)


@pytest.mark.parametrize("prix", [-1, "abc", "", None, float("nan")])
def test_prix_invalide_refuse(cave, alice, etagere, vin, prix):
    with pytest.raises(DonneesInvalides):
        cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 1, prix)


@pytest.mark.parametrize("note", [-1, 21, "15.5", 15.5, "abc", "", None])
def test_note_invalide_refusee(cave, alice, etagere, vin, note):
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 1, 10)
    with pytest.raises(DonneesInvalides):
        cave.archiver_bouteille(alice.id, ids[0], note)


@pytest.mark.parametrize("note", [0, 20, "7"])
def test_notes_limites_acceptees(cave, alice, etagere, vin, note):
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 1, 10)
    cave.archiver_bouteille(alice.id, ids[0], note)


def test_prix_avec_virgule_accepte(cave, catalogue, alice, etagere, vin):
    cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 1, "12,50")
    assert catalogue.stock_de(alice.id)[0]["prix_achat"] == 12.5


# ------------------------------------------------------------ doublons de vins
def test_pas_de_doublon_malgre_espaces_casse_et_accents(catalogue):
    v1 = catalogue.creer_ou_trouver_vin("Château Montelena", "Cabernet", "rouge", 1967, "Californie")
    v2 = catalogue.creer_ou_trouver_vin("  chateau   MONTELENA ", "cabernet", "Rouge", "1967", " californie")
    assert v1.id == v2.id


def test_vins_differents_si_millesime_ou_type_differents(catalogue):
    v1 = catalogue.creer_ou_trouver_vin("Dom", "Cuvée", "rouge", 2015, "Bordeaux")
    v2 = catalogue.creer_ou_trouver_vin("Dom", "Cuvée", "rouge", 2016, "Bordeaux")
    v3 = catalogue.creer_ou_trouver_vin("Dom", "Cuvée", "blanc", 2015, "Bordeaux")
    assert len({v1.id, v2.id, v3.id}) == 3


def test_vin_sans_millesime_accepte_et_sans_doublon(catalogue):
    v1 = catalogue.creer_ou_trouver_vin("Champ", "Brut", "effervescent", None, "Champagne")
    v2 = catalogue.creer_ou_trouver_vin("Champ", "Brut", "effervescent", "", "champagne")
    assert v1.id == v2.id and v1.millesime is None


@pytest.mark.parametrize("type_vin, millesime", [("orange", 2015), ("rouge", 1700), ("rouge", "abc")])
def test_vin_invalide_refuse(catalogue, type_vin, millesime):
    with pytest.raises(DonneesInvalides):
        catalogue.creer_ou_trouver_vin("Dom", "Cuvée", type_vin, millesime, "Bordeaux")


# ------------------------------------------------------------ recherche et tri
def test_recherche_sans_tenir_compte_des_accents_et_de_la_casse(catalogue):
    catalogue.creer_ou_trouver_vin("Château Margaux", "Grand Vin", "rouge", 2000, "Bordeaux")
    catalogue.creer_ou_trouver_vin("Domaine Ott", "Rosé", "rose", 2020, "Provence")
    assert [v["domaine"] for v in catalogue.rechercher_vins("CHATEAU")] == ["Château Margaux"]
    assert len(catalogue.rechercher_vins(type_vin="rose")) == 1


def test_tri_millesime_valeurs_absentes_toujours_en_dernier(catalogue):
    catalogue.creer_ou_trouver_vin("A", "x", "rouge", 2010, "R")
    catalogue.creer_ou_trouver_vin("B", "x", "effervescent", None, "R")
    catalogue.creer_ou_trouver_vin("C", "x", "rouge", 2000, "R")
    croissant = [v["millesime"] for v in catalogue.rechercher_vins(tri="millesime", ordre="asc")]
    decroissant = [v["millesime"] for v in catalogue.rechercher_vins(tri="millesime", ordre="desc")]
    assert croissant == [2000, 2010, None]
    assert decroissant == [2010, 2000, None]


def test_critere_de_tri_inconnu_refuse_contre_l_injection_sql(catalogue):
    with pytest.raises(DonneesInvalides):
        catalogue.rechercher_vins(tri="nom; DROP TABLE vin")


def test_tri_du_stock_par_prix_porte_sur_les_exemplaires(cave, catalogue, alice, etagere, vin):
    cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 1, 10)
    cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 1, 30)
    cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 1, 20)
    prix = [b["prix_achat"] for b in catalogue.stock_de(alice.id, tri="prix_achat", ordre="desc")]
    assert prix == [30, 20, 10]


def test_tri_historique_par_note_personnelle(cave, catalogue, alice, etagere, vin):
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 3, 10)
    for identifiant, note in zip(ids, [12, 18, 5]):
        cave.archiver_bouteille(alice.id, identifiant, note)
    notes = [h["note"] for h in catalogue.historique(alice.id, tri="note_personnelle", ordre="desc")]
    assert notes == [18, 12, 5]


# ------------------------------------------------------------ tableau de bord
def test_tableau_de_bord_sans_etagere_pas_de_division_par_zero(catalogue, alice):
    bord = catalogue.tableau_de_bord(alice.id)
    assert bord["nombre_etageres"] == 0
    assert bord["occupation_globale"] is None       # état explicite, pas d'erreur


def test_tableau_de_bord_indicateurs(cave, catalogue, alice, etagere, vin):
    autre_vin = catalogue.creer_ou_trouver_vin("Dom", "Blanc", "blanc", 2020, "Loire")
    cave.creer_etagere(alice.id, "Blancs", 10)
    cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 3, 10)        # 30 euros
    cave.ajouter_bouteilles(alice.id, etagere.id, autre_vin.id, 1, 20)  # 20 euros
    bord = catalogue.tableau_de_bord(alice.id)
    assert bord["nombre_bouteilles"] == 4
    assert bord["nombre_references"] == 2
    assert bord["nombre_etageres"] == 2
    assert bord["occupation_globale"] == 20.0       # 4 / (10 + 10) = 20 %
    assert bord["valeur_stock"] == 50
