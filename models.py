"""models.py : couche METIER. Les 6 classes du diagramme de classes et leurs règles.

Ici, aucune requête SQL et aucune route Flask.
Les règles sont donc testables seules, sans base de données et sans HTTP.

@dataclass (module standard de Python) écrit pour nous le constructeur __init__ :
    Etagere(id=1, cave_id=1, nom="Rouges", capacite=10)
"""
import math            # math.isfinite : refuser les prix "infini" ou "nan"
import unicodedata     # pour enlever les accents (é -> e)
from dataclasses import dataclass, field
from typing import List, Optional   # Optional[int] = un entier OU None (valeur absente)

from werkzeug.security import check_password_hash   # comparer un mot de passe à son hachage

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------
# Écrites une seule fois ici, puis utilisées partout (pages, services, base).
TYPES_VIN = ("rouge", "blanc", "rose", "effervescent")
STATUT_EN_STOCK = "en_stock"      # la bouteille est sur une étagère
STATUT_ARCHIVEE = "archivee"      # la bouteille a été bue : elle est dans l'historique


# ---------------------------------------------------------------------------
# Erreurs métier
# Une classe par famille d'erreur : la couche web les attrape et affiche
# le message à l'utilisateur (message explicite, comme demandé par le sujet).
# ---------------------------------------------------------------------------
class ErreurMetier(Exception):
    """Classe mère de toutes nos erreurs."""


# Les trois classes ci-dessous HÉRITENT de ErreurMetier : ce sont des sortes d'ErreurMetier.
class DonneesInvalides(ErreurMetier):
    """Une valeur saisie est incorrecte (ex : quantité négative)."""


class AccesInterdit(ErreurMetier):
    """L'objet n'existe pas OU n'appartient pas à l'utilisateur (règle R1)."""


class RegleMetier(ErreurMetier):
    """Une règle de gestion est violée (ex : capacité dépassée)."""


# ---------------------------------------------------------------------------
# Fonctions de validation (utilisées par les classes et par les services)
# Elles reçoivent ce que l'utilisateur a tapé (souvent du texte) et renvoient
# une valeur propre, ou lèvent DonneesInvalides avec un message clair.
# ---------------------------------------------------------------------------
def _en_entier(valeur, message):
    """Convertit une valeur en entier, ou lève DonneesInvalides.

    Accepte un int ou une chaîne de chiffres ("5"). Refuse "5.5", "-3",
    "abc", les booléens et les décimaux : on veut des ENTIERS uniquement.
    """
    if isinstance(valeur, bool):  # bool est un sous-type de int en Python !
        raise DonneesInvalides(message)
    if isinstance(valeur, int):   # déjà un entier : on le garde tel quel
        return valeur
    if isinstance(valeur, str):   # du texte venant d'un formulaire
        texte = valeur.strip()    # on enlève les espaces autour
        if texte.isascii() and texte.isdigit():   # uniquement des chiffres 0 à 9
            return int(texte)
    raise DonneesInvalides(message)   # tout le reste est refusé


def valider_entier_positif(valeur, libelle):
    """Capacité, quantité : entier strictement positif (> 0)."""
    message = f"{libelle} doit être un entier strictement positif."
    nombre = _en_entier(valeur, message)
    if nombre <= 0:               # 0 est refusé aussi
        raise DonneesInvalides(message)
    return nombre


def valider_prix(valeur):
    """Prix d'achat : nombre >= 0, virgule ou point accepté ("12,50")."""
    message = "Le prix d'achat doit être un nombre positif ou nul."
    try:
        if isinstance(valeur, bool):
            raise ValueError
        # "12,50" devient "12.50", puis le nombre 12.5
        prix = float(str(valeur).strip().replace(",", "."))
    except ValueError:            # "abc" ne peut pas devenir un nombre
        raise DonneesInvalides(message) from None
    if not math.isfinite(prix) or prix < 0:
        raise DonneesInvalides(message)
    return round(prix, 2)         # deux chiffres après la virgule, comme des euros


def valider_millesime(valeur):
    """Millésime facultatif : None si absent, sinon entier entre 1800 et 2100."""
    if valeur is None or (isinstance(valeur, str) and not valeur.strip()):
        return None               # champ vide = vin sans millésime (autorisé)
    annee = _en_entier(valeur, "Le millésime doit être une année (ex : 2015).")
    if not 1800 <= annee <= 2100:
        raise DonneesInvalides("Le millésime doit être compris entre 1800 et 2100.")
    return annee


def nettoyer_commentaire(texte):
    """Commentaire facultatif : None s'il est vide."""
    texte = (texte or "").strip()   # (texte or "") : si texte vaut None, on prend ""
    return texte or None            # un texte vide devient None


# ---------------------------------------------------------------------------
# Utilisateur
# ---------------------------------------------------------------------------
@dataclass
class Utilisateur:
    # @dataclass génère automatiquement __init__, __repr__, etc.
    id: int
    identifiant: str
    email: str
    mot_de_passe_hash: str        # le HACHAGE, jamais le mot de passe lui-même

    def verifier_mot_de_passe(self, mot_de_passe: str) -> bool:
        """Compare le mot de passe saisi au hachage stocké (jamais en clair)."""
        # check_password_hash hache le mot de passe tapé et compare les deux hachages
        return check_password_hash(self.mot_de_passe_hash, mot_de_passe)


# ---------------------------------------------------------------------------
# Etagere
# ---------------------------------------------------------------------------
@dataclass
class Etagere:
    id: int
    cave_id: int                  # la cave à laquelle appartient l'étagère
    nom: str
    capacite: int                 # nombre maximum de bouteilles
    # "occupation" est DERIVEE : elle n'est pas dans la table, le service la
    # calcule (nombre de bouteilles en stock) et la place ici.
    occupation: int = 0

    def places_libres(self) -> int:
        # self = cette étagère-ci ; ex : 10 - 5 = 5 places libres
        return self.capacite - self.occupation

    def taux_occupation(self) -> float:
        """Pourcentage de remplissage (la capacité est toujours > 0)."""
        return 100 * self.occupation / self.capacite

    def peut_accueillir(self, nombre: int) -> bool:
        """R3 et R7 : l'occupation ne doit jamais dépasser la capacité."""
        # ex : 5 bouteilles + 6 nouvelles = 11 > 10 -> False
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
    type: str                    # un des TYPES_VIN
    millesime: Optional[int]     # None = vin sans millésime
    region: str
    description: Optional[str]
    photo: Optional[str]         # chemin de la photo de l'étiquette, ou None
    cle_identite: str            # clé anti-doublon (voir calculer_cle)
    # Dérivée : moyenne des notes (None = "Non évalué"), remplie par le service
    note_moyenne: Optional[float] = None

    # @staticmethod : méthode rangée dans la classe mais sans "self".
    # On l'appelle sur la classe : Vin.nettoyer("...")
    @staticmethod
    def nettoyer(texte: str) -> str:
        """Supprime les espaces en trop : '  Château   Margaux ' -> 'Château Margaux'."""
        # split() coupe aux espaces, " ".join(...) recolle avec un seul espace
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
        # casefold() = mettre en minuscules (version plus complète que lower())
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
        # ex : "chateau montelena|cabernet sauvignon|rouge|1967|californie"
        return "|".join(parties)


# ---------------------------------------------------------------------------
# Bouteille : un EXEMPLAIRE physique
# ---------------------------------------------------------------------------
@dataclass
class Bouteille:
    id: Optional[int]            # None tant que la bouteille n'est pas enregistrée
    vin_id: int                  # quel vin (la référence du catalogue)
    cave_id: int                 # à qui elle appartient
    etagere_id: Optional[int]    # où elle est rangée (None si archivée)
    prix_achat: float            # prix propre à CET exemplaire
    date_ajout: str
    statut: str                  # STATUT_EN_STOCK ou STATUT_ARCHIVEE
    date_sortie: Optional[str] = None   # rempli quand on l'archive

    def est_en_stock(self) -> bool:
        return self.statut == STATUT_EN_STOCK

    def verifier_en_stock(self, action: str) -> None:
        """R8 : une bouteille archivée ne peut plus être retirée, déplacée ou modifiée."""
        # action sert juste à écrire le bon message ("retirée", "déplacée"...)
        if not self.est_en_stock():
            raise RegleMetier(f"Une bouteille archivée ne peut pas être {action}.")

    def deplacer_vers(self, destination: "Etagere") -> None:
        """R7 : le déplacement respecte la capacité de l'étagère de destination."""
        self.verifier_en_stock("déplacée")              # 1) elle doit être en stock
        if destination.id == self.etagere_id:           # 2) pas vers la même étagère
            raise RegleMetier("La bouteille est déjà sur cette étagère.")
        if not destination.peut_accueillir(1):          # 3) il faut une place libre
            raise RegleMetier(f"L'étagère « {destination.nom} » est pleine "
                              f"({destination.occupation}/{destination.capacite}).")
        # Tout est bon : on change l'étagère de l'objet (la base l'enregistrera ensuite)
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
        # Seul l'objet en mémoire a changé : le service demandera à la base de l'enregistrer


# ---------------------------------------------------------------------------
# Evaluation : note + commentaire liés à UNE bouteille archivée
# ---------------------------------------------------------------------------
@dataclass
class Evaluation:
    id: Optional[int]
    bouteille_id: int            # la bouteille dégustée (elle mène au vin et à l'auteur)
    note: int                    # de 0 à 20
    commentaire: Optional[str] = None

    @staticmethod
    def valider_note(valeur) -> int:
        """Note obligatoire, entière, de 0 à 20."""
        message = "La note est obligatoire : un entier compris entre 0 et 20."
        note = _en_entier(valeur, message)     # refuse 12.5, "abc", vide...
        if not 0 <= note <= 20:                # refuse -1 et 21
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
    # field(default_factory=list) : une liste vide NEUVE pour chaque objet Cave
    etageres: List[Etagere] = field(default_factory=list)
    bouteilles_en_stock: List[Bouteille] = field(default_factory=list)

    def capacite_totale(self) -> int:
        # somme des capacités de toutes les étagères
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
        if capacite == 0:           # aucune étagère : on ne divise pas par 0
            return None
        return self.nombre_bouteilles() / capacite   # ex : 6 / 16 = 0.375
