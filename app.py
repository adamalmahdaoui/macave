"""app.py : couche WEB (routes Flask, sessions, messages affichés).

Le rôle de chaque route est toujours le même :
    1. lire le formulaire ou l'URL ;
    2. appeler une méthode d'un service (services.py) ;
    3. afficher une page ou rediriger, avec un message.
Aucune règle de gestion ici : elles sont dans models.py et services.py.

Lancement :  python app.py   puis ouvrir http://127.0.0.1:5000
"""
import os
import secrets          # pour tirer une clé secrète au hasard
import uuid             # pour donner un nom au hasard aux photos
from functools import wraps
from pathlib import Path

# Les outils de Flask : request = la demande reçue, session = le cookie de connexion,
# flash = message affiché sur la page suivante, redirect = envoyer vers une autre adresse
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for

from models import TYPES_VIN, AccesInterdit, DonneesInvalides, RegleMetier
from persistance import CHEMIN_BASE, BaseDeDonnees
from services import CatalogueService, CaveService, CompteService

# Création du site et de ses réglages
app = Flask(__name__)
app.config.update(
    BASE=CHEMIN_BASE,                    # fichier SQLite (les tests le remplacent)
    # Pas de secret dans le dépôt : la clé vient d'une variable d'environnement,
    # sinon elle est tirée au hasard (les sessions sont perdues au redémarrage).
    SECRET_KEY=os.environ.get("MACAVE_SECRET_KEY") or secrets.token_hex(32),
    SESSION_COOKIE_SAMESITE="Lax",       # le cookie n'est pas envoyé depuis un autre site
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,  # photo : 2 Mo maximum
)

EXTENSIONS_PHOTO = {".jpg", ".jpeg", ".png", ".webp"}   # formats de photo acceptés

# Choix de tri proposés dans les pages : (valeur dans l'URL, libellé affiché).
# Les valeurs correspondent aux dictionnaires TRI_... de persistance.py.
CHOIX_TRI_VINS = [("domaine", "Domaine"), ("nom", "Nom"), ("type", "Type"),
                  ("millesime", "Millésime"), ("region", "Région"),
                  ("note", "Note communautaire")]
CHOIX_TRI_STOCK = CHOIX_TRI_VINS + [("prix_achat", "Prix d'achat")]
CHOIX_TRI_HISTORIQUE = [("date_sortie", "Date de sortie"), ("note_personnelle", "Note personnelle"),
                        ("domaine", "Domaine"), ("nom", "Nom"), ("millesime", "Millésime")]


# ======================================================================
# Base de données : une connexion par requête, fermée à la fin de la requête
# ======================================================================
def bd():
    """Renvoie la BaseDeDonnees de la requête en cours (créée au premier appel).

    "g" est un objet de Flask qui ne vit que le temps d'une requête.
    La base et ses tables sont créées automatiquement si elles n'existent pas.
    """
    if "bd" not in g:
        g.bd = BaseDeDonnees(app.config["BASE"])
    return g.bd


# Flask appelle cette fonction à la fin de chaque requête : on ferme la base
@app.teardown_appcontext
def fermer_base(_erreur):
    base = g.pop("bd", None)
    if base is not None:
        base.fermer()


# Trois raccourcis : chaque service reçoit la base de la requête en cours.
# Exemple dans une route : cave().ajouter_bouteilles(...)
def comptes():
    return CompteService(bd())


def cave():
    return CaveService(bd())


def catalogue():
    return CatalogueService(bd())


# ======================================================================
# Session et contrôle d'accès (toujours vérifiés côté SERVEUR)
# ======================================================================
# @app.before_request : Flask exécute cette fonction AVANT chaque page
@app.before_request
def charger_utilisateur():
    """Avant chaque requête : retrouve l'utilisateur connecté grâce à la session."""
    g.utilisateur = None                       # par défaut : personne n'est connecté
    if request.endpoint == "static":           # inutile pour les fichiers CSS et images
        return
    utilisateur_id = session.get("utilisateur_id")   # rangé dans le cookie à la connexion
    if utilisateur_id is not None:
        try:
            g.utilisateur = comptes().obtenir(utilisateur_id)
        except AccesInterdit:
            session.clear()   # compte supprimé : session invalide


def connexion_requise(vue):
    """Décorateur : une route marquée @connexion_requise redirige vers la page
    de connexion si personne n'est connecté (même en tapant l'URL à la main)."""
    # "verifier" remplace la route : elle vérifie d'abord, puis appelle la vraie route
    @wraps(vue)
    def verifier(*args, **kwargs):
        if g.utilisateur is None:
            flash("Veuillez vous connecter pour accéder à cette page.", "warning")
            return redirect(url_for("connexion"))
        return vue(*args, **kwargs)
    return verifier


def ouvrir_session(utilisateur):
    session.clear()                            # on part d'une session propre
    session["utilisateur_id"] = utilisateur.id # le site se souviendra de cet utilisateur


# ======================================================================
# Petits outils
# ======================================================================
def id_formulaire(nom):
    """Lit un identifiant (nombre entier) dans le formulaire."""
    valeur = request.form.get(nom, "")
    if not (valeur.isascii() and valeur.isdigit()):
        raise DonneesInvalides("Sélection invalide.")
    return int(valeur)


def lire_filtres(tri_defaut, ordre_defaut="asc"):
    """Recherche et tri lus dans l'URL : ?q=...&type=...&tri=...&ordre=..."""
    # request.args = ce qui suit le "?" dans l'adresse
    return (request.args.get("q", "").strip(), request.args.get("type", ""),
            request.args.get("tri", tri_defaut), request.args.get("ordre", ordre_defaut))


def enregistrer_photo(fichier):
    """Enregistre la photo d'étiquette dans static/uploads. Renvoie son chemin ou None."""
    if fichier is None or not fichier.filename:     # pas de photo : rien à faire
        return None
    extension = os.path.splitext(fichier.filename)[1].lower()   # ex : ".jpg"
    if extension not in EXTENSIONS_PHOTO:
        raise DonneesInvalides("Photo : formats acceptés .jpg, .jpeg, .png, .webp.")
    dossier = Path(app.static_folder) / "uploads"
    dossier.mkdir(parents=True, exist_ok=True)      # crée le dossier s'il n'existe pas
    nom = uuid.uuid4().hex + extension   # nom au hasard : jamais celui envoyé par l'utilisateur
    fichier.save(dossier / nom)
    return "uploads/" + nom


def supprimer_photo(chemin):
    if chemin:
        (Path(app.static_folder) / chemin).unlink(missing_ok=True)


def retour_apres_action():
    """Revient sur l'étagère d'où vient le formulaire, sinon sur la page du stock."""
    # L'adresse est construite ici avec url_for, jamais copiée depuis le formulaire
    origine = request.form.get("etagere_origine", "")
    if origine.isascii() and origine.isdigit():
        return redirect(url_for("page_etagere", etagere_id=int(origine)))
    return redirect(url_for("page_stock"))


# ======================================================================
# Affichage : filtres utilisables dans les templates ({{ valeur | euros }})
# ======================================================================
@app.template_filter("note_moyenne")
def filtre_note_moyenne(valeur):
    """None devient "Non évalué" (jamais 0) ; 15.0 devient "15/20"."""
    if valeur is None:
        return "Non évalué"
    valeur = round(valeur, 1)
    # 15.0 s'affiche "15" ; 14.5 s'affiche "14,5" (virgule à la française)
    texte = str(int(valeur)) if valeur == int(valeur) else str(valeur).replace(".", ",")
    return texte + "/20"


@app.template_filter("millesime")
def filtre_millesime(valeur):
    return "Sans millésime" if valeur is None else str(valeur)


@app.template_filter("euros")
def filtre_euros(valeur):
    return f"{valeur:.2f} €".replace(".", ",")      # 45.5 -> "45,50 €"


@app.context_processor
def variables_communes():
    """Variables disponibles dans TOUS les templates."""
    return {"utilisateur": g.get("utilisateur"), "types_vin": TYPES_VIN,
            "choix_tri_vins": CHOIX_TRI_VINS, "choix_tri_stock": CHOIX_TRI_STOCK,
            "choix_tri_historique": CHOIX_TRI_HISTORIQUE}


# ======================================================================
# Pages d'erreur
# ======================================================================
# Aucune route n'attrape AccesInterdit : elle remonte jusqu'ici et devient une page 404
@app.errorhandler(AccesInterdit)
def acces_interdit(erreur):
    # 404 (et pas 403) : on ne révèle pas qu'un objet existe chez un autre utilisateur
    return render_template("erreur.html", code=404, message=str(erreur)), 404


@app.errorhandler(404)
def page_introuvable(_erreur):
    return render_template("erreur.html", code=404, message="Page introuvable."), 404


@app.errorhandler(413)
def fichier_trop_gros(_erreur):
    # 413 : Flask refuse un envoi plus gros que MAX_CONTENT_LENGTH (2 Mo)
    return render_template("erreur.html", code=413,
                           message="Fichier trop volumineux (2 Mo maximum)."), 413


# ======================================================================
# ROUTES : comptes
# @app.route("/adresse") relie une adresse du site à la fonction juste en dessous.
# GET = afficher une page ; POST = recevoir un formulaire envoyé.
# ======================================================================
@app.route("/")
def accueil():
    if g.utilisateur is None:
        return redirect(url_for("connexion"))
    return redirect(url_for("tableau_de_bord"))


@app.route("/inscription", methods=["GET", "POST"])
def inscription():
    if request.method == "GET":                    # on affiche le formulaire vide
        return render_template("inscription.html", valeurs={})
    # POST : le formulaire a été envoyé
    try:
        utilisateur = comptes().creer_compte(request.form.get("identifiant"),
                                             request.form.get("email"),
                                             request.form.get("mot_de_passe"))
    except DonneesInvalides as erreur:
        # Message rouge, et on réaffiche ce qui avait été tapé
        flash(str(erreur), "danger")
        return render_template("inscription.html", valeurs=request.form), 400
    ouvrir_session(utilisateur)
    flash("Compte créé : bienvenue dans MaCave !", "success")
    return redirect(url_for("tableau_de_bord"))


@app.route("/connexion", methods=["GET", "POST"])
def connexion():
    if request.method == "GET":
        return render_template("connexion.html", valeurs={})
    try:
        utilisateur = comptes().authentifier(request.form.get("identifiant"),
                                             request.form.get("mot_de_passe"))
    except DonneesInvalides as erreur:             # mauvais identifiant ou mot de passe
        flash(str(erreur), "danger")
        return render_template("connexion.html", valeurs=request.form), 400
    ouvrir_session(utilisateur)
    return redirect(url_for("tableau_de_bord"))


@app.post("/deconnexion")
def deconnexion():
    session.clear()                                # le site oublie l'utilisateur
    flash("Vous êtes déconnecté.", "success")
    return redirect(url_for("connexion"))


@app.route("/profil", methods=["GET", "POST"])
@connexion_requise
def profil():
    if request.method == "GET":
        return render_template("profil.html", valeurs={"email": g.utilisateur.email})
    try:
        comptes().modifier_profil(g.utilisateur.id, request.form.get("email"),
                                  request.form.get("nouveau_mot_de_passe"))
    except DonneesInvalides as erreur:
        flash(str(erreur), "danger")
        return render_template("profil.html", valeurs=request.form), 400
    flash("Profil mis à jour.", "success")
    return redirect(url_for("profil"))


# ======================================================================
# ROUTES : tableau de bord et étagères
# @connexion_requise : il faut être connecté pour voir ces pages.
# g.utilisateur.id : l'identifiant de l'utilisateur connecté, donné à chaque service.
# ======================================================================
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
    try:
        etagere = cave().creer_etagere(g.utilisateur.id, request.form.get("nom"),
                                       request.form.get("capacite"))
        flash(f"Étagère « {etagere.nom} » créée.", "success")
    except DonneesInvalides as erreur:             # nom déjà pris, capacité invalide...
        flash(str(erreur), "danger")
    return redirect(url_for("liste_etageres"))


@app.get("/etageres/<int:etagere_id>")             # <int:...> : le nombre dans l'adresse
@connexion_requise
def page_etagere(etagere_id):
    # Étagère d'un autre utilisateur : AccesInterdit, donc page 404
    etagere, bouteilles = cave().contenu_etagere(g.utilisateur.id, etagere_id)
    # Les autres étagères servent au menu « Déplacer », les vins au formulaire « Ajouter »
    autres = [e for e in cave().etageres_de(g.utilisateur.id) if e.id != etagere_id]
    return render_template("etagere.html", etagere=etagere, bouteilles=bouteilles,
                           autres_etageres=autres, vins=catalogue().rechercher_vins())


@app.post("/etageres/<int:etagere_id>/modifier")
@connexion_requise
def modifier_etagere(etagere_id):
    try:
        cave().modifier_etagere(g.utilisateur.id, etagere_id, request.form.get("nom"),
                                request.form.get("capacite"))
        flash("Étagère modifiée.", "success")
    except (DonneesInvalides, RegleMetier) as erreur:   # ex : capacité sous l'occupation (R4)
        flash(str(erreur), "danger")
    return redirect(url_for("page_etagere", etagere_id=etagere_id))


@app.post("/etageres/<int:etagere_id>/supprimer")
@connexion_requise
def supprimer_etagere(etagere_id):
    try:
        cave().supprimer_etagere(g.utilisateur.id, etagere_id)
    except RegleMetier as erreur:          # R5 : étagère non vide
        flash(str(erreur), "danger")
        return redirect(url_for("page_etagere", etagere_id=etagere_id))
    flash("Étagère supprimée.", "success")
    return redirect(url_for("liste_etageres"))


# ======================================================================
# ROUTES : bouteilles et évaluations
# Même schéma partout : try -> appeler le service -> message vert ;
# except -> message rouge avec le texte de l'erreur.
# ======================================================================
@app.post("/bouteilles/ajouter")
@connexion_requise
def ajouter_bouteilles():
    try:
        ids = cave().ajouter_bouteilles(g.utilisateur.id, id_formulaire("etagere_id"),
                                        id_formulaire("vin_id"), request.form.get("quantite"),
                                        request.form.get("prix_achat"))
        flash(f"{len(ids)} bouteille(s) ajoutée(s).", "success")
    except (DonneesInvalides, RegleMetier) as erreur:   # ex : capacité dépassée
        flash(str(erreur), "danger")
    # On revient sur la fiche du vin ou sur l'étagère, selon la page d'origine
    etagere_id, vin_id = request.form.get("etagere_id", ""), request.form.get("vin_id", "")
    if request.form.get("depuis") == "vin" and vin_id.isdigit():
        return redirect(url_for("fiche_vin", vin_id=int(vin_id)))
    if etagere_id.isdigit():
        return redirect(url_for("page_etagere", etagere_id=int(etagere_id)))
    return redirect(url_for("liste_etageres"))


@app.post("/bouteilles/<int:bouteille_id>/deplacer")
@connexion_requise
def deplacer_bouteille(bouteille_id):
    try:
        cave().deplacer_bouteille(g.utilisateur.id, bouteille_id, id_formulaire("etagere_id"))
        flash("Bouteille déplacée.", "success")
    except (DonneesInvalides, RegleMetier) as erreur:   # ex : étagère pleine (R7)
        flash(str(erreur), "danger")
    return retour_apres_action()


@app.post("/bouteilles/<int:bouteille_id>/prix")
@connexion_requise
def modifier_prix_bouteille(bouteille_id):
    try:
        cave().modifier_prix_bouteille(g.utilisateur.id, bouteille_id,
                                       request.form.get("prix_achat"))
        flash("Prix d'achat modifié.", "success")
    except (DonneesInvalides, RegleMetier) as erreur:
        flash(str(erreur), "danger")
    return retour_apres_action()


@app.post("/bouteilles/<int:bouteille_id>/retirer")
@connexion_requise
def retirer_bouteille(bouteille_id):
    try:
        cave().retirer_bouteille(g.utilisateur.id, bouteille_id)
        flash("Bouteille retirée définitivement.", "success")
    except RegleMetier as erreur:                  # bouteille déjà archivée (R8)
        flash(str(erreur), "danger")
    return retour_apres_action()


@app.post("/bouteilles/<int:bouteille_id>/archiver")
@connexion_requise
def archiver_bouteille(bouteille_id):
    try:
        cave().archiver_bouteille(g.utilisateur.id, bouteille_id, request.form.get("note"),
                                  request.form.get("commentaire"))
    except (DonneesInvalides, RegleMetier) as erreur:   # note invalide, déjà archivée
        flash(str(erreur), "danger")
        return retour_apres_action()
    flash("Bouteille archivée et évaluation enregistrée.", "success")
    return redirect(url_for("page_historique"))


@app.post("/evaluations/<int:evaluation_id>/modifier")
@connexion_requise
def modifier_evaluation(evaluation_id):
    try:
        cave().modifier_evaluation(g.utilisateur.id, evaluation_id, request.form.get("note"),
                                   request.form.get("commentaire"))
        flash("Évaluation modifiée.", "success")
    except DonneesInvalides as erreur:
        flash(str(erreur), "danger")
    return redirect(url_for("page_historique"))


# ======================================================================
# ROUTES : consultation (stock, catalogue, fiche d'un vin, historique)
# ======================================================================
@app.get("/stock")
@connexion_requise
def page_stock():
    q, type_vin, tri, ordre = lire_filtres("nom")      # recherche et tri lus dans l'URL
    try:
        bouteilles = catalogue().stock_de(g.utilisateur.id, q, type_vin, tri, ordre)
    except DonneesInvalides as erreur:      # tri ou type inconnu dans l'URL
        flash(str(erreur), "danger")
        bouteilles = []
    return render_template("stock.html", bouteilles=bouteilles, q=q, type_vin=type_vin,
                           tri=tri, ordre=ordre, etageres=cave().etageres_de(g.utilisateur.id))


@app.get("/catalogue")
@connexion_requise
def page_catalogue():
    q, type_vin, tri, ordre = lire_filtres("nom")
    try:
        vins = catalogue().rechercher_vins(q, type_vin, tri, ordre)
    except DonneesInvalides as erreur:
        flash(str(erreur), "danger")
        vins = []
    return render_template("catalogue.html", vins=vins, q=q, type_vin=type_vin,
                           tri=tri, ordre=ordre)


@app.route("/vins/nouveau", methods=["GET", "POST"])
@connexion_requise
def nouveau_vin():
    if request.method == "GET":
        return render_template("vin_nouveau.html", valeurs={})
    chemin_photo = None
    try:
        # 1. La photo d'abord (si elle existe), puis 2. le vin
        chemin_photo = enregistrer_photo(request.files.get("photo"))
        vin = catalogue().creer_ou_trouver_vin(
            request.form.get("domaine"), request.form.get("nom"), request.form.get("type"),
            request.form.get("millesime"), request.form.get("region"),
            request.form.get("description"), chemin_photo)
    except DonneesInvalides as erreur:
        supprimer_photo(chemin_photo)               # le vin est refusé : on efface la photo
        flash(str(erreur), "danger")
        return render_template("vin_nouveau.html", valeurs=request.form), 400
    if chemin_photo and vin.photo != chemin_photo:
        supprimer_photo(chemin_photo)       # la référence existait déjà : photo inutile
    flash("Référence enregistrée (si elle existait déjà, elle a été réutilisée).", "success")
    return redirect(url_for("fiche_vin", vin_id=vin.id))


@app.get("/vins/<int:vin_id>")
@connexion_requise
def fiche_vin(vin_id):
    try:
        fiche = catalogue().fiche_vin(vin_id, g.utilisateur.id)
    except DonneesInvalides:
        abort(404)                                  # vin inexistant : page 404
    return render_template("vin.html", fiche=fiche, etageres=cave().etageres_de(g.utilisateur.id))


@app.get("/historique")
@connexion_requise
def page_historique():
    _, _, tri, ordre = lire_filtres("date_sortie", "desc")   # "_" : valeurs ignorées
    try:
        degustations = catalogue().historique(g.utilisateur.id, tri, ordre)
    except DonneesInvalides as erreur:
        flash(str(erreur), "danger")
        degustations = []
    return render_template("historique.html", degustations=degustations, tri=tri, ordre=ordre)


# Ces lignes ne s'exécutent que si on lance "python app.py" (pas pendant les tests)
if __name__ == "__main__":
    # debug=False : le mode debug de Flask permet d'exécuter du code à distance
    app.run(host="127.0.0.1", port=5000, debug=False)
