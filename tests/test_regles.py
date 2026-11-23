"""Tests des règles de gestion. Chaque test : préparer, agir, vérifier (assert)."""
import pytest

from models import RegleMetier, DonneesInvalides, AccesInterdit

# Comment lire ces tests :
# - les paramètres (cave, alice, etagere, vin...) sont des "fixtures" de conftest.py :
#   pytest les prépare tout seul avant chaque test, sur une base neuve en mémoire ;
# - "assert condition" : si la condition est fausse, le test échoue ;
# - "with pytest.raises(Erreur):" : le test réussit seulement si le bloc lève cette erreur.


def occupation(cave, utilisateur, etagere):
    """Nombre de bouteilles actuellement dans l'étagère."""
    # On relit les étagères depuis la base et on garde celle qui a le bon id
    return next(e.occupation for e in cave.etageres_de(utilisateur.id) if e.id == etagere.id)


# Scénario du sujet : 5 bouteilles identiques = 5 exemplaires et une seule référence
def test_ajout_de_5_bouteilles_identiques(cave, catalogue, alice, etagere, vin):
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 5, 25)
    assert len(ids) == 5                               # 5 exemplaires
    assert len(catalogue.rechercher_vins()) == 1       # mais 1 seule référence de vin


# R3 + scénario du sujet : 6 bouteilles sur une étagère à 5/10 -> refus sans ajout partiel
def test_depassement_de_capacite_refuse_sans_ajout_partiel(cave, alice, etagere, vin):
    cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 5, 10)      # 5/10
    with pytest.raises(RegleMetier):
        cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 6, 10)  # 5 + 6 > 10
    assert occupation(cave, alice, etagere) == 5                      # rien n'a été ajouté


# R2 : deux étagères d'une même cave ne peuvent pas avoir le même nom (majuscules ignorées)
def test_nom_d_etagere_unique_dans_une_cave(cave, alice, etagere):
    with pytest.raises(DonneesInvalides):
        cave.creer_etagere(alice.id, "rouges", 5)      # même nom que "Rouges"


# R4 : 4 bouteilles sur l'étagère, on ne peut pas réduire la capacité à 3
def test_capacite_non_reductible_sous_l_occupation(cave, alice, etagere, vin):
    cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 4, 10)
    with pytest.raises(RegleMetier):
        cave.modifier_etagere(alice.id, etagere.id, "Rouges", 3)


# R5 : une étagère qui contient une bouteille ne peut pas être supprimée
def test_suppression_d_une_etagere_non_vide_refusee(cave, alice, etagere, vin):
    cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 1, 10)
    with pytest.raises(RegleMetier):
        cave.supprimer_etagere(alice.id, etagere.id)


# R7 : on ne peut pas déplacer une bouteille vers une étagère déjà pleine
def test_deplacement_vers_une_etagere_pleine_refuse(cave, alice, etagere, vin):
    petite = cave.creer_etagere(alice.id, "Petite", 1)                # capacité 1
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 2, 10)
    cave.deplacer_bouteille(alice.id, ids[0], petite.id)              # petite : 1/1
    with pytest.raises(RegleMetier):
        cave.deplacer_bouteille(alice.id, ids[1], petite.id)          # plus de place


# Scénario du sujet : après un déplacement, l'occupation des deux étagères est à jour
def test_deplacement_met_a_jour_les_deux_etageres(cave, alice, etagere, vin):
    blancs = cave.creer_etagere(alice.id, "Blancs", 6)
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 3, 10)   # Rouges : 3/10
    cave.deplacer_bouteille(alice.id, ids[0], blancs.id)
    assert occupation(cave, alice, etagere) == 2       # une de moins sur Rouges
    assert occupation(cave, alice, blancs) == 1        # une de plus sur Blancs


# R6 : retirer 1 bouteille sur 5 en laisse 4, et le vin reste au catalogue
def test_retrait_d_un_exemplaire_parmi_cinq(cave, catalogue, alice, etagere, vin):
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 5, 10)
    cave.retirer_bouteille(alice.id, ids[0])
    assert occupation(cave, alice, etagere) == 4       # 4 bouteilles restent
    assert len(catalogue.rechercher_vins()) == 1       # le vin reste au catalogue


# Scénario du sujet : archiver 1 exemplaire sur 5 -> 4 en stock et 1 dans l'historique
def test_archivage_d_un_exemplaire_parmi_cinq(cave, catalogue, alice, etagere, vin):
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 5, 10)
    cave.archiver_bouteille(alice.id, ids[0], 16, "Très bon")
    assert occupation(cave, alice, etagere) == 4       # 4 en stock
    assert len(catalogue.historique(alice.id)) == 1    # 1 dans l'historique


# La note est obligatoire à l'archivage : sans note, la bouteille reste en stock
def test_archivage_sans_note_refuse(cave, alice, etagere, vin):
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 1, 10)
    with pytest.raises(DonneesInvalides):
        cave.archiver_bouteille(alice.id, ids[0], None)
    assert occupation(cave, alice, etagere) == 1       # toujours en stock


# R8 : une bouteille archivée ne peut plus être retirée
def test_bouteille_archivee_non_modifiable(cave, alice, etagere, vin):
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 1, 10)
    cave.archiver_bouteille(alice.id, ids[0], 12)
    with pytest.raises(RegleMetier):
        cave.retirer_bouteille(alice.id, ids[0])


# R10 + scénario du sujet : notes 16, 12 et 17 (deux d'Alice, une de Bob) -> moyenne 15
def test_moyenne_16_12_17_donne_15(cave, catalogue, alice, bob, etagere, vin):
    ids_alice = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 2, 10)
    etagere_bob = cave.creer_etagere(bob.id, "Cave", 5)
    ids_bob = cave.ajouter_bouteilles(bob.id, etagere_bob.id, vin.id, 1, 10)
    cave.archiver_bouteille(alice.id, ids_alice[0], 16)
    cave.archiver_bouteille(alice.id, ids_alice[1], 12)   # même utilisateur, deuxième note
    cave.archiver_bouteille(bob.id, ids_bob[0], 17)
    assert catalogue.fiche_vin(vin.id, alice.id)["vin"].note_moyenne == 15   # (16+12+17)/3


# R9 : sans évaluation, pas de moyenne (None, affiché « Non évalué » et pas 0)
def test_vin_sans_evaluation_n_a_pas_de_moyenne(catalogue, alice, vin):
    assert catalogue.fiche_vin(vin.id, alice.id)["vin"].note_moyenne is None


# Anti-doublon : espaces, majuscules différentes -> c'est le même vin
def test_pas_de_doublon_de_vin(catalogue):
    a = catalogue.creer_ou_trouver_vin("Domaine Huet", "Le Haut-Lieu", "blanc", 2019, "Loire")
    b = catalogue.creer_ou_trouver_vin("  domaine HUET ", "le haut-lieu", "blanc", 2019, "loire")
    assert a.id == b.id                                # la référence a été réutilisée


# R1 : Bob ne peut ni voir l'étagère d'Alice ni retirer sa bouteille
def test_acces_refuse_aux_donnees_d_un_autre_utilisateur(cave, alice, bob, etagere, vin):
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 1, 10)
    with pytest.raises(AccesInterdit):
        cave.contenu_etagere(bob.id, etagere.id)       # voir
    with pytest.raises(AccesInterdit):
        cave.retirer_bouteille(bob.id, ids[0])         # modifier


# R1 (suite) + scénario du sujet : les avis sont partagés, la cave reste privée
def test_evaluations_visibles_par_les_deux_comptes(cave, catalogue, alice, bob, etagere, vin):
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 1, 10)
    cave.archiver_bouteille(alice.id, ids[0], 18, "Superbe")
    avis_bob = catalogue.fiche_vin(vin.id, bob.id)["evaluations"]
    assert avis_bob == catalogue.fiche_vin(vin.id, alice.id)["evaluations"]   # mêmes avis
    assert avis_bob[0]["note"] == 18 and avis_bob[0]["auteur"] == "alice"
    assert catalogue.fiche_vin(vin.id, bob.id)["mes_exemplaires"] == []      # pas la cave d'Alice


# @pytest.mark.parametrize : le même test est lancé 4 fois, une fois par note de la liste
@pytest.mark.parametrize("note", [-1, 21, 12.5, "abc"])
def test_note_invalide_refusee(cave, alice, etagere, vin, note):
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 1, 10)
    with pytest.raises(DonneesInvalides):              # hors de 0 à 20, décimale ou texte
        cave.archiver_bouteille(alice.id, ids[0], note)
