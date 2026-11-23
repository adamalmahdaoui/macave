"""persistance.py : couche PERSISTANCE. C'est le SEUL fichier qui contient du SQL.

Une seule classe : BaseDeDonnees.
    - Elle ouvre le fichier SQLite et crée les tables (schema.sql) si besoin.
    - Chaque méthode exécute UNE requête SQL.
    - Les méthodes de lecture renvoient des OBJETS de models.py (Etagere, Bouteille...)
      ou, pour les listes affichées dans les pages, des dictionnaires.

Ce fichier ne décide rien : vérifier qu'une opération est autorisée est le travail
des classes de models.py et des services de services.py.

Rappel du professeur : les tables ne remplacent pas les classes. Une ligne de la
table "etagere" devient un objet Etagere, qui sait calculer places_libres(), etc.
"""
import sqlite3                 # module de Python pour utiliser une base SQLite
from pathlib import Path

from models import DonneesInvalides, Bouteille, Etagere, Evaluation, Utilisateur, Vin

DOSSIER = Path(__file__).parent              # le dossier où se trouve ce fichier
CHEMIN_BASE = DOSSIER / "macave.db"          # fichier de la base (ignoré par Git)
CHEMIN_SCHEMA = DOSSIER / "schema.sql"       # script de création des tables

# Moyenne des notes d'un vin "v". AVG renvoie NULL (None en Python) s'il n'y a
# aucune évaluation : la page affichera "Non évalué", jamais 0.
# Chaque évaluation compte pour 1, même si le même utilisateur note deux fois (R10).
NOTE_MOYENNE = """(SELECT AVG(e.note) FROM evaluation e
                     JOIN bouteille bn ON bn.id = e.bouteille_id
                    WHERE bn.vin_id = v.id)"""

# Tris autorisés : "nom reçu dans l'URL" -> "colonne SQL".
# Sécurité : le texte de l'utilisateur n'est JAMAIS collé dans le SQL ;
# on cherche seulement s'il est dans ce dictionnaire (liste blanche).
TRI_VINS = {"domaine": "v.domaine", "nom": "v.nom", "type": "v.type",
            "millesime": "v.millesime", "region": "v.region", "note": NOTE_MOYENNE}
TRI_STOCK = dict(TRI_VINS, prix_achat="b.prix_achat")   # prix : celui de chaque exemplaire
TRI_HISTORIQUE = {"date_sortie": "b.date_sortie", "note_personnelle": "e.note",
                  "domaine": "v.domaine", "nom": "v.nom", "millesime": "v.millesime"}


def clause_tri(tris_autorises, tri, ordre):
    """Construit "ORDER BY ..." à partir de la liste blanche.

    "(colonne IS NULL)" vaut 0 ou 1 : les valeurs absentes (vin sans millésime,
    vin non évalué) passent donc toujours EN DERNIER, dans les deux sens.
    """
    # Un tri qui n'est pas dans le dictionnaire est refusé (protection contre l'injection SQL)
    if tri not in tris_autorises or ordre not in ("asc", "desc"):
        raise DonneesInvalides("Critère de tri inconnu.")
    colonne = tris_autorises[tri]
    # COLLATE NOCASE : trier sans tenir compte des majuscules
    return f"ORDER BY ({colonne} IS NULL), {colonne} COLLATE NOCASE {ordre.upper()}"


def clause_filtres(texte, type_vin):
    """Construit la condition de recherche (nom ou domaine) et de filtre (type).

    Retourne (liste de conditions SQL, liste des valeurs pour les "?").
    """
    conditions, valeurs = [], []
    if texte:
        # "%" = n'importe quels caractères avant et après : on cherche "contient"
        motif = "%" + Vin.normaliser(texte) + "%"
        # normaliser() est une fonction Python déclarée à SQLite dans __init__
        conditions.append("(normaliser(v.nom) LIKE ? OR normaliser(v.domaine) LIKE ?)")
        valeurs += [motif, motif]
    if type_vin:
        conditions.append("v.type = ?")
        valeurs.append(type_vin)
    return conditions, valeurs


class BaseDeDonnees:
    """Toutes les lectures et écritures dans le fichier SQLite."""

    def __init__(self, chemin=CHEMIN_BASE):
        """Ouvre la base et crée les tables si elles n'existent pas encore.

        Pour les tests on passe ":memory:" : base temporaire, effacée à la fin.
        """
        # conn = la connexion à la base. Les services ouvrent leurs transactions dessus.
        self.conn = sqlite3.connect(chemin)
        # On lit les colonnes par leur nom : ligne["nom"]
        self.conn.row_factory = sqlite3.Row
        # SQLite n'applique les clés étrangères que si on le demande
        self.conn.execute("PRAGMA foreign_keys = ON")
        # Permet d'écrire normaliser(...) dans le SQL : recherche sans accents ni majuscules
        self.conn.create_function("normaliser", 1, Vin.normaliser)
        # "CREATE TABLE IF NOT EXISTS" : sans effet si les tables existent déjà
        self.conn.executescript(CHEMIN_SCHEMA.read_text(encoding="utf-8"))

    def fermer(self):
        self.conn.close()

    # ------------------------------------------------------------------
    # Petits outils internes
    # Les "?" dans le SQL sont remplacés par les valeurs, données à part :
    # la base ne les lit jamais comme du SQL, ce qui empêche l'injection SQL.
    # ------------------------------------------------------------------
    def _une(self, sql, valeurs=()):
        """Exécute une requête et renvoie UNE ligne (ou None)."""
        return self.conn.execute(sql, valeurs).fetchone()

    def _liste(self, sql, valeurs=()):
        """Exécute une requête et renvoie une liste de dictionnaires."""
        return [dict(ligne) for ligne in self.conn.execute(sql, valeurs).fetchall()]

    # ==================================================================
    # UTILISATEUR et CAVE
    # ==================================================================
    def creer_utilisateur(self, identifiant, email, mot_de_passe_hash):
        """Crée l'utilisateur ET sa cave. Renvoie l'identifiant de l'utilisateur."""
        try:
            curseur = self.conn.execute(
                "INSERT INTO utilisateur (identifiant, email, mot_de_passe_hash) VALUES (?, ?, ?)",
                (identifiant, email, mot_de_passe_hash))
        except sqlite3.IntegrityError:   # contrainte UNIQUE de la table
            # On traduit l'erreur technique de SQLite en message clair pour l'utilisateur
            raise DonneesInvalides(
                "Cet identifiant ou cette adresse électronique est déjà utilisé.") from None
        # lastrowid = le numéro que la base vient de donner au nouvel utilisateur
        self.conn.execute("INSERT INTO cave (utilisateur_id) VALUES (?)", (curseur.lastrowid,))
        return curseur.lastrowid

    def trouver_utilisateur(self, utilisateur_id):
        ligne = self._une("SELECT * FROM utilisateur WHERE id = ?", (utilisateur_id,))
        # Utilisateur(**ligne) : chaque colonne devient le paramètre du même nom
        return Utilisateur(**ligne) if ligne else None

    def trouver_utilisateur_par_identifiant(self, identifiant):
        ligne = self._une("SELECT * FROM utilisateur WHERE identifiant = ?", (identifiant,))
        return Utilisateur(**ligne) if ligne else None

    def modifier_email(self, utilisateur_id, email):
        try:
            self.conn.execute("UPDATE utilisateur SET email = ? WHERE id = ?",
                              (email, utilisateur_id))
        except sqlite3.IntegrityError:   # email déjà utilisé par un autre compte
            raise DonneesInvalides("Cette adresse électronique est déjà utilisée.") from None

    def modifier_mot_de_passe(self, utilisateur_id, mot_de_passe_hash):
        self.conn.execute("UPDATE utilisateur SET mot_de_passe_hash = ? WHERE id = ?",
                          (mot_de_passe_hash, utilisateur_id))

    def cave_de(self, utilisateur_id):
        """Identifiant de la cave de cet utilisateur (ou None)."""
        ligne = self._une("SELECT id FROM cave WHERE utilisateur_id = ?", (utilisateur_id,))
        return ligne["id"] if ligne else None

    # ==================================================================
    # ETAGERE
    # L'occupation est CALCULEE (COUNT des bouteilles en stock), jamais stockée :
    # elle ne peut donc pas devenir fausse.
    # ==================================================================
    # Début de requête commun : l'étagère + son occupation + sa cave (pour connaître le propriétaire)
    SELECT_ETAGERE = """SELECT e.id, e.cave_id, e.nom, e.capacite,
                               (SELECT COUNT(*) FROM bouteille b
                                 WHERE b.etagere_id = e.id AND b.statut = 'en_stock') AS occupation
                          FROM etagere e JOIN cave c ON c.id = e.cave_id"""

    def trouver_etagere(self, utilisateur_id, etagere_id):
        """L'étagère SEULEMENT si elle appartient à cet utilisateur, sinon None (R1)."""
        # Le filtre "c.utilisateur_id = ?" : l'étagère d'un autre n'est jamais renvoyée
        ligne = self._une(self.SELECT_ETAGERE + " WHERE e.id = ? AND c.utilisateur_id = ?",
                          (etagere_id, utilisateur_id))
        # La ligne de la table devient un objet Etagere (avec ses méthodes)
        return Etagere(**ligne) if ligne else None

    def etageres_de(self, utilisateur_id):
        lignes = self.conn.execute(
            self.SELECT_ETAGERE + " WHERE c.utilisateur_id = ? ORDER BY e.nom COLLATE NOCASE",
            (utilisateur_id,)).fetchall()
        return [Etagere(**ligne) for ligne in lignes]   # une liste d'objets Etagere

    def creer_etagere(self, cave_id, nom, capacite):
        try:
            curseur = self.conn.execute(
                "INSERT INTO etagere (cave_id, nom, capacite) VALUES (?, ?, ?)",
                (cave_id, nom, capacite))
        except sqlite3.IntegrityError:   # R2 : UNIQUE (cave_id, nom)
            raise DonneesInvalides(f"Vous avez déjà une étagère nommée « {nom} ».") from None
        return curseur.lastrowid

    def modifier_etagere(self, etagere_id, nom, capacite):
        try:
            self.conn.execute("UPDATE etagere SET nom = ?, capacite = ? WHERE id = ?",
                              (nom, capacite, etagere_id))
        except sqlite3.IntegrityError:
            raise DonneesInvalides(f"Vous avez déjà une étagère nommée « {nom} ».") from None

    def supprimer_etagere(self, etagere_id):
        self.conn.execute("DELETE FROM etagere WHERE id = ?", (etagere_id,))

    def contenu_etagere(self, etagere_id):
        """Bouteilles en stock d'une étagère, avec les informations du vin."""
        # JOIN : on relie chaque bouteille à son vin pour afficher domaine, nom...
        return self._liste(
            """SELECT b.id, b.prix_achat, b.date_ajout,
                      v.id AS vin_id, v.domaine, v.nom, v.type, v.millesime, v.region
                 FROM bouteille b JOIN vin v ON v.id = b.vin_id
                WHERE b.etagere_id = ? AND b.statut = 'en_stock'
                ORDER BY v.domaine, v.nom, b.id""", (etagere_id,))

    # ==================================================================
    # VIN (référence partagée du catalogue)
    # ==================================================================
    def vin_existe(self, vin_id):
        return self._une("SELECT id FROM vin WHERE id = ?", (vin_id,)) is not None

    def trouver_vin_par_cle(self, cle_identite):
        # Sert à éviter les doublons : un vin avec la même clé existe-t-il déjà ?
        ligne = self._une("SELECT * FROM vin WHERE cle_identite = ?", (cle_identite,))
        return Vin(**ligne) if ligne else None

    def creer_vin(self, vin):
        """Enregistre un objet Vin (sans id) et lui donne son identifiant."""
        curseur = self.conn.execute(
            """INSERT INTO vin (domaine, nom, type, millesime, region, description, photo, cle_identite)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (vin.domaine, vin.nom, vin.type, vin.millesime, vin.region,
             vin.description, vin.photo, vin.cle_identite))
        vin.id = curseur.lastrowid       # l'objet reçoit le numéro donné par la base
        return vin

    def trouver_vin_avec_note(self, vin_id):
        """Le Vin avec sa note moyenne (None si aucune évaluation), ou None."""
        ligne = self._une(f"SELECT v.*, {NOTE_MOYENNE} AS note_moyenne FROM vin v WHERE v.id = ?",
                          (vin_id,))
        return Vin(**ligne) if ligne else None

    def rechercher_vins(self, texte, type_vin, tri, ordre):
        """Catalogue : une ligne par vin, avec sa moyenne et son nombre d'évaluations."""
        conditions, valeurs = clause_filtres(texte, type_vin)
        # S'il y a des conditions, on les colle avec AND après WHERE
        where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
        return self._liste(
            f"""SELECT v.*, {NOTE_MOYENNE} AS note_moyenne,
                       (SELECT COUNT(*) FROM evaluation e JOIN bouteille bn ON bn.id = e.bouteille_id
                         WHERE bn.vin_id = v.id) AS nb_evaluations
                  FROM vin v {where} {clause_tri(TRI_VINS, tri, ordre)}, v.id""", valeurs)

    # ==================================================================
    # BOUTEILLE (exemplaire physique, privé)
    # ==================================================================
    def trouver_bouteille(self, utilisateur_id, bouteille_id):
        """La bouteille SEULEMENT si elle appartient à cet utilisateur, sinon None (R1)."""
        ligne = self._une(
            """SELECT b.* FROM bouteille b JOIN cave c ON c.id = b.cave_id
                WHERE b.id = ? AND c.utilisateur_id = ?""", (bouteille_id, utilisateur_id))
        return Bouteille(**ligne) if ligne else None

    def creer_bouteille(self, bouteille):
        """Enregistre un objet Bouteille (sans id) et renvoie son identifiant."""
        curseur = self.conn.execute(
            """INSERT INTO bouteille (vin_id, cave_id, etagere_id, prix_achat, date_ajout, statut)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (bouteille.vin_id, bouteille.cave_id, bouteille.etagere_id,
             bouteille.prix_achat, bouteille.date_ajout, bouteille.statut))
        return curseur.lastrowid

    def enregistrer_bouteille(self, bouteille):
        """Enregistre l'état actuel d'un objet Bouteille (étagère, prix, statut, date de sortie)."""
        # Une seule méthode pour déplacer, changer le prix et archiver :
        # l'objet Bouteille a déjà changé en mémoire, ici on recopie son état dans la table.
        self.conn.execute(
            """UPDATE bouteille SET etagere_id = ?, prix_achat = ?, statut = ?, date_sortie = ?
                WHERE id = ?""",
            (bouteille.etagere_id, bouteille.prix_achat, bouteille.statut,
             bouteille.date_sortie, bouteille.id))

    def supprimer_bouteille(self, bouteille_id):
        self.conn.execute("DELETE FROM bouteille WHERE id = ?", (bouteille_id,))

    def bouteilles_en_stock_de(self, utilisateur_id):
        """Objets Bouteille en stock (pour les calculs du tableau de bord)."""
        lignes = self.conn.execute(
            """SELECT b.* FROM bouteille b JOIN cave c ON c.id = b.cave_id
                WHERE c.utilisateur_id = ? AND b.statut = 'en_stock'""",
            (utilisateur_id,)).fetchall()
        return [Bouteille(**ligne) for ligne in lignes]

    def exemplaires_du_vin(self, utilisateur_id, vin_id):
        """Mes exemplaires en stock d'un vin (jamais ceux des autres)."""
        return self._liste(
            """SELECT b.id AS bouteille_id, b.prix_achat, b.date_ajout, et.nom AS etagere
                 FROM bouteille b
                 JOIN cave c ON c.id = b.cave_id
                 JOIN etagere et ON et.id = b.etagere_id
                WHERE b.vin_id = ? AND c.utilisateur_id = ? AND b.statut = 'en_stock'
                ORDER BY b.id""", (vin_id, utilisateur_id))

    def stock(self, utilisateur_id, texte, type_vin, tri, ordre):
        """Stock de l'utilisateur : une ligne par exemplaire."""
        conditions, valeurs = clause_filtres(texte, type_vin)
        # Toujours : seulement CET utilisateur, seulement les bouteilles en stock
        conditions = ["c.utilisateur_id = ?", "b.statut = 'en_stock'"] + conditions
        # 4 tables reliées : la bouteille, son vin, sa cave (propriétaire) et son étagère
        return self._liste(
            f"""SELECT b.id AS bouteille_id, b.prix_achat, b.date_ajout,
                       b.etagere_id, et.nom AS etagere, v.id AS vin_id, v.domaine, v.nom,
                       v.type, v.millesime, v.region, {NOTE_MOYENNE} AS note_moyenne
                  FROM bouteille b
                  JOIN vin v ON v.id = b.vin_id
                  JOIN cave c ON c.id = b.cave_id
                  JOIN etagere et ON et.id = b.etagere_id
                 WHERE {" AND ".join(conditions)}
                 {clause_tri(TRI_STOCK, tri, ordre)}, b.id""", [utilisateur_id] + valeurs)

    # ==================================================================
    # EVALUATION
    # ==================================================================
    def creer_evaluation(self, evaluation):
        """Enregistre un objet Evaluation (sans id) et lui donne son identifiant."""
        curseur = self.conn.execute(
            "INSERT INTO evaluation (bouteille_id, note, commentaire) VALUES (?, ?, ?)",
            (evaluation.bouteille_id, evaluation.note, evaluation.commentaire))
        evaluation.id = curseur.lastrowid
        return evaluation

    def trouver_evaluation(self, utilisateur_id, evaluation_id):
        """L'évaluation SEULEMENT si l'utilisateur en est l'auteur, sinon None (R12)."""
        # On remonte évaluation -> bouteille -> cave -> utilisateur pour trouver l'auteur
        ligne = self._une(
            """SELECT e.* FROM evaluation e
                 JOIN bouteille b ON b.id = e.bouteille_id
                 JOIN cave c ON c.id = b.cave_id
                WHERE e.id = ? AND c.utilisateur_id = ?""", (evaluation_id, utilisateur_id))
        return Evaluation(**ligne) if ligne else None

    def enregistrer_evaluation(self, evaluation):
        self.conn.execute("UPDATE evaluation SET note = ?, commentaire = ? WHERE id = ?",
                          (evaluation.note, evaluation.commentaire, evaluation.id))

    def evaluations_du_vin(self, vin_id):
        """Évaluations partagées d'un vin. On donne l'identifiant de l'auteur,
        jamais le contenu de sa cave (confidentialité)."""
        return self._liste(
            """SELECT e.note, e.commentaire, b.date_sortie, u.identifiant AS auteur
                 FROM evaluation e
                 JOIN bouteille b ON b.id = e.bouteille_id
                 JOIN cave c ON c.id = b.cave_id
                 JOIN utilisateur u ON u.id = c.utilisateur_id
                WHERE b.vin_id = ?
                ORDER BY b.date_sortie DESC, e.id DESC""", (vin_id,))

    def historique(self, utilisateur_id, tri, ordre):
        """Mes bouteilles archivées avec ma note."""
        return self._liste(
            f"""SELECT b.id AS bouteille_id, b.date_sortie, b.prix_achat,
                       v.id AS vin_id, v.domaine, v.nom, v.type, v.millesime, v.region,
                       e.id AS evaluation_id, e.note, e.commentaire
                  FROM bouteille b
                  JOIN vin v ON v.id = b.vin_id
                  JOIN cave c ON c.id = b.cave_id
                  JOIN evaluation e ON e.bouteille_id = b.id
                 WHERE c.utilisateur_id = ? AND b.statut = 'archivee'
                 {clause_tri(TRI_HISTORIQUE, tri, ordre)}, b.id""", (utilisateur_id,))
