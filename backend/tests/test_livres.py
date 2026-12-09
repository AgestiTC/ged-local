"""
Livres audio — reconnaître un livre d'après son chemin (plan `docs/plan-livres-audio.md`, étape 1).
Fonctions pures, données FICTIVES (auteurs et titres inventés).
"""

from services.rangement import livres
from services.rangement.livres import lire, numeroter
from services.rangement.musique import Piste

B = "Livres Audio"


def _pistes(*dossiers: str, n: int = 2, taille: int = 10) -> list[Piste]:
    return [Piste(f"{d}/{i:02d}.mp3", taille) for d in dossiers for i in range(1, n + 1)]


# --------------------------------------------------------------------------- #
# Un chemin → un livre                                                          #
# --------------------------------------------------------------------------- #
def test_auteur_titre_simples():
    lu = lire(f"{B}/Paul Durand/Paul Durand - Le phare des brumes")
    assert (lu.auteur, lu.titre, lu.cycle, lu.numero, lu.disque) == ("Paul Durand", "Le phare des brumes", "", None, None)
    assert lu.confiance >= livres.DOUTEUX


def test_etiquettes_de_telechargement_retirees():
    for nom in ("[Audio Livre] Paul Durand - Le phare des brumes - sKa [mp3][192]",
                "Livre audio - Paul Durand - Le phare des brumes (2008, Mp3 en 64 Kbps)",
                "Paul Durand - Le phare des brumes - Lu par Jean Voix - Livraphone",
                "Paul Durand - Le phare des brumes [FR.MP3.128.ANKY]"):
        assert lire(f"{B}/Paul Durand/{nom}").titre == "Le phare des brumes", nom


def test_auteur_ecrit_a_l_envers_ou_colle():
    assert lire(f"{B}/Paul Durand/Audio-Durand Paul-Le phare des brumes").titre == "Le phare des brumes"
    assert lire(f"{B}/Paul Durand/Le phare des brumes de Paul Durand [mp3]").titre == "Le phare des brumes"
    assert lire(f"{B}/Paul Durand/une nuit blanche DURAND").titre == "une nuit blanche"


def test_un_mot_du_titre_n_est_pas_pris_pour_l_auteur():
    assert lire(f"{B}/Annie Lebrun/Annie Lebrun L'étrangère de Lisbonne").titre == "L'étrangère de Lisbonne"


def test_numero_dans_le_cycle():
    lu = lire(f"{B}/Paul Durand/14 Paul Durand - Lumière froide")
    assert (lu.numero, lu.titre) == (14, "Lumière froide")
    lu = lire(f"{B}/Paul Durand/Les Gardiens/T2 - La porte du nord")
    assert (lu.cycle, lu.numero, lu.titre) == ("Les Gardiens", 2, "La porte du nord")


def test_une_annee_ou_un_nombre_du_titre_reste():
    assert lire(f"{B}/Paul Durand/1917").titre == "1917"
    assert lire(f"{B}/Paul Durand/2 petites filles en rouge").titre == "2 petites filles en rouge"
    lu = lire(f"{B}/Paul Durand/Paul Durand - 2011 - Le dernier train")
    assert (lu.titre, lu.numero) == ("Le dernier train", None)


def test_cycle_et_tome_dans_le_nom():
    lu = lire(f"{B}/Jeanne Martin/Jeanne Martin - La Trilogie du sel T2 - La Preuve")
    assert (lu.cycle, lu.numero, lu.titre) == ("La Trilogie du sel", 2, "La Preuve")
    lu = lire(f"{B}/Jeanne Martin/Jeanne Martin - Le Clan du nord 2 - Les neiges")
    assert (lu.cycle, lu.numero, lu.titre) == ("Le Clan du nord", 2, "Les neiges")


def test_premier_niveau_qui_est_un_cycle():
    """« Sable » rangé à part : le vrai auteur est dans le nom du livre."""
    lu = lire(f"{B}/Sable/Marc Hervé - Sable T3 - Les enfants du sable")
    assert (lu.auteur, lu.cycle, lu.numero, lu.titre) == ("Marc Hervé", "Sable", 3, "Les enfants du sable")
    lu = lire(f"{B}/Marc Hervé - Les Corsaires/Les Corsaires (CD2)")
    assert (lu.auteur, lu.titre, lu.disque) == ("Marc Hervé", "Les Corsaires", 2)


def test_orthographe_de_l_auteur_corrigee_par_le_nom_du_livre():
    lu = lire(f"{B}/Agathe Cristie/Agathe Christie- Le train bleu")
    assert (lu.auteur, lu.titre) == ("Agathe Christie", "Le train bleu")
    # À l'envers ou en initiales : le premier niveau reste (D1).
    assert lire(f"{B}/Paul Durand/Durand Paul-Le phare").auteur == "Paul Durand"
    assert lire(f"{B}/Paul Durand/[Livre Audio] P. DURAND - 2011 - Le phare").auteur == "Paul Durand"


def test_majuscules_adoucies():
    assert lire(f"{B}/Mary JONES KLEIN/Mary JONES KLEIN - Le billet").auteur == "Mary Jones Klein"


# --------------------------------------------------------------------------- #
# Les CD                                                                        #
# --------------------------------------------------------------------------- #
def test_formes_de_cd():
    for nom, n in (("CD1", 1), ("cd 2", 2), ("CD_3", 3), ("Disc 16", 16), ("cd03", 3), ("4", 4)):
        lu = lire(f"{B}/Paul Durand/Le phare/{nom}")
        assert (lu.titre, lu.disque) == ("Le phare", n), nom
    lu = lire(f"{B}/Paul Durand/Le phare - CD7")
    assert (lu.titre, lu.disque) == ("Le phare", 7)
    lu = lire(f"{B}/Paul Durand/Le phare/cd2 - le phare - Paul Durand")
    assert (lu.titre, lu.disque) == ("Le phare", 2)


def test_titre_et_disque_dans_un_meme_dossier():
    lu = lire(f"{B}/Paul Durand/Pack.Complet.PACK/1 Lephare/Le phare Disc 3")
    assert (lu.titre, lu.disque, lu.cycle) == ("Le phare", 3, "")


def test_dossiers_sans_apport():
    """« X/X », un sigle, « MP3 », « Album inconnu » et le nom de l'auteur seul ne comptent pas."""
    assert lire(f"{B}/Paul Durand/Durand Paul-Le phare/LEPH/Durand Paul-Le phare").titre == "Le phare"
    assert lire(f"{B}/Paul Durand/Le phare/MP3").titre == "Le phare"
    lu = lire(f"{B}/Paul Durand/Le phare Disc 6/Album inconnu (12-10-2010 20-21-33)")
    assert (lu.titre, lu.disque) == ("Le phare", 6)
    lu = lire(f"{B}/Paul Durand/Paul Durand - Le phare/Durand Paul/cd1")
    assert (lu.titre, lu.disque) == ("Le phare", 1)


def test_parent_plus_riche_qui_contient_le_titre():
    lu = lire(f"{B}/Paul Durand/05. Paul Durand - Last Call - Dernier appel/Dernier appel/Dernier appel cd2")
    assert (lu.numero, lu.disque, lu.titre) == (5, 2, "Last Call - Dernier appel")
    assert lu.confiance < livres.DOUTEUX   # deux titres : l'IA choisira


def test_regroupement_n_est_pas_un_cycle():
    assert lire(f"{B}/Paul Durand/Autres romans/Paul Durand - Le phare").cycle == ""
    assert lire(f"{B}/Paul Durand/Cycle Inspecteur Roy/Paul Durand - Le phare").cycle == "Inspecteur Roy"


def test_recueils_et_racine_laisses():
    assert lire(f"{B}/Radio/Un feuilleton") is None
    assert lire(f"{B}/les Maîtres du Mystère/Une histoire") is None
    assert lire(f"{B}/Conferences/Une conférence") is None
    assert lire(B) is None
    assert lire("Musiques/Paul Durand/Album") is None


def test_pistes_dans_le_dossier_de_l_auteur_sont_douteuses():
    assert lire(f"{B}/Le roman sans auteur").confiance < livres.DOUTEUX


def test_auteur_suspect_est_douteux():
    assert lire(f"{B}/Grands Classiques/Le phare").confiance < livres.DOUTEUX


# --------------------------------------------------------------------------- #
# Tous les livres                                                               #
# --------------------------------------------------------------------------- #
def test_les_cd_d_un_livre_se_reunissent():
    a = livres.analyser(_pistes(f"{B}/Paul Durand/Le phare/CD1", f"{B}/Paul Durand/Le phare/CD2",
                                f"{B}/Paul Durand/Le phare/Disc 16"))
    [x] = a.livres
    assert [d["disque"] for d in x.disques] == ["CD 1", "CD 2", "CD 16"]
    assert livres.destination(B, x, "CD 2") == f"{B}/Paul Durand/Le phare/CD 2"
    assert x.chemin == f"{B}/Paul Durand/Le phare" and x.nb_pistes == 6


def test_deux_exemplaires_ne_se_melangent_pas():
    a = livres.analyser(_pistes(f"{B}/Paul Durand/Paul Durand - Le phare", n=3)
                        + _pistes(f"{B}/Paul Durand/[Audio Livre] Paul Durand - Le phare [mp3]", n=2))
    assert sorted(x.titre for x in a.livres) == ["Le phare", "Le phare (version 2)"]
    assert next(x for x in a.livres if x.titre == "Le phare").nb_pistes == 3   # le plus gros garde le nom


def test_deux_editions_de_cd_ne_se_melangent_pas():
    a = livres.analyser(_pistes(f"{B}/Paul Durand/Pack A/Le phare Disc 1", f"{B}/Paul Durand/Pack B/Le phare Disc 2"))
    assert len(a.livres) == 2


def test_cd_freres_numerotes():
    a = livres.analyser(_pistes(f"{B}/Paul Durand/Paul Durand - 2013 - Le puzzle/Partie 1",
                                f"{B}/Paul Durand/Paul Durand - 2013 - Le puzzle/Partie 2"))
    [x] = a.livres
    assert x.titre == "Le puzzle" and [d["disque"] for d in x.disques] == ["CD 1", "CD 2"]


def test_cycle_repete_en_debut_ou_fin_de_titre():
    a = livres.analyser(_pistes(f"{B}/Paul Durand/01 Paul Durand - Le port - Inspecteur Roy",
                                f"{B}/Paul Durand/02 Paul Durand - La digue - Inspecteur Roy",
                                f"{B}/Paul Durand/03 Paul Durand - Seul",
                                f"{B}/Jeanne Martin/Jeanne Martin - Nina Bell - 1955 - Les rats",
                                f"{B}/Jeanne Martin/Jeanne Martin - Nina Bell - Le pont"))
    par_titre = {x.titre: x for x in a.livres}
    assert par_titre["Le port"].cycle == "Inspecteur Roy" and par_titre["Le port"].numero == 1
    assert par_titre["Seul"].cycle == ""
    assert par_titre["Les rats"].cycle == "Nina Bell"
    assert livres.destination(B, par_titre["La digue"]) == f"{B}/Paul Durand/Inspecteur Roy/02 - La digue"


def test_une_seule_orthographe_par_auteur_accents_compris():
    a = livres.analyser(_pistes(f"{B}/Helene Roux/Hélène Roux - Le lac", f"{B}/Helene Roux/Le bois", n=3))
    assert {x.auteur for x in a.livres} == {"Hélène Roux"}


def test_correction_d_auteur_par_l_ia():
    a = livres.analyser(_pistes(f"{B}/Roux Helene/Le bois"), corrections={"Roux Helene": "Hélène Roux"})
    assert a.livres[0].auteur == "Hélène Roux"


def test_deja_en_place_et_recueils_comptes():
    a = livres.analyser(_pistes(f"{B}/Paul Durand/Le phare/CD 1", f"{B}/Radio/Feuilleton"))
    assert a.en_place == 1 and not a.livres and a.recueils == 2


def test_une_destination_prise_passe_a_la_version_suivante():
    a = livres.analyser(_pistes(f"{B}/Paul Durand/Livre audio - Le phare"), dossiers=[f"{B}/Paul Durand/Le phare"])
    assert a.livres[0].titre == "Le phare (version 2)"


def test_hors_base_et_copies_a_part_ignorees():
    a = livres.analyser(_pistes("Musiques/Artiste/Album", f"{B}/Paul Durand/Le phare"),
                        a_part=[f"{B}/Paul Durand/Le phare"])
    assert not a.livres and a.vrac == 0


def test_dossier_qui_contient_d_autres_livres_ne_part_que_par_ses_fichiers():
    a = livres.analyser(_pistes(f"{B}/Paul Durand/Livre audio - Le phare", f"{B}/Paul Durand/Livre audio - Le phare/Bonus"))
    phare = next(x for x in a.livres if x.titre == "Le phare")
    assert phare.disques[0]["fichiers"] == ["01.mp3", "02.mp3"]
    assert phare.cle.endswith("|fichiers")


# --------------------------------------------------------------------------- #
# Réponses de l'IA                                                              #
# --------------------------------------------------------------------------- #
def test_reponse_ia_verifiee():
    r = livres.lire_reponse_ia({"livres": [
        {"numero": 1, "auteur": "Paul Durand", "titre": "Le phare", "cycle": "", "tome": 3, "confiance": 2, "raison": "x"},
        {"numero": 1, "auteur": "Doublon", "titre": "X", "confiance": 0.5},
        {"numero": 9, "auteur": "Hors liste", "titre": "Y", "confiance": 0.5},
        {"numero": 2, "auteur": "", "titre": "Sans auteur", "confiance": 0.5},
        {"numero": 3, "auteur": "///", "titre": "Nom interdit", "confiance": 0.5},
        {"numero": 3, "auteur": ["liste"], "titre": "Pas un texte", "confiance": 0.5},
        "pas un objet",
    ]}, 3)
    assert list(r) == [1]
    assert r[1]["confiance"] == 1.0 and r[1]["numero"] == 3


def test_correction_d_auteur_ia_seulement_la_meme_personne():
    noms = ["Roux Helene", "Paul Durand", "Agathe Cristie"]
    r = livres.lire_auteurs_ia({"auteurs": [
        {"numero": 1, "auteur": "Hélène Roux"},
        {"numero": 2, "auteur": "Victor Hugo"},          # un autre auteur : refusé
        {"numero": 3, "auteur": "Agathe Christie"},
        {"numero": 7, "auteur": "Hors liste"},
    ]}, noms)
    assert r == {"Roux Helene": "Hélène Roux", "Agathe Cristie": "Agathe Christie"}


# --------------------------------------------------------------------------- #
# Étape 4 : numérotation                                                        #
# --------------------------------------------------------------------------- #
def test_numeroter_ordre_naturel():
    r = numeroter(["piste 10.mp3", "piste 2.mp3", "piste 1.MP3", "cover.jpg"])
    assert r == {"piste 1.MP3": "001.mp3", "piste 2.mp3": "002.mp3", "piste 10.mp3": "003.mp3"}


def test_numeroter_noms_deja_justes_non_cites():
    assert numeroter(["001.mp3", "002.mp3"]) == {}


def test_numeroter_ordre_ambigu():
    assert numeroter(["Intro.mp3", "Fin.mp3", "1.mp3"]) is None
    assert numeroter(["a 1.mp3", "b 1.mp3"]) is None


def test_numeroter_nom_deja_pris_par_un_autre_fichier():
    assert numeroter(["002.mp3", "piste 1.mp3"]) is None   # « piste 1 » deviendrait « 002.mp3 », déjà pris
    assert numeroter(["b 5.mp3", "001.mp3.jpg"]) == {"b 5.mp3": "001.mp3"}
