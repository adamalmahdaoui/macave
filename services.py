"""services.py : couche SERVICES (règles de gestion + organisation des opérations).

Un service = une classe qui réalise des opérations complètes :
    1. il demande les objets aux DAO (persistance.py),
    2. il applique les règles de gestion (méthodes des classes de models.py),
    3. il fait enregistrer le résultat par les DAO,
    4. le tout dans une transaction : tout réussit ou rien n'est conservé.

IMPORTANT : ce fichier ne contient AUCUN SQL. Les requêtes sont dans persistance.py.
Aucune dépendance à Flask : on peut tout tester avec pytest.

Règle d'or (R1) : TOUTE méthode reçoit utilisateur_id et vérifie que l'objet
demandé appartient bien à cet utilisateur. Sinon : AccesInterdit.
"""
from datetime import date

from werkzeug.security import generate_password_hash

from db import transaction
from models import (
    TYPES_VIN,
    AccesInterdit, DonneesInvalides, RegleMetier,
    Utilisateur, Etagere, Vin, Evaluation, Cave,
    valider_entier_positif, valider_prix, valider_millesime, nettoyer_commentaire,
)
from persistance import (
    ContrainteViolee, UtilisateurDAO, CaveDAO, EtagereDAO,
    VinDAO, BouteilleDAO, EvaluationDAO,
)


def _aujourdhui():
    """Date du jour au format texte ISO : '2026-10-12'."""
    return date.today().isoformat()


# ===========================================================================
# COMPTES
# ===========================================================================
class CompteService:
    def __init__(self, conn):
        # conn sert uniquement à délimiter les transactions ; les DAO l'utilisent pour le SQL
        self.conn = conn
        self.utilisateur_dao = UtilisateurDAO(conn)
        self.cave_dao = CaveDAO(conn)

    @staticmethod
    def _valider_email(email):
        email = (email or "").strip().lower()
        # Contrôle volontairement simple : un "@" au milieu
        if "@" not in email or email.startswith("@") or email.endswith("@"):
            raise DonneesInvalides("Adresse électronique invalide.")
        return email

    @staticmethod
    def _valider_mot_de_passe(mot_de_passe):
        if len(mot_de_passe or "") < 8:
            raise DonneesInvalides("Le mot de passe doit contenir au moins 8 caractères.")
        return mot_de_passe

    def creer_compte(self, identifiant, email, mot_de_passe):
        identifiant = (identifiant or "").strip()
        if not identifiant:
            raise DonneesInvalides("L'identifiant est obligatoire.")
        email = self._valider_email(email)
        self._valider_mot_de_passe(mot_de_passe)

        # On stocke le HACHAGE du mot de passe, jamais le mot de passe lui-même
        hash_mdp = generate_password_hash(mot_de_passe)
        try:
            # Compte + cave créés ensemble : si l'un échoue, rien n'est conservé
            with transaction(self.conn):
                utilisateur_id = self.utilisateur_dao.creer(identifiant, email, hash_mdp)
                self.cave_dao.creer(utilisateur_id)
        except ContrainteViolee:
            raise DonneesInvalides(
                "Cet identifiant ou cette adresse électronique est déjà utilisé.") from None
        return Utilisateur(utilisateur_id, identifiant, email, hash_mdp)

    def authentifier(self, identifiant, mot_de_passe):
        utilisateur = self.utilisateur_dao.trouver_par_identifiant((identifiant or "").strip())
        # Même message dans les deux cas : on ne révèle pas si l'identifiant existe
        if utilisateur is None or not utilisateur.verifier_mot_de_passe(mot_de_passe or ""):
            raise DonneesInvalides("Identifiant ou mot de passe incorrect.")
        return utilisateur

    def obtenir(self, utilisateur_id):
        utilisateur = self.utilisateur_dao.trouver(utilisateur_id)
        if utilisateur is None:
            raise AccesInterdit("Utilisateur introuvable.")
        return utilisateur

    def modifier_profil(self, utilisateur_id, email, nouveau_mot_de_passe=None):
        email = self._valider_email(email)
        try:
            with transaction(self.conn):
                self.utilisateur_dao.modifier_email(utilisateur_id, email)
                if nouveau_mot_de_passe:
                    self._valider_mot_de_passe(nouveau_mot_de_passe)
                    self.utilisateur_dao.modifier_mot_de_passe(
                        utilisateur_id, generate_password_hash(nouveau_mot_de_passe))
        except ContrainteViolee:
            raise DonneesInvalides("Cette adresse électronique est déjà utilisée.") from None


# ===========================================================================
# CAVE : étagères et bouteilles de l'utilisateur
# ===========================================================================
class CaveService:
    def __init__(self, conn):
        self.conn = conn
        self.cave_dao = CaveDAO(conn)
        self.etagere_dao = EtagereDAO(conn)
        self.vin_dao = VinDAO(conn)
        self.bouteille_dao = BouteilleDAO(conn)
        self.evaluation_dao = EvaluationDAO(conn)

    # ---------------- méthodes privées (outils internes) ----------------
    def _cave_id(self, utilisateur_id):
        cave_id = self.cave_dao.id_de_utilisateur(utilisateur_id)
        if cave_id is None:
            raise AccesInterdit("Cave introuvable.")
        return cave_id

    def _charger_etagere(self, utilisateur_id, etagere_id):
        """Etagère de l'utilisateur (R1), avec son occupation calculée par le DAO."""
        etagere = self.etagere_dao.trouver_de_utilisateur(utilisateur_id, etagere_id)
        if etagere is None:
            # Même message si elle n'existe pas ou si elle est à quelqu'un d'autre
            raise AccesInterdit("Étagère introuvable.")
        return etagere

    def _charger_bouteille(self, utilisateur_id, bouteille_id):
        """Bouteille de l'utilisateur (R1)."""
        bouteille = self.bouteille_dao.trouver_de_utilisateur(utilisateur_id, bouteille_id)
        if bouteille is None:
            raise AccesInterdit("Bouteille introuvable.")
        return bouteille

    # ---------------- étagères ----------------
    def creer_etagere(self, utilisateur_id, nom, capacite):
        nom = Vin.nettoyer(nom)
        if not nom:
            raise DonneesInvalides("Le nom de l'étagère est obligatoire.")
        capacite = valider_entier_positif(capacite, "La capacité")
        cave_id = self._cave_id(utilisateur_id)
        try:
            with transaction(self.conn):
                etagere_id = self.etagere_dao.creer(cave_id, nom, capacite)
        except ContrainteViolee:
            # R2 : nom d'étagère unique dans la cave
            raise DonneesInvalides(f"Vous avez déjà une étagère nommée « {nom} ».") from None
        return Etagere(etagere_id, cave_id, nom, capacite, 0)   # vide : occupation 0

    def modifier_etagere(self, utilisateur_id, etagere_id, nom, capacite):
        nom = Vin.nettoyer(nom)
        if not nom:
            raise DonneesInvalides("Le nom de l'étagère est obligatoire.")
        capacite = valider_entier_positif(capacite, "La capacité")
        try:
            with transaction(self.conn):
                etagere = self._charger_etagere(utilisateur_id, etagere_id)
                if not etagere.peut_reduire_a(capacite):  # R4
                    raise RegleMetier(
                        f"Impossible de réduire la capacité à {capacite} : "
                        f"l'étagère contient déjà {etagere.occupation} bouteille(s).")
                self.etagere_dao.modifier(etagere_id, nom, capacite)
        except ContrainteViolee:
            raise DonneesInvalides(f"Vous avez déjà une étagère nommée « {nom} ».") from None

    def supprimer_etagere(self, utilisateur_id, etagere_id):
        with transaction(self.conn):
            etagere = self._charger_etagere(utilisateur_id, etagere_id)
            if not etagere.est_vide():  # R5
                raise RegleMetier(
                    f"L'étagère « {etagere.nom} » contient {etagere.occupation} bouteille(s) : "
                    "déplacez-les ou retirez-les avant de la supprimer.")
            self.etagere_dao.supprimer(etagere_id)

    def etageres_de(self, utilisateur_id):
        """Liste des étagères de l'utilisateur avec leur occupation."""
        return self.etagere_dao.lister_de_utilisateur(utilisateur_id)

    def contenu_etagere(self, utilisateur_id, etagere_id):
        """Retourne (étagère, liste des bouteilles en stock de cette étagère)."""
        etagere = self._charger_etagere(utilisateur_id, etagere_id)
        return etagere, self.bouteille_dao.lister_en_stock_de_etagere(etagere_id)

    # ---------------- bouteilles ----------------
    def ajouter_bouteilles(self, utilisateur_id, etagere_id, vin_id, quantite, prix_achat):
        """Ajoute N exemplaires identiques (un seul vin) sur une étagère.

        Atomique : si la capacité ne suffit pas, AUCUNE bouteille n'est ajoutée.
        """
        quantite = valider_entier_positif(quantite, "La quantité")
        prix_achat = valider_prix(prix_achat)

        with transaction(self.conn):
            etagere = self._charger_etagere(utilisateur_id, etagere_id)
            if not self.vin_dao.existe(vin_id):
                raise DonneesInvalides("Ce vin n'existe pas dans le catalogue.")
            if not etagere.peut_accueillir(quantite):  # R3 et R7
                raise RegleMetier(
                    f"Capacité dépassée : l'étagère « {etagere.nom} » a "
                    f"{etagere.places_libres()} place(s) libre(s) pour {quantite} bouteille(s).")
            return [self.bouteille_dao.creer(vin_id, etagere.cave_id, etagere_id,
                                             prix_achat, _aujourdhui())
                    for _ in range(quantite)]

    def deplacer_bouteille(self, utilisateur_id, bouteille_id, etagere_destination_id):
        with transaction(self.conn):
            bouteille = self._charger_bouteille(utilisateur_id, bouteille_id)
            if not bouteille.est_en_stock():
                raise RegleMetier("Une bouteille archivée ne peut pas être déplacée.")
            destination = self._charger_etagere(utilisateur_id, etagere_destination_id)
            if destination.id == bouteille.etagere_id:
                raise RegleMetier("La bouteille est déjà sur cette étagère.")
            if not destination.peut_accueillir(1):  # R7
                raise RegleMetier(
                    f"L'étagère « {destination.nom} » est pleine ({destination.capacite}/"
                    f"{destination.capacite}).")
            self.bouteille_dao.changer_etagere(bouteille_id, destination.id)

    def modifier_prix_bouteille(self, utilisateur_id, bouteille_id, prix_achat):
        """Modifie le prix d'achat d'UN exemplaire (les autres ne changent pas)."""
        with transaction(self.conn):
            bouteille = self._charger_bouteille(utilisateur_id, bouteille_id)
            bouteille.changer_prix(prix_achat)  # valide le prix, refuse si archivée
            self.bouteille_dao.enregistrer_prix(bouteille)
        return bouteille

    def retirer_bouteille(self, utilisateur_id, bouteille_id):
        """Retrait définitif : la bouteille disparaît, le vin reste dans le catalogue."""
        with transaction(self.conn):
            bouteille = self._charger_bouteille(utilisateur_id, bouteille_id)
            if not bouteille.est_en_stock():  # R8
                raise RegleMetier("Une bouteille archivée ne peut pas être retirée.")
            self.bouteille_dao.supprimer(bouteille_id)

    def archiver_bouteille(self, utilisateur_id, bouteille_id, note, commentaire=None):
        """Archive après dégustation : change le statut ET crée l'évaluation."""
        # On valide la note AVANT d'ouvrir la transaction (erreur plus rapide)
        evaluation = Evaluation(
            id=None, bouteille_id=bouteille_id,
            note=Evaluation.valider_note(note),
            commentaire=nettoyer_commentaire(commentaire))

        with transaction(self.conn):
            bouteille = self._charger_bouteille(utilisateur_id, bouteille_id)
            bouteille.marquer_archivee(_aujourdhui())  # lève une erreur si déjà archivée (R8)
            # Les deux enregistrements sont dans la même transaction : tout ou rien
            self.bouteille_dao.enregistrer_archivage(bouteille)
            evaluation.id = self.evaluation_dao.creer(
                bouteille_id, evaluation.note, evaluation.commentaire)
        return evaluation

    def modifier_evaluation(self, utilisateur_id, evaluation_id, note, commentaire=None):
        """R12 : on ne modifie que ses propres évaluations."""
        with transaction(self.conn):
            evaluation = self.evaluation_dao.trouver_de_utilisateur(utilisateur_id, evaluation_id)
            if evaluation is None:
                raise AccesInterdit("Évaluation introuvable ou non modifiable.")
            evaluation.modifier(note, commentaire)  # valide la note
            self.evaluation_dao.enregistrer_modification(evaluation)
        return evaluation


# ===========================================================================
# CATALOGUE, RECHERCHE, HISTORIQUE, TABLEAU DE BORD
# ===========================================================================
class CatalogueService:
    def __init__(self, conn):
        self.conn = conn
        self.cave_dao = CaveDAO(conn)
        self.etagere_dao = EtagereDAO(conn)
        self.vin_dao = VinDAO(conn)
        self.bouteille_dao = BouteilleDAO(conn)
        self.evaluation_dao = EvaluationDAO(conn)

    # ---------------- création d'une référence ----------------
    def creer_ou_trouver_vin(self, domaine, nom, type_vin, millesime, region,
                             description=None, photo=None):
        """Retourne la référence existante OU en crée une (jamais de doublon)."""
        domaine = Vin.nettoyer(domaine)
        nom = Vin.nettoyer(nom)
        region = Vin.nettoyer(region)
        if not domaine or not nom or not region:
            raise DonneesInvalides("Le domaine, le nom (ou cuvée) et la région sont obligatoires.")
        type_norm = Vin.normaliser(type_vin)  # "Rosé" devient "rose"
        if type_norm not in TYPES_VIN:
            raise DonneesInvalides("Type invalide : rouge, blanc, rosé ou effervescent.")
        millesime = valider_millesime(millesime)

        cle = Vin.calculer_cle(domaine, nom, type_norm, millesime, region)
        with transaction(self.conn):
            vin = self.vin_dao.trouver_par_cle(cle)
            if vin is not None:
                return vin   # la référence existe déjà : on la réutilise
            return self.vin_dao.creer(domaine, nom, type_norm, millesime, region,
                                      nettoyer_commentaire(description), photo, cle)

    # ---------------- recherche ----------------
    @staticmethod
    def _preparer_filtres(texte, type_vin):
        """Valide et normalise les filtres avant de les donner au DAO.

        Retourne (texte normalisé ou None, type valide ou None).
        """
        texte_normalise = Vin.normaliser(texte) if texte and texte.strip() else None
        type_norm = None
        if type_vin:
            type_norm = Vin.normaliser(type_vin)
            if type_norm not in TYPES_VIN:
                raise DonneesInvalides("Type invalide.")
        return texte_normalise, type_norm

    def rechercher_vins(self, texte=None, type_vin=None, tri="nom", ordre="asc"):
        """Catalogue partagé : visible par tous les utilisateurs connectés."""
        texte_normalise, type_norm = self._preparer_filtres(texte, type_vin)
        return self.vin_dao.rechercher(texte_normalise, type_norm, tri, ordre)

    def stock_de(self, utilisateur_id, texte=None, type_vin=None, tri="nom", ordre="asc"):
        """Bouteilles EN STOCK de l'utilisateur (un exemplaire par ligne)."""
        texte_normalise, type_norm = self._preparer_filtres(texte, type_vin)
        return self.bouteille_dao.lister_stock(
            utilisateur_id, texte_normalise, type_norm, tri, ordre)

    def historique(self, utilisateur_id, tri="date_sortie", ordre="desc"):
        """Dégustations de l'utilisateur (bouteilles archivées + sa note)."""
        return self.evaluation_dao.historique_de(utilisateur_id, tri, ordre)

    # ---------------- fiche d'un vin ----------------
    def fiche_vin(self, vin_id, utilisateur_id):
        """Fiche partagée : vin, moyenne, évaluations de tous + MES exemplaires.

        Confidentialité : les évaluations montrent seulement l'identifiant de
        l'auteur, jamais le contenu de sa cave.
        """
        resultat = self.vin_dao.trouver_avec_note(vin_id)
        if resultat is None:
            raise DonneesInvalides("Vin introuvable.")
        vin, nb_evaluations = resultat
        return {
            "vin": vin,
            "nb_evaluations": nb_evaluations,
            "evaluations": self.evaluation_dao.lister_de_vin(vin_id),
            # Exemplaires de CET utilisateur uniquement (stock privé)
            "mes_exemplaires": self.bouteille_dao.lister_en_stock_de_vin(utilisateur_id, vin_id),
        }

    # ---------------- tableau de bord ----------------
    def tableau_de_bord(self, utilisateur_id):
        cave_id = self.cave_dao.id_de_utilisateur(utilisateur_id)
        if cave_id is None:
            raise AccesInterdit("Cave introuvable.")
        etageres = self.etagere_dao.lister_de_utilisateur(utilisateur_id)
        bouteilles = self.bouteille_dao.lister_en_stock_de_utilisateur(utilisateur_id)
        # Les calculs sont faits par la classe Cave (règles sans SQL)
        cave = Cave(cave_id, utilisateur_id, etageres, bouteilles)
        occupation = cave.occupation_globale()
        return {
            "nombre_bouteilles": cave.nombre_bouteilles(),
            "nombre_references": cave.nombre_references(),
            "nombre_etageres": len(etageres),
            "capacite_totale": cave.capacite_totale(),
            # None = aucune étagère : le template affichera "Aucune étagère"
            "occupation_globale": None if occupation is None else round(100 * occupation, 1),
            "valeur_stock": cave.valeur_stock(),
        }
