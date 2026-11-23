"""services.py : couche METIER (suite). Les services réalisent les actions complètes.

Chaque méthode suit toujours les mêmes étapes :
    1. valider les valeurs saisies ;
    2. charger les objets depuis la base (persistance.py) ;
    3. appliquer la règle avec une méthode de l'objet (models.py) ;
    4. enregistrer le résultat.

"with self.bd.conn:" ouvre une TRANSACTION (fonctionnement standard de sqlite3) :
    - si le bloc se termine normalement, tout est enregistré (COMMIT) ;
    - si une erreur est levée dans le bloc, rien n'est enregistré (ROLLBACK).
C'est ce qui garantit "aucune modification partielle" demandé par le sujet.

Ce fichier ne contient AUCUN SQL et n'utilise pas Flask : tout est testable avec pytest.

Règle R1 : chaque méthode reçoit utilisateur_id et ne charge que les objets de
cet utilisateur. Sinon : AccesInterdit (la page web affichera une erreur 404).
"""
from datetime import date

from werkzeug.security import generate_password_hash

from models import (
    TYPES_VIN, STATUT_EN_STOCK,
    AccesInterdit, DonneesInvalides, RegleMetier,
    Utilisateur, Etagere, Vin, Bouteille, Evaluation, Cave,
    valider_entier_positif, valider_prix, valider_millesime, nettoyer_commentaire,
)


def aujourdhui():
    """Date du jour au format texte : '2026-11-23'."""
    return date.today().isoformat()


# ===========================================================================
# COMPTES : inscription, connexion, profil
# ===========================================================================
class CompteService:
    def __init__(self, bd):
        self.bd = bd                 # objet BaseDeDonnees (persistance.py)

    @staticmethod
    def valider_email(email):
        email = (email or "").strip().lower()
        if "@" not in email or email.startswith("@") or email.endswith("@"):
            raise DonneesInvalides("Adresse électronique invalide.")
        return email

    @staticmethod
    def valider_mot_de_passe(mot_de_passe):
        if len(mot_de_passe or "") < 8:
            raise DonneesInvalides("Le mot de passe doit contenir au moins 8 caractères.")
        return mot_de_passe

    def creer_compte(self, identifiant, email, mot_de_passe):
        identifiant = (identifiant or "").strip()
        if not identifiant:
            raise DonneesInvalides("L'identifiant est obligatoire.")
        email = self.valider_email(email)
        self.valider_mot_de_passe(mot_de_passe)
        # On enregistre le HACHAGE du mot de passe, jamais le mot de passe en clair
        hachage = generate_password_hash(mot_de_passe)
        with self.bd.conn:   # l'utilisateur et sa cave sont créés ensemble, ou pas du tout
            utilisateur_id = self.bd.creer_utilisateur(identifiant, email, hachage)
        return Utilisateur(utilisateur_id, identifiant, email, hachage)

    def authentifier(self, identifiant, mot_de_passe):
        utilisateur = self.bd.trouver_utilisateur_par_identifiant((identifiant or "").strip())
        # Même message dans les deux cas : on ne dit pas si l'identifiant existe
        if utilisateur is None or not utilisateur.verifier_mot_de_passe(mot_de_passe or ""):
            raise DonneesInvalides("Identifiant ou mot de passe incorrect.")
        return utilisateur

    def obtenir(self, utilisateur_id):
        utilisateur = self.bd.trouver_utilisateur(utilisateur_id)
        if utilisateur is None:
            raise AccesInterdit("Utilisateur introuvable.")
        return utilisateur

    def modifier_profil(self, utilisateur_id, email, nouveau_mot_de_passe=None):
        email = self.valider_email(email)
        if nouveau_mot_de_passe:
            self.valider_mot_de_passe(nouveau_mot_de_passe)
        with self.bd.conn:
            self.bd.modifier_email(utilisateur_id, email)
            if nouveau_mot_de_passe:
                self.bd.modifier_mot_de_passe(utilisateur_id,
                                              generate_password_hash(nouveau_mot_de_passe))


# ===========================================================================
# CAVE : étagères, bouteilles et évaluations de l'utilisateur
# ===========================================================================
class CaveService:
    def __init__(self, bd):
        self.bd = bd

    # ---------- chargement avec contrôle d'accès (R1) ----------
    def charger_etagere(self, utilisateur_id, etagere_id):
        etagere = self.bd.trouver_etagere(utilisateur_id, etagere_id)
        if etagere is None:   # n'existe pas OU appartient à quelqu'un d'autre
            raise AccesInterdit("Étagère introuvable.")
        return etagere

    def charger_bouteille(self, utilisateur_id, bouteille_id):
        bouteille = self.bd.trouver_bouteille(utilisateur_id, bouteille_id)
        if bouteille is None:
            raise AccesInterdit("Bouteille introuvable.")
        return bouteille

    # ---------- étagères ----------
    def creer_etagere(self, utilisateur_id, nom, capacite):
        nom = Vin.nettoyer(nom)
        if not nom:
            raise DonneesInvalides("Le nom de l'étagère est obligatoire.")
        capacite = valider_entier_positif(capacite, "La capacité")
        cave_id = self.bd.cave_de(utilisateur_id)
        with self.bd.conn:
            etagere_id = self.bd.creer_etagere(cave_id, nom, capacite)   # R2 vérifiée par la base
        return Etagere(etagere_id, cave_id, nom, capacite, occupation=0)

    def modifier_etagere(self, utilisateur_id, etagere_id, nom, capacite):
        nom = Vin.nettoyer(nom)
        if not nom:
            raise DonneesInvalides("Le nom de l'étagère est obligatoire.")
        capacite = valider_entier_positif(capacite, "La capacité")
        with self.bd.conn:
            etagere = self.charger_etagere(utilisateur_id, etagere_id)
            if not etagere.peut_reduire_a(capacite):   # R4
                raise RegleMetier(f"Impossible de réduire la capacité à {capacite} : "
                                  f"l'étagère contient déjà {etagere.occupation} bouteille(s).")
            self.bd.modifier_etagere(etagere_id, nom, capacite)

    def supprimer_etagere(self, utilisateur_id, etagere_id):
        with self.bd.conn:
            etagere = self.charger_etagere(utilisateur_id, etagere_id)
            if not etagere.est_vide():   # R5
                raise RegleMetier(f"L'étagère « {etagere.nom} » contient {etagere.occupation} "
                                  "bouteille(s) : déplacez-les ou retirez-les avant de la supprimer.")
            self.bd.supprimer_etagere(etagere_id)

    def etageres_de(self, utilisateur_id):
        return self.bd.etageres_de(utilisateur_id)

    def contenu_etagere(self, utilisateur_id, etagere_id):
        """Retourne (l'étagère, la liste de ses bouteilles en stock)."""
        etagere = self.charger_etagere(utilisateur_id, etagere_id)
        return etagere, self.bd.contenu_etagere(etagere_id)

    # ---------- bouteilles ----------
    def ajouter_bouteilles(self, utilisateur_id, etagere_id, vin_id, quantite, prix_achat):
        """Ajoute N exemplaires identiques d'un vin. Tout ou rien (R3, R7)."""
        quantite = valider_entier_positif(quantite, "La quantité")
        prix_achat = valider_prix(prix_achat)
        with self.bd.conn:
            etagere = self.charger_etagere(utilisateur_id, etagere_id)
            if not self.bd.vin_existe(vin_id):
                raise DonneesInvalides("Ce vin n'existe pas dans le catalogue.")
            if not etagere.peut_accueillir(quantite):
                raise RegleMetier(f"Capacité dépassée : l'étagère « {etagere.nom} » a "
                                  f"{etagere.places_libres()} place(s) libre(s) "
                                  f"pour {quantite} bouteille(s).")
            ids = []
            for _ in range(quantite):   # N bouteilles, toutes reliées au MEME vin
                bouteille = Bouteille(None, vin_id, etagere.cave_id, etagere.id,
                                      prix_achat, aujourdhui(), STATUT_EN_STOCK)
                ids.append(self.bd.creer_bouteille(bouteille))
        return ids

    def deplacer_bouteille(self, utilisateur_id, bouteille_id, etagere_destination_id):
        with self.bd.conn:
            bouteille = self.charger_bouteille(utilisateur_id, bouteille_id)
            destination = self.charger_etagere(utilisateur_id, etagere_destination_id)
            bouteille.deplacer_vers(destination)    # règle R7 dans la classe Bouteille
            self.bd.enregistrer_bouteille(bouteille)

    def modifier_prix_bouteille(self, utilisateur_id, bouteille_id, prix_achat):
        """Change le prix d'UN exemplaire (les autres ne changent pas)."""
        with self.bd.conn:
            bouteille = self.charger_bouteille(utilisateur_id, bouteille_id)
            bouteille.changer_prix(prix_achat)
            self.bd.enregistrer_bouteille(bouteille)
        return bouteille

    def retirer_bouteille(self, utilisateur_id, bouteille_id):
        """Retrait définitif : la bouteille disparaît, le vin reste au catalogue (R6)."""
        with self.bd.conn:
            bouteille = self.charger_bouteille(utilisateur_id, bouteille_id)
            bouteille.verifier_en_stock("retirée")   # R8
            self.bd.supprimer_bouteille(bouteille_id)

    def archiver_bouteille(self, utilisateur_id, bouteille_id, note, commentaire=None):
        """Dégustation : la bouteille sort du stock ET l'évaluation est créée (R8, R11)."""
        evaluation = Evaluation(None, bouteille_id, Evaluation.valider_note(note),
                                nettoyer_commentaire(commentaire))
        with self.bd.conn:   # les deux écritures réussissent ensemble, ou aucune
            bouteille = self.charger_bouteille(utilisateur_id, bouteille_id)
            bouteille.marquer_archivee(aujourdhui())
            self.bd.enregistrer_bouteille(bouteille)
            self.bd.creer_evaluation(evaluation)
        return evaluation

    def modifier_evaluation(self, utilisateur_id, evaluation_id, note, commentaire=None):
        """R12 : on ne modifie que ses propres évaluations."""
        with self.bd.conn:
            evaluation = self.bd.trouver_evaluation(utilisateur_id, evaluation_id)
            if evaluation is None:
                raise AccesInterdit("Évaluation introuvable ou non modifiable.")
            evaluation.modifier(note, commentaire)
            self.bd.enregistrer_evaluation(evaluation)
        return evaluation


# ===========================================================================
# CATALOGUE et CONSULTATION : vins, recherche, stock, historique, tableau de bord
# ===========================================================================
class CatalogueService:
    def __init__(self, bd):
        self.bd = bd

    def creer_ou_trouver_vin(self, domaine, nom, type_vin, millesime, region,
                             description=None, photo=None):
        """Renvoie la référence si elle existe déjà, sinon la crée (pas de doublon)."""
        domaine, nom, region = Vin.nettoyer(domaine), Vin.nettoyer(nom), Vin.nettoyer(region)
        if not domaine or not nom or not region:
            raise DonneesInvalides("Le domaine, le nom (ou cuvée) et la région sont obligatoires.")
        type_vin = Vin.normaliser(type_vin)          # "Rosé" devient "rose"
        if type_vin not in TYPES_VIN:
            raise DonneesInvalides("Type invalide : rouge, blanc, rosé ou effervescent.")
        millesime = valider_millesime(millesime)
        cle = Vin.calculer_cle(domaine, nom, type_vin, millesime, region)
        with self.bd.conn:
            existant = self.bd.trouver_vin_par_cle(cle)
            if existant is not None:
                return existant                      # même vin : on réutilise la référence
            vin = Vin(None, domaine, nom, type_vin, millesime, region,
                      nettoyer_commentaire(description), photo, cle)
            return self.bd.creer_vin(vin)

    @staticmethod
    def valider_type(type_vin):
        """Filtre par type : vide = tous les types."""
        if not type_vin:
            return None
        type_vin = Vin.normaliser(type_vin)
        if type_vin not in TYPES_VIN:
            raise DonneesInvalides("Type invalide.")
        return type_vin

    def rechercher_vins(self, texte=None, type_vin=None, tri="nom", ordre="asc"):
        """Catalogue partagé, visible par tous les utilisateurs connectés."""
        return self.bd.rechercher_vins(texte, self.valider_type(type_vin), tri, ordre)

    def stock_de(self, utilisateur_id, texte=None, type_vin=None, tri="nom", ordre="asc"):
        """Mes bouteilles en stock, une ligne par exemplaire."""
        return self.bd.stock(utilisateur_id, texte, self.valider_type(type_vin), tri, ordre)

    def historique(self, utilisateur_id, tri="date_sortie", ordre="desc"):
        return self.bd.historique(utilisateur_id, tri, ordre)

    def fiche_vin(self, vin_id, utilisateur_id):
        """Fiche d'un vin : moyenne et avis de tous, mais seulement MES exemplaires."""
        vin = self.bd.trouver_vin_avec_note(vin_id)
        if vin is None:
            raise DonneesInvalides("Vin introuvable.")
        evaluations = self.bd.evaluations_du_vin(vin_id)
        return {
            "vin": vin,
            "evaluations": evaluations,
            "nb_evaluations": len(evaluations),
            "mes_exemplaires": self.bd.exemplaires_du_vin(utilisateur_id, vin_id),
        }

    def tableau_de_bord(self, utilisateur_id):
        """Indicateurs personnels. Les calculs sont faits par la classe Cave."""
        cave = Cave(self.bd.cave_de(utilisateur_id), utilisateur_id,
                    self.bd.etageres_de(utilisateur_id),
                    self.bd.bouteilles_en_stock_de(utilisateur_id))
        occupation = cave.occupation_globale()       # None s'il n'y a aucune étagère
        return {
            "nombre_bouteilles": cave.nombre_bouteilles(),
            "nombre_references": cave.nombre_references(),
            "nombre_etageres": len(cave.etageres),
            "capacite_totale": cave.capacite_totale(),
            "occupation_globale": None if occupation is None else round(100 * occupation, 1),
            "valeur_stock": cave.valeur_stock(),
        }
