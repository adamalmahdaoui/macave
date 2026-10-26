"""app.py : couche WEB (routes Flask, sessions, réponses HTTP).

Rôle de cette couche : lire la requête, appeler un SERVICE, afficher le résultat.
Aucune règle de gestion ici : elles sont dans services.py et models.py.

Lancement :  python app.py   puis ouvrir http://127.0.0.1:5000
"""
import os
import secrets
import uuid
from functools import wraps
from pathlib import Path

from flask import (Flask, abort, flash, g, redirect, render_template,
                   request, session, url_for)

from db import CHEMIN_BASE, get_connection, init_db
from models import TYPES_VIN, AccesInterdit, DonneesInvalides, RegleMetier
from services import CatalogueService, CaveService, CompteService

EXTENSIONS_PHOTO = {".jpg", ".jpeg", ".png", ".webp"}

# (valeur envoyée dans l'URL, libellé affiché) : listes blanches des tris,
# elles correspondent aux dictionnaires TRI_* de services.py
CHOIX_TRI_VINS = [("domaine", "Domaine"), ("nom", "Nom"), ("type", "Type"),
                  ("millesime", "Millésime"), ("region", "Région"),
                  ("note", "Note communautaire")]
CHOIX_TRI_STOCK = CHOIX_TRI_VINS + [("prix_achat", "Prix d'achat")]
CHOIX_TRI_HISTORIQUE = [("date_sortie", "Date de sortie"),
                        ("note_personnelle", "Note personnelle"),
                        ("domaine", "Domaine"), ("nom", "Nom"),
                        ("millesime", "Millésime")]


def create_app(chemin_base=CHEMIN_BASE, config=None):
    """Fabrique de l'application ("application factory").

    Avantage : les tests peuvent créer une application avec une base temporaire.
    """
    app = Flask(__name__)
    app.config.update(
        BASE=chemin_base,
        # Pas de secret dans le dépôt : la clé vient d'une variable d'environnement.
        # Sinon on en génère une au hasard (les sessions sont alors perdues au redémarrage).
        SECRET_KEY=os.environ.get("MACAVE_SECRET_KEY") or secrets.token_hex(32),
        SESSION_COOKIE_SAMESITE="Lax",       # le cookie n'est pas envoyé par un autre site
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,  # photos : 2 Mo maximum
    )
    if config:
        app.config.update(config)

    # Création automatique de la base et des tables au démarrage
    conn_init = get_connection(app.config["BASE"])
    init_db(conn_init)
    conn_init.close()

    # ------------------------------------------------------------------
    # Connexion à la base : UNE par requête, fermée à la fin de la requête
    # ------------------------------------------------------------------
    def get_conn():
        if "conn" not in g:
            g.conn = get_connection(app.config["BASE"])
        return g.conn

    @app.teardown_appcontext
    def fermer_connexion(_erreur):
        conn = g.pop("conn", None)
        if conn is not None:
            conn.close()

    def comptes():
        return CompteService(get_conn())

    def cave():
        return CaveService(get_conn())

    def catalogue():
        return CatalogueService(get_conn())

    # ------------------------------------------------------------------
    # Session et contrôle d'accès (toujours côté SERVEUR)
    # ------------------------------------------------------------------
    @app.before_request
    def charger_utilisateur():
        """Avant chaque requête : retrouve l'utilisateur à partir de la session."""
        g.utilisateur = None
        if request.endpoint == "static":
            return
        utilisateur_id = session.get("utilisateur_id")
        if utilisateur_id is not None:
            try:
                g.utilisateur = comptes().obtenir(utilisateur_id)
            except AccesInterdit:
                session.clear()  # compte introuvable : session invalide

    def connexion_requise(vue):
        """Décorateur : protège une route. Fonctionne aussi pour un accès
        direct par URL (le navigateur n'a aucun moyen de contourner)."""
        @wraps(vue)
        def enveloppe(*args, **kwargs):
            if g.utilisateur is None:
                flash("Veuillez vous connecter pour accéder à cette page.", "warning")
                return redirect(url_for("connexion"))
            return vue(*args, **kwargs)
        return enveloppe

    def ouvrir_session(utilisateur):
        session.clear()  # évite de réutiliser une ancienne session
        session["utilisateur_id"] = utilisateur.id

    # ------------------------------------------------------------------
    # Outils
    # ------------------------------------------------------------------
    def executer(action):
        """Exécute une action métier. Retourne (résultat, erreur).

        Une erreur métier est affichée à l'utilisateur (message explicite).
        AccesInterdit n'est PAS attrapée ici : elle remonte au gestionnaire 404.
        """
        try:
            return action(), None
        except (DonneesInvalides, RegleMetier) as erreur:
            flash(str(erreur), "danger")
            return None, erreur

    def id_formulaire(nom):
        """Lit un identifiant dans le formulaire (entier uniquement)."""
        valeur = request.form.get(nom, "")
        if not (valeur.isascii() and valeur.isdigit()):
            raise DonneesInvalides("Sélection invalide.")
        return int(valeur)

    def filtres(tri_defaut, ordre_defaut="asc"):
        """Paramètres de recherche/tri lus dans l'URL (?q=...&type=...&tri=...&ordre=...)."""
        return (request.args.get("q", "").strip(),
                request.args.get("type", ""),
                request.args.get("tri", tri_defaut),
                request.args.get("ordre", ordre_defaut))

    def enregistrer_photo(fichier):
        """Enregistre la photo d'étiquette. Retourne le chemin relatif ou None."""
        if fichier is None or not fichier.filename:
            return None
        extension = os.path.splitext(fichier.filename)[1].lower()
        if extension not in EXTENSIONS_PHOTO:
            raise DonneesInvalides("Photo : formats acceptés .jpg, .jpeg, .png, .webp.")
        dossier = Path(app.static_folder) / "uploads"
        dossier.mkdir(parents=True, exist_ok=True)
        # Nom aléatoire : on ne fait jamais confiance au nom envoyé par l'utilisateur
        nom = uuid.uuid4().hex + extension
        fichier.save(dossier / nom)
        return "uploads/" + nom

    def supprimer_photo(chemin):
        if chemin:
            (Path(app.static_folder) / chemin).unlink(missing_ok=True)

    # ------------------------------------------------------------------
    # Affichage : filtres Jinja et variables communes aux templates
    # ------------------------------------------------------------------
    @app.template_filter("note_moyenne")
    def filtre_note_moyenne(valeur):
        """None devient "Non évalué" (jamais 0). 15.0 devient "15/20"."""
        if valeur is None:
            return "Non évalué"
        valeur = round(valeur, 1)
        texte = str(int(valeur)) if valeur == int(valeur) else str(valeur).replace(".", ",")
        return texte + "/20"

    @app.template_filter("millesime")
    def filtre_millesime(valeur):
        return "Sans millésime" if valeur is None else str(valeur)

    @app.template_filter("euros")
    def filtre_euros(valeur):
        return f"{valeur:.2f} €".replace(".", ",")

    @app.context_processor
    def variables_communes():
        return {"utilisateur": g.get("utilisateur"), "types_vin": TYPES_VIN,
                "choix_tri_vins": CHOIX_TRI_VINS, "choix_tri_stock": CHOIX_TRI_STOCK,
                "choix_tri_historique": CHOIX_TRI_HISTORIQUE}

    # ------------------------------------------------------------------
    # Pages d'erreur
    # ------------------------------------------------------------------
    @app.errorhandler(AccesInterdit)
    def acces_interdit(erreur):
        # 404 (et pas 403) : on ne révèle pas qu'un objet existe chez un autre utilisateur
        return render_template("erreur.html", code=404, message=str(erreur)), 404

    @app.errorhandler(404)
    def page_introuvable(_erreur):
        return render_template("erreur.html", code=404, message="Page introuvable."), 404

    @app.errorhandler(413)
    def fichier_trop_gros(_erreur):
        return render_template("erreur.html", code=413,
                               message="Fichier trop volumineux (2 Mo maximum)."), 413

    # ==================================================================
    # ROUTES : comptes
    # ==================================================================
    @app.route("/")
    def accueil():
        if g.utilisateur is None:
            return redirect(url_for("connexion"))
        return redirect(url_for("tableau_de_bord"))

    @app.route("/inscription", methods=["GET", "POST"])
    def inscription():
        if request.method == "POST":
            utilisateur, erreur = executer(lambda: comptes().creer_compte(
                request.form.get("identifiant"), request.form.get("email"),
                request.form.get("mot_de_passe")))
            if erreur is None:
                ouvrir_session(utilisateur)
                flash("Compte créé : bienvenue dans MaCave !", "success")
                return redirect(url_for("tableau_de_bord"))
            return render_template("inscription.html", valeurs=request.form), 400
        return render_template("inscription.html", valeurs={})

    @app.route("/connexion", methods=["GET", "POST"])
    def connexion():
        if request.method == "POST":
            utilisateur, erreur = executer(lambda: comptes().authentifier(
                request.form.get("identifiant"), request.form.get("mot_de_passe")))
            if erreur is None:
                ouvrir_session(utilisateur)
                return redirect(url_for("tableau_de_bord"))
            return render_template("connexion.html", valeurs=request.form), 400
        return render_template("connexion.html", valeurs={})

    @app.post("/deconnexion")
    def deconnexion():
        session.clear()
        flash("Vous êtes déconnecté.", "success")
        return redirect(url_for("connexion"))

    @app.route("/profil", methods=["GET", "POST"])
    @connexion_requise
    def profil():
        if request.method == "POST":
            _, erreur = executer(lambda: comptes().modifier_profil(
                g.utilisateur.id, request.form.get("email"),
                request.form.get("nouveau_mot_de_passe")))
            if erreur is None:
                flash("Profil mis à jour.", "success")
                return redirect(url_for("profil"))
            return render_template("profil.html", valeurs=request.form), 400
        return render_template("profil.html", valeurs={"email": g.utilisateur.email})

    # ==================================================================
    # ROUTES : tableau de bord et étagères
    # ==================================================================
    @app.get("/tableau-de-bord")
    @connexion_requise
    def tableau_de_bord():
        return render_template("tableau_de_bord.html",
                               bord=catalogue().tableau_de_bord(g.utilisateur.id))

    @app.get("/etageres")
    @connexion_requise
    def liste_etageres():
        return render_template("etageres.html", etageres=cave().etageres_de(g.utilisateur.id))

    @app.post("/etageres")
    @connexion_requise
    def creer_etagere():
        etagere, erreur = executer(lambda: cave().creer_etagere(
            g.utilisateur.id, request.form.get("nom"), request.form.get("capacite")))
        if erreur is None:
            flash(f"Étagère « {etagere.nom} » créée.", "success")
        return redirect(url_for("liste_etageres"))

    @app.get("/etageres/<int:etagere_id>")
    @connexion_requise
    def page_etagere(etagere_id):
        # Si l'étagère n'est pas à l'utilisateur : AccesInterdit, donc page 404
        etagere, bouteilles = cave().contenu_etagere(g.utilisateur.id, etagere_id)
        autres = [e for e in cave().etageres_de(g.utilisateur.id) if e.id != etagere_id]
        return render_template("etagere.html", etagere=etagere, bouteilles=bouteilles,
                               autres_etageres=autres, vins=catalogue().rechercher_vins())

    @app.post("/etageres/<int:etagere_id>/modifier")
    @connexion_requise
    def modifier_etagere(etagere_id):
        _, erreur = executer(lambda: cave().modifier_etagere(
            g.utilisateur.id, etagere_id, request.form.get("nom"), request.form.get("capacite")))
        if erreur is None:
            flash("Étagère modifiée.", "success")
        return redirect(url_for("page_etagere", etagere_id=etagere_id))

    @app.post("/etageres/<int:etagere_id>/supprimer")
    @connexion_requise
    def supprimer_etagere(etagere_id):
        _, erreur = executer(lambda: cave().supprimer_etagere(g.utilisateur.id, etagere_id))
        if erreur is None:
            flash("Étagère supprimée.", "success")
            return redirect(url_for("liste_etageres"))
        return redirect(url_for("page_etagere", etagere_id=etagere_id))

    # ==================================================================
    # ROUTES : bouteilles
    # ==================================================================
    @app.post("/bouteilles/ajouter")
    @connexion_requise
    def ajouter_bouteilles():
        ids, erreur = executer(lambda: cave().ajouter_bouteilles(
            g.utilisateur.id, id_formulaire("etagere_id"), id_formulaire("vin_id"),
            request.form.get("quantite"), request.form.get("prix_achat")))
        # Destination fixe (jamais une adresse venant du formulaire)
        etagere_id = request.form.get("etagere_id", "")
        vin_id = request.form.get("vin_id", "")
        if erreur is None:
            flash(f"{len(ids)} bouteille(s) ajoutée(s).", "success")
        if request.form.get("depuis") == "vin" and vin_id.isdigit():
            return redirect(url_for("fiche_vin", vin_id=int(vin_id)))
        if etagere_id.isdigit():
            return redirect(url_for("page_etagere", etagere_id=int(etagere_id)))
        return redirect(url_for("liste_etageres"))

    def retour_apres_action():
        """Revient à la page d'où vient le formulaire : une étagère ou le stock.
        La destination est construite ici, jamais copiée depuis le formulaire."""
        origine = request.form.get("etagere_origine", "")
        if origine.isascii() and origine.isdigit():
            return redirect(url_for("page_etagere", etagere_id=int(origine)))
        return redirect(url_for("page_stock"))

    @app.post("/bouteilles/<int:bouteille_id>/deplacer")
    @connexion_requise
    def deplacer_bouteille(bouteille_id):
        _, erreur = executer(lambda: cave().deplacer_bouteille(
            g.utilisateur.id, bouteille_id, id_formulaire("etagere_id")))
        if erreur is None:
            flash("Bouteille déplacée.", "success")
        return retour_apres_action()

    @app.post("/bouteilles/<int:bouteille_id>/prix")
    @connexion_requise
    def modifier_prix_bouteille(bouteille_id):
        _, erreur = executer(lambda: cave().modifier_prix_bouteille(
            g.utilisateur.id, bouteille_id, request.form.get("prix_achat")))
        if erreur is None:
            flash("Prix d'achat modifié.", "success")
        return retour_apres_action()

    @app.post("/bouteilles/<int:bouteille_id>/retirer")
    @connexion_requise
    def retirer_bouteille(bouteille_id):
        _, erreur = executer(lambda: cave().retirer_bouteille(g.utilisateur.id, bouteille_id))
        if erreur is None:
            flash("Bouteille retirée définitivement.", "success")
        return retour_apres_action()

    @app.post("/bouteilles/<int:bouteille_id>/archiver")
    @connexion_requise
    def archiver_bouteille(bouteille_id):
        _, erreur = executer(lambda: cave().archiver_bouteille(
            g.utilisateur.id, bouteille_id, request.form.get("note"),
            request.form.get("commentaire")))
        if erreur is None:
            flash("Bouteille archivée et évaluation enregistrée.", "success")
            return redirect(url_for("page_historique"))
        return retour_apres_action()

    @app.post("/evaluations/<int:evaluation_id>/modifier")
    @connexion_requise
    def modifier_evaluation(evaluation_id):
        _, erreur = executer(lambda: cave().modifier_evaluation(
            g.utilisateur.id, evaluation_id, request.form.get("note"),
            request.form.get("commentaire")))
        if erreur is None:
            flash("Évaluation modifiée.", "success")
        return redirect(url_for("page_historique"))

    # ==================================================================
    # ROUTES : consultation (stock, catalogue, fiches, historique)
    # ==================================================================
    @app.get("/stock")
    @connexion_requise
    def page_stock():
        q, type_vin, tri, ordre = filtres("nom")
        lignes, erreur = executer(lambda: catalogue().stock_de(
            g.utilisateur.id, q, type_vin or None, tri, ordre))
        return render_template("stock.html", bouteilles=lignes or [], q=q,
                               type_vin=type_vin, tri=tri, ordre=ordre,
                               etageres=cave().etageres_de(g.utilisateur.id))

    @app.get("/catalogue")
    @connexion_requise
    def page_catalogue():
        q, type_vin, tri, ordre = filtres("nom")
        lignes, erreur = executer(lambda: catalogue().rechercher_vins(
            q, type_vin or None, tri, ordre))
        return render_template("catalogue.html", vins=lignes or [], q=q,
                               type_vin=type_vin, tri=tri, ordre=ordre)

    @app.route("/vins/nouveau", methods=["GET", "POST"])
    @connexion_requise
    def nouveau_vin():
        if request.method == "POST":
            chemin_photo = None
            try:
                chemin_photo = enregistrer_photo(request.files.get("photo"))
                vin = catalogue().creer_ou_trouver_vin(
                    request.form.get("domaine"), request.form.get("nom"),
                    request.form.get("type"), request.form.get("millesime"),
                    request.form.get("region"), request.form.get("description"),
                    chemin_photo)
            except DonneesInvalides as erreur:
                supprimer_photo(chemin_photo)
                flash(str(erreur), "danger")
                return render_template("vin_nouveau.html", valeurs=request.form), 400
            if chemin_photo and vin.photo != chemin_photo:
                supprimer_photo(chemin_photo)  # la référence existait déjà : photo inutile
            flash("Référence enregistrée (si elle existait déjà, elle a été réutilisée).", "success")
            return redirect(url_for("fiche_vin", vin_id=vin.id))
        return render_template("vin_nouveau.html", valeurs={})

    @app.get("/vins/<int:vin_id>")
    @connexion_requise
    def fiche_vin(vin_id):
        try:
            fiche = catalogue().fiche_vin(vin_id, g.utilisateur.id)
        except DonneesInvalides:
            abort(404)
        return render_template("vin.html", fiche=fiche,
                               etageres=cave().etageres_de(g.utilisateur.id))

    @app.get("/historique")
    @connexion_requise
    def page_historique():
        _, _, tri, ordre = filtres("date_sortie", "desc")
        lignes, erreur = executer(lambda: catalogue().historique(g.utilisateur.id, tri, ordre))
        return render_template("historique.html", degustations=lignes or [],
                               tri=tri, ordre=ordre)

    return app


if __name__ == "__main__":
    # debug=False : le mode debug de Flask permet d'exécuter du code à distance,
    # il ne doit pas être activé par défaut.
    create_app().run(host="127.0.0.1", port=5000, debug=False)
