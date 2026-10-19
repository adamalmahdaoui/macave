"""Tests de l'architecture : chaque couche reste dans son rôle.

Ces tests protègent la règle demandée par le sujet : distinguer la logique
métier de la couche de persistance.
"""
import re
from pathlib import Path

import pytest

from models import ErreurMetier
from persistance import (ContrainteViolee, UtilisateurDAO, EtagereDAO, VinDAO,
                         BouteilleDAO, EvaluationDAO)

RACINE = Path(__file__).resolve().parent.parent
MOTS_SQL = re.compile(r"\b(SELECT|INSERT|UPDATE|DELETE|execute)\b")


@pytest.mark.parametrize("fichier", ["models.py", "services.py", "app.py"])
def test_aucun_sql_hors_de_la_couche_persistance(fichier):
    """Le SQL n'existe que dans persistance.py (requêtes), schema.sql (tables) et db.py."""
    texte = (RACINE / fichier).read_text(encoding="utf-8")
    assert MOTS_SQL.search(texte) is None, f"du SQL a été trouvé dans {fichier}"


def test_la_persistance_ne_contient_pas_de_regle_de_gestion():
    """persistance.py ne décide rien : il ne lève aucune erreur de règle métier."""
    texte = (RACINE / "persistance.py").read_text(encoding="utf-8")
    assert "RegleMetier" not in texte
    assert "AccesInterdit" not in texte


def test_contrainte_violee_n_est_pas_une_erreur_metier():
    """Erreur technique de la persistance, traduite par les services."""
    assert not issubclass(ContrainteViolee, ErreurMetier)


# ---------------------------------------------------------------- les DAO seuls
def test_dao_renvoie_des_objets_du_modele(conn, alice, etagere, vin, cave):
    """Une ligne de la table devient un objet avec ses méthodes (pas une simple ligne)."""
    cave.ajouter_bouteilles(alice.id, etagere.id, vin.id, 3, 10)
    objet = EtagereDAO(conn).trouver_de_utilisateur(alice.id, etagere.id)
    assert objet.occupation == 3             # calculée par le DAO, absente de la table
    assert objet.places_libres() == 7        # méthode de la classe Etagere
    assert objet.peut_accueillir(7) is True


def test_dao_ne_renvoie_rien_pour_un_autre_utilisateur(conn, alice, bob, etagere):
    """Le filtre sur le propriétaire est fait dans la requête (R1)."""
    assert EtagereDAO(conn).trouver_de_utilisateur(bob.id, etagere.id) is None
    assert EtagereDAO(conn).trouver_de_utilisateur(alice.id, etagere.id) is not None


def test_dao_traduit_les_violations_de_contrainte(conn, alice):
    """Deux utilisateurs de même identifiant : la base refuse, le DAO traduit."""
    dao = UtilisateurDAO(conn)
    dao.creer("zoe", "zoe@example.fr", "hash")
    with pytest.raises(ContrainteViolee):
        dao.creer("ZOE", "autre@example.fr", "hash")   # identifiant unique sans casse


def test_dao_vin_recherche_et_absence(conn, vin):
    dao = VinDAO(conn)
    assert dao.existe(vin.id) is True
    assert dao.existe(9999) is False
    assert dao.trouver_avec_note(9999) is None
    assert len(dao.rechercher(None, None, "nom", "asc")) == 1


def test_dao_bouteille_et_evaluation_inconnues(conn, alice):
    assert BouteilleDAO(conn).trouver_de_utilisateur(alice.id, 12345) is None
    assert EvaluationDAO(conn).trouver_de_utilisateur(alice.id, 12345) is None
