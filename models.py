"""models.py : couche METIER. Les 6 classes du diagramme de classes et leurs règles.

Ici, aucune requête SQL et aucune route Flask.
Les règles sont donc testables seules, sans base de données et sans HTTP.

@dataclass (module standard de Python) écrit pour nous le constructeur __init__ :
    Etagere(id=1, cave_id=1, nom="Rouges", capacite=10)
"""
import math
import unicodedata
from dataclasses import dataclass, field
from typing import List, Optional

from werkzeug.security import check_password_hash

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------
TYPES_VIN = ("rouge", "blanc", "rose", "effervescent")
STATUT_EN_STOCK = "en_stock"
STATUT_ARCHIVEE = "archivee"


# ---------------------------------------------------------------------------
# Erreurs métier
# Une classe par famille d'erreur : la couche web les attrape et affiche
# le message à l'utilisateur (message explicite, comme demandé par le sujet).
# ---------------------------------------------------------------------------
class ErreurMetier(Exception):
    """Classe mère de toutes nos erreurs."""


class DonneesInvalides(ErreurMetier):
    """Une valeur saisie est incorrecte (ex : quantité négative)."""


class AccesInterdit(ErreurMetier):
    """L'objet n'existe pas OU n'appartient pas à l'utilisateur (règle R1)."""


class RegleMetier(ErreurMetier):
    """Une règle de gestion est violée (ex : capacité dépassée)."""


# ---------------------------------------------------------------------------
# Fonctions de validation (utilisées par les classes et par les services)
# ---------------------------------------------------------------------------
def _en_entier(valeur, message):
    """Convertit une valeur en entier, ou lève DonneesInvalides.

    Accepte un int ou une chaîne de chiffres ("5"). Refuse "5.5", "-3",
    "abc", les booléens et les décimaux : on veut des ENTIERS uniquement.
    """
    if isinstance(valeur, bool):  # bool est un sous-type de int en Python !
        raise DonneesInvalides(message)
    if isinstance(valeur, int):
        return valeur
    if isinstance(valeur, str):
        texte = valeur.strip()
        if texte.isascii() and texte.isdigit():
            return int(texte)
    raise DonneesInvalides(message)


def valider_entier_positif(valeur, libelle):
    """Capacité, quantité : entier strictement positif (> 0)."""
    message = f"{libelle} doit être un entier strictement positif."
    nombre = _en_entier(valeur, message)
    if nombre <= 0:
        raise DonneesInvalides(message)
    return nombre


def valider_prix(valeur):
    """Prix d'achat : nombre >= 0, virgule ou point accepté ("12,50")."""
    message = "Le prix d'achat doit être un nombre positif ou nul."
    try:
        if isinstance(valeur, bool):
            raise ValueError
        prix = float(str(valeur).strip().replace(",", "."))
    except ValueError:
        raise DonneesInvalides(message) from None
    if not math.isfinite(prix) or prix < 0:
        raise DonneesInvalides(message)
    return round(prix, 2)


def valider_millesime(valeur):
    """Millésime facultatif : None si absent, sinon entier entre 1800 et 2100."""
    if valeur is None or (isinstance(valeur, str) and not valeur.strip()):
        return None
    annee = _en_entier(valeur, "Le millésime doit être une année (ex : 2015).")
    if not 1800 <= annee <= 2100:
        raise DonneesInvalides("Le millésime doit être compris entre 1800 et 2100.")
    return annee


def nettoyer_commentaire(texte):
    """Commentaire facultatif : None s'il est vide."""
    texte = (texte or "").strip()
    return texte or None


# ---------------------------------------------------------------------------
# Utilisateur
# ---------------------------------------------------------------------------
@dataclass
class Utilisateur:
    # @dataclass génère automatiquement __init__, __repr__, etc.
    id: int
    identifiant: str
    email: str
    mot_de_passe_hash: str

    def verifier_mot_de_passe(self, mot_de_passe: str) -> bool:
        """Compare le mot de passe saisi au hachage stocké (jamais en clair)."""
        return check_password_hash(self.mot_de_passe_hash, mot_de_passe)


# ---------------------------------------------------------------------------
# Etagere
# ---------------------------------------------------------------------------
@dataclass
class Etagere:
    id: int
    cave_id: int
    nom: str
    capacite: int
    # "occupation" est DERIVEE : elle n'est pas dans la table, le service la
    # calcule (nombre de bouteilles en stock) et la place ici.
    occupation: int = 0

    def places_libres(self) -> int:
        return self.capacite - self.occupation

    def taux_occupation(self) -> float:
        """Pourcentage de remplissage (la capacité est toujours > 0)."""
        return 100 * self.occupation / self.capacite

    def peut_accueillir(self, nombre: int) -> bool:
        """R3 et R7 : l'occupation ne doit jamais dépasser la capacité."""
        return self.occupation + nombre <= self.capacite

    def peut_reduire_a(self, nouvelle_capacite: int) -> bool:
        """R4 : on ne descend pas sous l'occupation actuelle."""
        return nouvelle_capacite >= self.occupation

    def est_vide(self) -> bool:
        """R5 : utile pour interdire la suppression d'une étagère non vide."""
        return self.occupation == 0


# ---------------------------------------------------------------------------
# Vin : une REFERENCE du catalogue (pas un exemplaire physique)
# ---------------------------------------------------------------------------
@dataclass
class Vin:
    id: Optional[int]            # None tant que le vin n'est pas enregistré
    domaine: str
    nom: str
    type: str
    millesime: Optional[int]
    region: str
    description: Optional[str]
    photo: Optional[str]
    cle_identite: str
    # Dérivée : moyenne des notes (None = "Non évalué"), remplie par le service
    note_moyenne: Optional[float] = None

    @staticmethod
    def nettoyer(texte: str) -> str:
        """Supprime les espaces en trop : '  Château   Margaux ' -> 'Château Margaux'."""
        return " ".join((texte or "").split())

    @staticmethod
    def normaliser(texte: str) -> str:
        """Forme 'neutre' d'un texte pour comparer sans se tromper.

        Etapes : 1) retirer les accents  2) retirer les espaces en trop
                 3) tout passer en minuscules
        """
        # NFD sépare la lettre de son accent : "é" devient "e" + accent
        decompose = unicodedata.normalize("NFD", texte or "")
        # On supprime les accents (catégorie Unicode "Mn")
        sans_accent = "".join(c for c in decompose if unicodedata.category(c) != "Mn")
        return Vin.nettoyer(sans_accent).casefold()

    @staticmethod
    def calculer_cle(domaine, nom, type_vin, millesime, region) -> str:
        """Clé d'identité (anti-doublon) : domaine, nom, type, millésime, région.

        Le prix et les commentaires n'y sont PAS (le sujet l'interdit).
        Un vin sans millésime reçoit le mot 'sans-millesime'.
        """
        parties = [
            Vin.normaliser(domaine),
            Vin.normaliser(nom),
            Vin.normaliser(type_vin),
            "sans-millesime" if millesime is None else str(millesime),
            Vin.normaliser(region),
        ]
        return "|".join(parties)


# ---------------------------------------------------------------------------
# Bouteille : un EXEMPLAIRE physique
# ---------------------------------------------------------------------------
@dataclass
class Bouteille:
    id: Optional[int]            # None tant que la bouteille n'est pas enregistrée
    vin_id: int
    cave_id: int
    etagere_id: Optional[int]
    prix_achat: float
    date_ajout: str
    statut: str
    date_sortie: Optional[str] = None

    def est_en_stock(self) -> bool:
        return self.statut == STATUT_EN_STOCK

    def verifier_en_stock(self, action: str) -> None:
        """R8 : une bouteille archivée ne peut plus être retirée, déplacée ou modifiée."""
        if not self.est_en_stock():
            raise RegleMetier(f"Une bouteille archivée ne peut pas être {action}.")

    def deplacer_vers(self, destination: "Etagere") -> None:
        """R7 : le déplacement respecte la capacité de l'étagère de destination."""
        self.verifier_en_stock("déplacée")
        if destination.id == self.etagere_id:
            raise RegleMetier("La bouteille est déjà sur cette étagère.")
        if not destination.peut_accueillir(1):
            raise RegleMetier(f"L'étagère « {destination.nom} » est pleine "
                              f"({destination.occupation}/{destination.capacite}).")
        self.etagere_id = destination.id

    def changer_prix(self, prix) -> None:
        """Seule information modifiable d'un exemplaire : son prix d'achat.
        Une bouteille archivée fait partie de l'historique : on n'y touche plus."""
        self.verifier_en_stock("modifiée")
        self.prix_achat = valider_prix(prix)

    def marquer_archivee(self, date_sortie: str) -> None:
        """R8 : une bouteille déjà archivée ne peut pas l'être une seconde fois."""
        self.verifier_en_stock("archivée une seconde fois")
        self.statut = STATUT_ARCHIVEE
        self.etagere_id = None  # une bouteille archivée n'occupe plus de place
        self.date_sortie = date_sortie


# ---------------------------------------------------------------------------
# Evaluation : note + commentaire liés à UNE bouteille archivée
# ---------------------------------------------------------------------------
@dataclass
class Evaluation:
    id: Optional[int]
    bouteille_id: int
    note: int
    commentaire: Optional[str] = None

    @staticmethod
    def valider_note(valeur) -> int:
        """Note obligatoire, entière, de 0 à 20."""
        message = "La note est obligatoire : un entier compris entre 0 et 20."
        note = _en_entier(valeur, message)
        if not 0 <= note <= 20:
            raise DonneesInvalides(message)
        return note

    def modifier(self, note, commentaire) -> None:
        """R12 : le service vérifie AVANT que l'évaluation est à l'utilisateur."""
        self.note = Evaluation.valider_note(note)
        self.commentaire = nettoyer_commentaire(commentaire)


# ---------------------------------------------------------------------------
# Cave : calculs globaux (tableau de bord). Les données sont chargées par le
# service, la classe ne fait que CALCULER (donc testable sans base).
# ---------------------------------------------------------------------------
@dataclass
class Cave:
    id: int
    utilisateur_id: int
    etageres: List[Etagere] = field(default_factory=list)
    bouteilles_en_stock: List[Bouteille] = field(default_factory=list)

    def capacite_totale(self) -> int:
        return sum(e.capacite for e in self.etageres)

    def nombre_bouteilles(self) -> int:
        return len(self.bouteilles_en_stock)

    def nombre_references(self) -> int:
        # Un "set" supprime les doublons : 5 bouteilles du même vin = 1 référence
        return len({b.vin_id for b in self.bouteilles_en_stock})

    def valeur_stock(self) -> float:
        """Somme des prix d'achat des bouteilles en stock."""
        return round(sum(b.prix_achat for b in self.bouteilles_en_stock), 2)

    def occupation_globale(self) -> Optional[float]:
        """Bouteilles / somme des capacités. None si aucune étagère
        (le sujet interdit la division par zéro : l'interface affichera un état explicite)."""
        capacite = self.capacite_totale()
        if capacite == 0:
            return None
        return self.nombre_bouteilles() / capacite
