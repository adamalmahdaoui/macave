"""Tests des règles de gestion (scénarios de référence du sujet).

Convention de lecture : chaque test suit 3 temps
  1) préparer  2) agir  3) vérifier (assert)
"""
import pytest

from models import RegleMetier, DonneesInvalides


def occupation(cave, utilisateur, etagere):
    """Petit outil : occupation actuelle d'une étagère."""
    return next(e.occupation for e in cave.etageres_de(utilisateur.id) if e.id == etagere.id)


# ---------------------------------------------------------------- étagères
def test_etagere_creee_avec_occupation_zero(etagere):
    assert etagere.capacite == 10
    assert etagere.occupation == 0            # scénario : 0/10


def test_nom_etagere_unique_dans_une_cave(cave, alice, etagere):          # R2
    with pytest.raises(DonneesInvalides):
        cave.creer_etagere(alice.id, "  rouges ", 5)   # même nom (casse et espaces ignorés)


def test_deux_utilisateurs_peuvent_avoir_le_meme_nom_d_etagere(cave, alice, bob, etagere):
    autre = cave.creer_etagere(bob.id, "Rouges", 5)    # autre cave : autorisé
    assert autre.nom == "Rouges"


def test_capacite_non_reductible_sous_occupation(cave, alice, etagere, vin):  # R4
    cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 4, 10)
    with pytest.raises(RegleMetier):
        cave.modifier_etagere(alice.id, etagere.id, "Rouges", 3)
    cave.modifier_etagere(alice.id, etagere.id, "Rouges", 4)   # égal à l'occupation : OK


def test_suppression_etagere_non_vide_refusee(cave, alice, etagere, vin):  # R5
    cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 1, 10)
    with pytest.raises(RegleMetier) as erreur:
        cave.supprimer_etagere(alice.id, etagere.id)
    assert "contient" in str(erreur.value)             # message explicite
    assert len(cave.etageres_de(alice.id)) == 1        # l'étagère existe toujours


def test_suppression_etagere_vide_acceptee(cave, alice, etagere):
    cave.supprimer_etagere(alice.id, etagere.id)
    assert cave.etageres_de(alice.id) == []


# ---------------------------------------------------------------- ajout
def test_ajout_de_5_bouteilles_identiques_une_seule_reference(cave, catalogue, alice, etagere, vin):
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 5, 25)
    assert len(ids) == 5                                              # 5 exemplaires
    assert occupation(cave, alice, etagere) == 5
    assert len(catalogue.rechercher_vins()) == 1                      # 1 seule référence


def test_depassement_de_capacite_refuse_sans_ajout_partiel(cave, alice, etagere, vin):  # R3, R7
    cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 5, 10)      # étagère à 5/10
    with pytest.raises(RegleMetier) as erreur:
        cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 6, 10)  # 5 + 6 > 10
    assert "Capacité dépassée" in str(erreur.value)
    assert occupation(cave, alice, etagere) == 5                      # rien n'a été ajouté


def test_ajout_exactement_a_la_capacite_accepte(cave, alice, etagere, vin):
    cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 10, 10)
    assert occupation(cave, alice, etagere) == 10


# ---------------------------------------------------------------- retrait
def test_retrait_d_un_exemplaire_parmi_cinq(cave, catalogue, alice, etagere, vin):   # R6
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 5, 10)
    cave.retirer_bouteille(alice.id, ids[0])
    assert occupation(cave, alice, etagere) == 4                      # 4 bouteilles restent
    assert len(catalogue.rechercher_vins()) == 1                      # le vin reste au catalogue


# ---------------------------------------------------------------- déplacement
def test_deplacement_met_a_jour_les_deux_etageres(cave, alice, etagere, vin):
    autre = cave.creer_etagere(alice.id, "Blancs", 3)
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 2, 10)
    cave.deplacer_bouteille(alice.id, ids[0], autre.id)
    assert occupation(cave, alice, etagere) == 1
    assert occupation(cave, alice, autre) == 1


def test_deplacement_vers_etagere_pleine_refuse(cave, alice, etagere, vin):   # R7
    petite = cave.creer_etagere(alice.id, "Petite", 1)
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 2, 10)
    cave.deplacer_bouteille(alice.id, ids[0], petite.id)              # petite : 1/1
    with pytest.raises(RegleMetier):
        cave.deplacer_bouteille(alice.id, ids[1], petite.id)
    assert occupation(cave, alice, etagere) == 1                      # ids[1] n'a pas bougé
    assert occupation(cave, alice, petite) == 1


# ---------------------------------------------------------------- archivage
def test_archivage_d_un_exemplaire_parmi_cinq(cave, catalogue, alice, etagere, vin):  # R8
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 5, 10)
    cave.archiver_bouteille(alice.id, ids[0], 16, "Très bon")
    assert occupation(cave, alice, etagere) == 4                      # 4 en stock
    historique = catalogue.historique(alice.id)
    assert len(historique) == 1                                       # 1 dans l'historique
    assert historique[0]["note"] == 16
    assert historique[0]["date_sortie"] is not None


def test_bouteille_archivee_ne_peut_etre_ni_retiree_ni_rearchivee(cave, alice, etagere, vin):
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 1, 10)
    cave.archiver_bouteille(alice.id, ids[0], 12)
    with pytest.raises(RegleMetier):
        cave.archiver_bouteille(alice.id, ids[0], 15)
    with pytest.raises(RegleMetier):
        cave.retirer_bouteille(alice.id, ids[0])
    with pytest.raises(RegleMetier):
        cave.deplacer_bouteille(alice.id, ids[0], etagere.id)


def test_archivage_sans_note_refuse_et_rien_n_est_modifie(cave, alice, etagere, vin):
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 1, 10)
    with pytest.raises(DonneesInvalides):
        cave.archiver_bouteille(alice.id, ids[0], None)
    assert occupation(cave, alice, etagere) == 1                      # toujours en stock


# ---------------------------------------------------------------- moyenne
def test_moyenne_communautaire_16_12_17(cave, catalogue, alice, bob, etagere, vin):
    """Scénario du sujet : 16, 12 et 17 donnent 15/20 (R9, R10)."""
    ids_alice = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 2, 10)
    etagere_bob = cave.creer_etagere(bob.id, "Cave", 5)
    ids_bob = cave.ajouter_bouteilles(bob.id, etagere_bob.id, vin.id, 1, 10)

    cave.archiver_bouteille(alice.id, ids_alice[0], 16)
    cave.archiver_bouteille(alice.id, ids_alice[1], 12)    # même utilisateur, même poids (R10)
    cave.archiver_bouteille(bob.id, ids_bob[0], 17)

    fiche = catalogue.fiche_vin(vin.id, alice.id)
    assert fiche["vin"].note_moyenne == 15
    assert fiche["nb_evaluations"] == 3


def test_vin_sans_evaluation_a_une_moyenne_absente_et_non_zero(catalogue, alice, vin):
    fiche = catalogue.fiche_vin(vin.id, alice.id)
    assert fiche["vin"].note_moyenne is None        # le template affichera "Non évalué"


def test_modification_d_une_note_repercutee_dans_la_moyenne(cave, catalogue, alice, etagere, vin):
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 2, 10)
    cave.archiver_bouteille(alice.id, ids[0], 10)
    evaluation = cave.archiver_bouteille(alice.id, ids[1], 12)
    assert catalogue.fiche_vin(vin.id, alice.id)["vin"].note_moyenne == 11
    cave.modifier_evaluation(alice.id, evaluation.id, 20)             # R12 : sa propre note
    assert catalogue.fiche_vin(vin.id, alice.id)["vin"].note_moyenne == 15


# ---------------------------------------------------------------- modifier un exemplaire
def test_modifier_le_prix_d_un_seul_exemplaire(cave, catalogue, alice, etagere, vin):
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 2, 10)
    cave.modifier_prix_bouteille(alice.id, ids[0], "15,50")
    prix = sorted(b["prix_achat"] for b in catalogue.stock_de(alice.id))
    assert prix == [10, 15.5]                       # l'autre exemplaire ne change pas


def test_bouteille_archivee_non_modifiable(cave, alice, etagere, vin):
    ids = cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 1, 10)
    cave.archiver_bouteille(alice.id, ids[0], 12)
    with pytest.raises(RegleMetier):
        cave.modifier_prix_bouteille(alice.id, ids[0], 20)
