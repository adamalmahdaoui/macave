"""persistance.py : couche PERSISTANCE (c'est ICI, et seulement ici, qu'on écrit du SQL).

Principe : une classe par table (on appelle cela un DAO, "Data Access Object").
Chaque méthode fait UNE opération sur la base :
    - elle reçoit des valeurs simples ou des objets du modèle,
    - elle exécute une requête SQL,
    - elle renvoie des OBJETS du modèle (Etagere, Bouteille...) ou des dictionnaires
      pour les listes d'affichage.

Ce fichier ne contient AUCUNE règle de gestion : décider si une opération est
autorisée est le travail des classes (models.py) et des services (services.py).

Rappel : les tables ne REMPLACENT pas les classes. Une ligne de la table
"etagere" est transformée en objet Etagere (qui, lui, sait calculer
places_libres(), peut_accueillir(), etc.).
"""
import sqlite3

from models import (STATUT_EN_STOCK, DonneesInvalides,
                    Bouteille, Etagere, Evaluation, Utilisateur, Vin)


class ContrainteViolee(Exception):
    """La base a refusé une écriture (valeur déjà utilisée, contrainte CHECK...).

    On traduit l'erreur technique de SQLite (sqlite3.IntegrityError) pour que
    les services n'aient pas besoin de connaître SQLite.
    """


class DAO:
    """Classe mère des DAO : elle garde la connexion à la base."""

    def __init__(self, conn):
        self.conn = conn


# ===========================================================================
# Outils pour les requêtes de recherche et de tri (partagés par plusieurs DAO)
# ===========================================================================

# Sous-requêtes réutilisées : moyenne et nombre d'évaluations d'un vin "v".
# AVG ignore les valeurs vides et renvoie NULL s'il n'y a aucune évaluation
# (l'interface affichera alors "Non évalué", jamais 0). Chaque évaluation
# compte pour 1, y compris plusieurs du même utilisateur (R10).
NOTE_MOYENNE_SQL = """(SELECT AVG(e.note) FROM evaluation e
                         JOIN bouteille bn ON bn.id = e.bouteille_id
                        WHERE bn.vin_id = v.id)"""
NB_EVALUATIONS_SQL = """(SELECT COUNT(*) FROM evaluation e
                           JOIN bouteille bn ON bn.id = e.bouteille_id
                          WHERE bn.vin_id = v.id)"""

# critère de tri -> (expression SQL, collation). NOCASE = tri insensible à la casse.
# Sécurité : on ne met JAMAIS le texte de l'utilisateur dans le SQL ; on le
# cherche dans ces dictionnaires (liste blanche).
TRI_VINS = {
    "domaine": ("v.domaine", " COLLATE NOCASE"),
    "nom": ("v.nom", " COLLATE NOCASE"),
    "type": ("v.type", ""),
    "millesime": ("v.millesime", ""),
    "region": ("v.region", " COLLATE NOCASE"),
    "note": (NOTE_MOYENNE_SQL, ""),
}
# Pour le stock : le prix est trié PAR EXEMPLAIRE (chaque bouteille a son prix).
TRI_STOCK = dict(TRI_VINS, prix_achat=("b.prix_achat", ""))
TRI_HISTORIQUE = {
    "date_sortie": ("b.date_sortie", ""),
    "note_personnelle": ("e.note", ""),
    "domaine": ("v.domaine", " COLLATE NOCASE"),
    "nom": ("v.nom", " COLLATE NOCASE"),
    "millesime": ("v.millesime", ""),
}


def _clause_tri(criteres, tri, ordre):
    """Construit le ORDER BY à partir d'une liste blanche.

    Valeurs absentes (NULL) : toujours placées EN DERNIER, dans les deux sens.
    """
    if tri not in criteres:
        raise DonneesInvalides("Critère de tri inconnu.")
    if ordre not in ("asc", "desc"):
        raise DonneesInvalides("Ordre de tri inconnu.")
    colonne, collation = criteres[tri]
    return f"ORDER BY ({colonne} IS NULL), {colonne}{collation} {ordre.upper()}"


def _clause_filtres(texte_normalise, type_vin):
    """Construit la clause WHERE (texte fixe) et la liste de ses paramètres.

    texte_normalise : texte déjà sans accents ni majuscules, ou None.
    type_vin : type déjà validé, ou None.
    """
    conditions, params = [], []
    if texte_normalise:
        motif = "%" + texte_normalise + "%"
        # normaliser() est la fonction SQL déclarée dans db.py
        conditions.append("(normaliser(v.nom) LIKE ? OR normaliser(v.domaine) LIKE ?)")
        params += [motif, motif]
    if type_vin:
        conditions.append("v.type = ?")
        params.append(type_vin)
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    return where, params


# ===========================================================================
# UTILISATEUR
# ===========================================================================
class UtilisateurDAO(DAO):
    def creer(self, identifiant, email, mot_de_passe_hash):
        """Insère un utilisateur et renvoie son identifiant."""
        try:
            curseur = self.conn.execute(
                "INSERT INTO utilisateur (identifiant, email, mot_de_passe_hash) "
                "VALUES (?, ?, ?)", (identifiant, email, mot_de_passe_hash))
        except sqlite3.IntegrityError:
            raise ContrainteViolee() from None   # identifiant ou email déjà pris
        return curseur.lastrowid

    def trouver(self, utilisateur_id):
        ligne = self.conn.execute(
            "SELECT * FROM utilisateur WHERE id = ?", (utilisateur_id,)).fetchone()
        return Utilisateur(**dict(ligne)) if ligne else None

    def trouver_par_identifiant(self, identifiant):
        ligne = self.conn.execute(
            "SELECT * FROM utilisateur WHERE identifiant = ?", (identifiant,)).fetchone()
        return Utilisateur(**dict(ligne)) if ligne else None

    def modifier_email(self, utilisateur_id, email):
        try:
            self.conn.execute(
                "UPDATE utilisateur SET email = ? WHERE id = ?", (email, utilisateur_id))
        except sqlite3.IntegrityError:
            raise ContrainteViolee() from None

    def modifier_mot_de_passe(self, utilisateur_id, mot_de_passe_hash):
        self.conn.execute(
            "UPDATE utilisateur SET mot_de_passe_hash = ? WHERE id = ?",
            (mot_de_passe_hash, utilisateur_id))


# ===========================================================================
# CAVE
# ===========================================================================
class CaveDAO(DAO):
    def creer(self, utilisateur_id):
        curseur = self.conn.execute(
            "INSERT INTO cave (utilisateur_id) VALUES (?)", (utilisateur_id,))
        return curseur.lastrowid

    def id_de_utilisateur(self, utilisateur_id):
        """Identifiant de la cave de cet utilisateur, ou None."""
        ligne = self.conn.execute(
            "SELECT id FROM cave WHERE utilisateur_id = ?", (utilisateur_id,)).fetchone()
        return ligne["id"] if ligne else None


# ===========================================================================
# ETAGERE
# ===========================================================================
# L'occupation est CALCULEE ici (sous-requête COUNT) : elle n'est pas stockée
# dans la table, donc elle ne peut jamais être incohérente.
_SELECT_ETAGERE = """SELECT e.id, e.cave_id, e.nom, e.capacite,
                            (SELECT COUNT(*) FROM bouteille b
                              WHERE b.etagere_id = e.id AND b.statut = 'en_stock') AS occupation
                       FROM etagere e
                       JOIN cave c ON c.id = e.cave_id"""


class EtagereDAO(DAO):
    def trouver_de_utilisateur(self, utilisateur_id, etagere_id):
        """L'étagère SEULEMENT si elle appartient à l'utilisateur (sinon None)."""
        ligne = self.conn.execute(
            _SELECT_ETAGERE + " WHERE e.id = ? AND c.utilisateur_id = ?",
            (etagere_id, utilisateur_id)).fetchone()
        return Etagere(**dict(ligne)) if ligne else None

    def lister_de_utilisateur(self, utilisateur_id):
        lignes = self.conn.execute(
            _SELECT_ETAGERE + " WHERE c.utilisateur_id = ? ORDER BY e.nom COLLATE NOCASE",
            (utilisateur_id,)).fetchall()
        return [Etagere(**dict(ligne)) for ligne in lignes]

    def creer(self, cave_id, nom, capacite):
        try:
            curseur = self.conn.execute(
                "INSERT INTO etagere (cave_id, nom, capacite) VALUES (?, ?, ?)",
                (cave_id, nom, capacite))
        except sqlite3.IntegrityError:
            raise ContrainteViolee() from None   # R2 : nom déjà utilisé dans cette cave
        return curseur.lastrowid

    def modifier(self, etagere_id, nom, capacite):
        try:
            self.conn.execute(
                "UPDATE etagere SET nom = ?, capacite = ? WHERE id = ?",
                (nom, capacite, etagere_id))
        except sqlite3.IntegrityError:
            raise ContrainteViolee() from None

    def supprimer(self, etagere_id):
        self.conn.execute("DELETE FROM etagere WHERE id = ?", (etagere_id,))


# ===========================================================================
# VIN (référence du catalogue)
# ===========================================================================
class VinDAO(DAO):
    def existe(self, vin_id):
        ligne = self.conn.execute("SELECT id FROM vin WHERE id = ?", (vin_id,)).fetchone()
        return ligne is not None

    def trouver_par_cle(self, cle_identite):
        ligne = self.conn.execute(
            "SELECT * FROM vin WHERE cle_identite = ?", (cle_identite,)).fetchone()
        return Vin(**dict(ligne)) if ligne else None

    def creer(self, domaine, nom, type_vin, millesime, region, description, photo, cle_identite):
        """Insère une référence et renvoie l'objet Vin correspondant."""
        curseur = self.conn.execute(
            """INSERT INTO vin (domaine, nom, type, millesime, region,
                                description, photo, cle_identite)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (domaine, nom, type_vin, millesime, region, description, photo, cle_identite))
        return Vin(curseur.lastrowid, domaine, nom, type_vin, millesime, region,
                   description, photo, cle_identite)

    def trouver_avec_note(self, vin_id):
        """Renvoie (Vin avec sa note moyenne, nombre d'évaluations), ou None."""
        ligne = self.conn.execute(
            f"""SELECT v.*, {NOTE_MOYENNE_SQL} AS note_moyenne,
                       {NB_EVALUATIONS_SQL} AS nb_evaluations
                  FROM vin v WHERE v.id = ?""", (vin_id,)).fetchone()
        if ligne is None:
            return None
        donnees = dict(ligne)
        nb_evaluations = donnees.pop("nb_evaluations")
        return Vin(**donnees), nb_evaluations

    def rechercher(self, texte_normalise, type_vin, tri, ordre):
        """Catalogue partagé : une ligne (dictionnaire) par vin, avec sa moyenne."""
        where, params = _clause_filtres(texte_normalise, type_vin)
        order = _clause_tri(TRI_VINS, tri, ordre)
        lignes = self.conn.execute(
            f"""SELECT v.*, {NOTE_MOYENNE_SQL} AS note_moyenne,
                       {NB_EVALUATIONS_SQL} AS nb_evaluations
                  FROM vin v {where} {order}, v.id""", params).fetchall()
        return [dict(ligne) for ligne in lignes]


# ===========================================================================
# BOUTEILLE (exemplaire physique)
# ===========================================================================
class BouteilleDAO(DAO):
    def trouver_de_utilisateur(self, utilisateur_id, bouteille_id):
        """La bouteille SEULEMENT si elle appartient à l'utilisateur (sinon None)."""
        ligne = self.conn.execute(
            """SELECT b.* FROM bouteille b
                 JOIN cave c ON c.id = b.cave_id
                WHERE b.id = ? AND c.utilisateur_id = ?""",
            (bouteille_id, utilisateur_id)).fetchone()
        return Bouteille(**dict(ligne)) if ligne else None

    def creer(self, vin_id, cave_id, etagere_id, prix_achat, date_ajout):
        """Insère une bouteille EN STOCK et renvoie son identifiant."""
        curseur = self.conn.execute(
            """INSERT INTO bouteille
               (vin_id, cave_id, etagere_id, prix_achat, date_ajout, statut)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (vin_id, cave_id, etagere_id, prix_achat, date_ajout, STATUT_EN_STOCK))
        return curseur.lastrowid

    def changer_etagere(self, bouteille_id, etagere_id):
        self.conn.execute(
            "UPDATE bouteille SET etagere_id = ? WHERE id = ?", (etagere_id, bouteille_id))

    def supprimer(self, bouteille_id):
        self.conn.execute("DELETE FROM bouteille WHERE id = ?", (bouteille_id,))

    def enregistrer_prix(self, bouteille):
        self.conn.execute(
            "UPDATE bouteille SET prix_achat = ? WHERE id = ?", (bouteille.prix_achat, bouteille.id))

    def enregistrer_archivage(self, bouteille):
        """Enregistre l'état d'une bouteille que l'objet a déjà marquée archivée."""
        self.conn.execute(
            "UPDATE bouteille SET statut = ?, etagere_id = NULL, date_sortie = ? WHERE id = ?",
            (bouteille.statut, bouteille.date_sortie, bouteille.id))

    def lister_en_stock_de_utilisateur(self, utilisateur_id):
        lignes = self.conn.execute(
            """SELECT b.* FROM bouteille b
                 JOIN cave c ON c.id = b.cave_id
                WHERE c.utilisateur_id = ? AND b.statut = 'en_stock'""",
            (utilisateur_id,)).fetchall()
        return [Bouteille(**dict(ligne)) for ligne in lignes]

    def lister_en_stock_de_etagere(self, etagere_id):
        lignes = self.conn.execute(
            """SELECT b.id, b.prix_achat, b.date_ajout,
                      v.id AS vin_id, v.domaine, v.nom, v.type, v.millesime, v.region
                 FROM bouteille b JOIN vin v ON v.id = b.vin_id
                WHERE b.etagere_id = ? AND b.statut = 'en_stock'
                ORDER BY v.domaine COLLATE NOCASE, v.nom COLLATE NOCASE, b.id""",
            (etagere_id,)).fetchall()
        return [dict(ligne) for ligne in lignes]

    def lister_en_stock_de_vin(self, utilisateur_id, vin_id):
        """Les exemplaires EN STOCK de CE vin, pour CET utilisateur seulement."""
        lignes = self.conn.execute(
            """SELECT b.id AS bouteille_id, b.prix_achat, b.date_ajout, et.nom AS etagere
                 FROM bouteille b
                 JOIN cave c ON c.id = b.cave_id
                 JOIN etagere et ON et.id = b.etagere_id
                WHERE b.vin_id = ? AND c.utilisateur_id = ? AND b.statut = 'en_stock'
                ORDER BY b.id""", (vin_id, utilisateur_id)).fetchall()
        return [dict(ligne) for ligne in lignes]

    def lister_stock(self, utilisateur_id, texte_normalise, type_vin, tri, ordre):
        """Stock de l'utilisateur : une ligne (dictionnaire) par exemplaire."""
        where, params = _clause_filtres(texte_normalise, type_vin)
        prefixe = "AND" if where else "WHERE"
        order = _clause_tri(TRI_STOCK, tri, ordre)
        lignes = self.conn.execute(
            f"""SELECT b.id AS bouteille_id, b.prix_achat, b.date_ajout,
                       b.etagere_id, et.nom AS etagere, v.id AS vin_id, v.domaine, v.nom, v.type,
                       v.millesime, v.region, {NOTE_MOYENNE_SQL} AS note_moyenne
                  FROM bouteille b
                  JOIN vin v ON v.id = b.vin_id
                  JOIN cave c ON c.id = b.cave_id
                  JOIN etagere et ON et.id = b.etagere_id
                  {where} {prefixe} c.utilisateur_id = ? AND b.statut = 'en_stock'
                  {order}, b.id""", params + [utilisateur_id]).fetchall()
        return [dict(ligne) for ligne in lignes]


# ===========================================================================
# EVALUATION
# ===========================================================================
class EvaluationDAO(DAO):
    def creer(self, bouteille_id, note, commentaire):
        curseur = self.conn.execute(
            "INSERT INTO evaluation (bouteille_id, note, commentaire) VALUES (?, ?, ?)",
            (bouteille_id, note, commentaire))
        return curseur.lastrowid

    def trouver_de_utilisateur(self, utilisateur_id, evaluation_id):
        """L'évaluation SEULEMENT si elle porte sur une bouteille de l'utilisateur."""
        ligne = self.conn.execute(
            """SELECT e.* FROM evaluation e
                 JOIN bouteille b ON b.id = e.bouteille_id
                 JOIN cave c ON c.id = b.cave_id
                WHERE e.id = ? AND c.utilisateur_id = ?""",
            (evaluation_id, utilisateur_id)).fetchone()
        return Evaluation(**dict(ligne)) if ligne else None

    def enregistrer_modification(self, evaluation):
        self.conn.execute(
            "UPDATE evaluation SET note = ?, commentaire = ? WHERE id = ?",
            (evaluation.note, evaluation.commentaire, evaluation.id))

    def lister_de_vin(self, vin_id):
        """Toutes les évaluations d'un vin (partagées). Seul l'identifiant de
        l'auteur est donné : jamais le contenu de sa cave."""
        lignes = self.conn.execute(
            """SELECT e.id AS evaluation_id, e.note, e.commentaire, b.date_sortie,
                      u.id AS auteur_id, u.identifiant AS auteur
                 FROM evaluation e
                 JOIN bouteille b ON b.id = e.bouteille_id
                 JOIN cave c ON c.id = b.cave_id
                 JOIN utilisateur u ON u.id = c.utilisateur_id
                WHERE b.vin_id = ?
                ORDER BY b.date_sortie DESC, e.id DESC""", (vin_id,)).fetchall()
        return [dict(ligne) for ligne in lignes]

    def historique_de(self, utilisateur_id, tri, ordre):
        """Dégustations de l'utilisateur (bouteilles archivées + sa note)."""
        order = _clause_tri(TRI_HISTORIQUE, tri, ordre)
        lignes = self.conn.execute(
            f"""SELECT b.id AS bouteille_id, b.date_sortie, b.prix_achat,
                       v.id AS vin_id, v.domaine, v.nom, v.type, v.millesime, v.region,
                       e.id AS evaluation_id, e.note, e.commentaire
                  FROM bouteille b
                  JOIN vin v ON v.id = b.vin_id
                  JOIN cave c ON c.id = b.cave_id
                  JOIN evaluation e ON e.bouteille_id = b.id
                 WHERE c.utilisateur_id = ? AND b.statut = 'archivee'
                 {order}, b.id""", (utilisateur_id,)).fetchall()
        return [dict(ligne) for ligne in lignes]
