"""conftest.py : fixtures partagées par tous les tests.

Une "fixture" est une fonction que pytest appelle pour préparer un décor.
Un test la demande simplement en l'écrivant comme paramètre.
Chaque test reçoit un décor NEUF : les tests ne s'influencent pas entre eux.
"""
import sys
from pathlib import Path

import pytest

# Permet d'écrire "from services import ..." depuis le dossier tests/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from persistance import BaseDeDonnees            # noqa: E402
from services import CompteService, CaveService, CatalogueService  # noqa: E402


@pytest.fixture
def bd():
    """Base SQLite temporaire en mémoire, avec les tables créées."""
    base = BaseDeDonnees(":memory:")
    yield base               # le test s'exécute ici
    base.fermer()            # nettoyage après le test


@pytest.fixture
def comptes(bd):
    return CompteService(bd)


@pytest.fixture
def cave(bd):
    return CaveService(bd)


@pytest.fixture
def catalogue(bd):
    return CatalogueService(bd)


@pytest.fixture
def alice(comptes):
    return comptes.creer_compte("alice", "alice@example.fr", "motdepasse1")


@pytest.fixture
def bob(comptes):
    return comptes.creer_compte("bob", "bob@example.fr", "motdepasse2")


@pytest.fixture
def vin(catalogue):
    """Une référence de vin du catalogue."""
    return catalogue.creer_ou_trouver_vin(
        "Château Montelena", "Cabernet Sauvignon", "rouge", 1967, "Californie")


@pytest.fixture
def etagere(cave, alice):
    """Étagère d'Alice, capacité 10."""
    return cave.creer_etagere(alice.id, "Rouges", 10)
