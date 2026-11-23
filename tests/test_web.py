"""Tests de la couche web : contrôle d'accès par URL et affichage des pages.

Flask fournit un "client de test" : un faux navigateur qui envoie des
requêtes à l'application sans lancer de serveur.
"""
import pytest

from app import app


@pytest.fixture
def client(tmp_path):
    # On remplace le fichier de la base par un fichier temporaire, propre à ce test
    app.config.update(BASE=tmp_path / "test.db", TESTING=True, SECRET_KEY="test")
    # test_client() : le faux navigateur (client.get = ouvrir une page, client.post = envoyer un formulaire)
    return app.test_client()


def inscrire(client, identifiant):
    # Remplit et envoie le formulaire d'inscription : le compte est créé et connecté
    return client.post("/inscription", data={
        "identifiant": identifiant, "email": f"{identifiant}@exemple.fr",
        "mot_de_passe": "motdepasse1"})


# Sans être connecté, une page privée renvoie vers la page de connexion
def test_page_privee_sans_connexion_redirige_vers_la_connexion(client):
    reponse = client.get("/stock")
    assert reponse.status_code == 302                          # 302 = redirection
    assert "/connexion" in reponse.headers["Location"]         # ... vers la connexion


# R1 côté web : taper à la main l'adresse de l'étagère d'Alice ne marche pas pour Bob
def test_acces_direct_a_l_etagere_d_un_autre_utilisateur_refuse(client):
    inscrire(client, "alice")
    client.post("/etageres", data={"nom": "Rouges", "capacite": "10"})   # étagère n°1
    client.post("/deconnexion")

    inscrire(client, "bob")
    assert client.get("/etageres/1").status_code == 404            # étagère d'Alice
    assert client.post("/etageres/1/supprimer").status_code == 404 # ni la voir, ni la supprimer


# Chaque page du site s'affiche sans erreur (code 200 = page affichée)
def test_toutes_les_pages_s_affichent(client):
    # On prépare un peu de données : un compte, une étagère, un vin, 5 bouteilles
    inscrire(client, "alice")
    client.post("/etageres", data={"nom": "Rouges", "capacite": "10"})
    client.post("/vins/nouveau", data={
        "domaine": "Château Montelena", "nom": "Cabernet Sauvignon",
        "type": "rouge", "millesime": "1967", "region": "Californie"})
    client.post("/bouteilles/ajouter", data={
        "etagere_id": "1", "vin_id": "1", "quantite": "5", "prix_achat": "45"})
    for adresse in ["/tableau-de-bord", "/etageres", "/etageres/1", "/stock",
                    "/catalogue", "/vins/1", "/historique", "/profil"]:
        # le 2e élément après la virgule : texte affiché si le test échoue
        assert client.get(adresse).status_code == 200, adresse


# Scénario du sujet vu dans la page : message clair et aucune bouteille ajoutée
def test_refus_de_capacite_affiche_un_message_explicite(client):
    inscrire(client, "alice")
    client.post("/etageres", data={"nom": "Rouges", "capacite": "10"})
    client.post("/vins/nouveau", data={
        "domaine": "D", "nom": "N", "type": "rouge", "millesime": "", "region": "R"})
    client.post("/bouteilles/ajouter", data={
        "etagere_id": "1", "vin_id": "1", "quantite": "5", "prix_achat": "10"})   # 5/10
    # follow_redirects=True : on suit la redirection pour lire la page finale
    reponse = client.post("/bouteilles/ajouter", follow_redirects=True, data={
        "etagere_id": "1", "vin_id": "1", "quantite": "6", "prix_achat": "10"})   # 5 + 6 > 10
    assert "Capacité dépassée" in reponse.get_data(as_text=True)    # message rouge affiché
    assert "5 / 10 bouteilles" in reponse.get_data(as_text=True)    # aucun ajout partiel
