"""Reconnaître et découper un son (`utils.son`), puis le transcrire par parts. Sons fabriqués, aucun réseau."""
import asyncio
import re
import struct

import httpx
import pytest

from services import audit, http_partage, runtime_config, transcription_service
from utils import son

# MPEG 2 couche III, 8 kbit/s, 16 kHz, mono : 36 octets et 36 ms par trame (le réglage d'un vieil enregistrement Plaud).
TRAME = b"\xff\xf3\x18\xc4" + bytes(32)


def _ogg(pages: int, serie: int = 7, etrangere: bool = True) -> bytes:
    """Un Ogg Opus d'une seconde par page, avec le second flux inconnu que Plaud y ajoute."""
    def page(corps, drapeaux, horloge, rang, s):
        b = struct.pack("<4sBBqIIIB", b"OggS", 0, drapeaux, horloge, s, rang, 0, 1) + bytes([len(corps)]) + corps
        return son._page(b, drapeaux, horloge, rang)
    sortie = [page(b"OpusHead" + bytes(11), 2, 0, 0, serie)]
    if etrangere:
        sortie.append(page(b"inconnu", 2, 0, 0, 99))
    sortie.append(page(b"OpusTags" + bytes(8), 0, 0, 1, serie))
    for k in range(pages):
        sortie.append(page(bytes([k % 256]) * 50, 4 if k == pages - 1 else 0, (k + 1) * 48000, k + 2, serie))
    return b"".join(sortie)


def test_genre_lu_au_contenu():
    assert son.genre(_ogg(2)) == "ogg"
    assert son.genre(TRAME * 3) == "mp3" and son.genre(b"ID3\x04" + bytes(20)) == "mp3"
    assert son.genre(b"RIFF....WAVE") is None and son.genre(b"") is None


def test_somme_de_controle_ogg():
    """Valeur calculée à part, bit à bit, avec le polynôme 0x04C11DB7 de la norme."""
    def lente(b):
        c = 0
        for o in b:
            c ^= o << 24
            for _ in range(8):
                c = ((c << 1) ^ 0x04C11DB7 if c & 0x80000000 else c << 1) & 0xFFFFFFFF
        return c
    for b in (b"OggS", bytes(range(256)), b"\0" * 9):
        assert son._somme(b) == lente(b)


def test_mp3_coupe_entre_deux_trames_sans_rien_perdre():
    etiquette = b"ID3\x04\x00\x00\x00\x00\x00\x05abcde"
    b = etiquette + TRAME * 1000          # 36 s
    parts = son.decouper(b, 10)
    assert len(parts) == 4 and b"".join(parts) == TRAME * 1000
    assert all(len(p) % len(TRAME) == 0 for p in parts)


def test_mp3_sans_la_trame_qui_annonce_la_duree_totale():
    entete = TRAME[:13] + b"Info" + TRAME[17:]
    assert b"".join(son.decouper(entete + TRAME * 100, 600)) == TRAME * 100


def test_ogg_coupe_en_fichiers_complets():
    parts = son.decouper(_ogg(25), 10)
    assert len(parts) == 3
    corps = []
    for p in parts:
        pages = son._pages_opus(p)
        assert b"".join(pages) == p and b"inconnu" not in p            # le flux étranger est parti
        assert b"OpusHead" in pages[0] and b"OpusTags" in pages[1]
        assert [struct.unpack_from("<I", x, 18)[0] for x in pages] == list(range(len(pages)))
        assert struct.unpack_from("<q", pages[2], 6)[0] == 48000        # l'horloge repart de zéro
        assert pages[-1][5] & 4 and not any(x[5] & 4 for x in pages[:-1])
        corps += [x[-50:] for x in pages[2:]]
    assert corps == [bytes([k]) * 50 for k in range(25)]


@pytest.mark.parametrize("b", [b"", b"RIFF" + bytes(500), b"OggS", b"OggS" + bytes(40), bytes(range(256)) * 40, _ogg(5)[:40]])
def test_contenu_qu_on_ne_sait_pas_couper(b):
    assert son.decouper(b, 10) == []


# ─── Transcription par parts ────────────────────────────────────────────────────────────────────────

@pytest.fixture
def serveur(monkeypatch):
    """Remplace le client HTTP ; rend les requêtes reçues et, dans `regles`, ce que le serveur répond."""
    recues, regles = [], {"reponse": lambda n: httpx.Response(200, json={"text": f"partie {n}"})}

    def repondre(req):
        req.read()
        recues.append(req)
        return regles["reponse"](len(recues))

    monkeypatch.setattr(http_partage, "client_partage",
                        lambda nom, timeout=None: httpx.AsyncClient(transport=httpx.MockTransport(repondre)))
    reglages = {"transcription_url": "http://voxtral.test", "transcription_model": "local", "transcription_langue": "fr",
                "transcription_geco_modele": "voxtral-geco", "ollama_url": "http://aiguilleur.test"}
    monkeypatch.setattr(runtime_config, "effective", lambda cle: reglages.get(cle, ""))
    return recues, regles, reglages


@pytest.fixture
def traces(monkeypatch):
    vues = []

    async def ecrire(action, statut, **k):
        vues.append((action, k))
    monkeypatch.setattr(audit, "emit_strict", ecrire)
    return vues


async def _libre():
    return None


def _noms(recues) -> list[str]:
    return [re.search(rb'filename="([^"]+)"', r.content)[1].decode() for r in recues]


async def test_morceaux_de_meme_taille_jamais_confondus_mais_reconnus_au_second_essai(tmp_path, serveur, monkeypatch):
    """Le proxy garde ses réponses une heure sous (nom, taille, modèle) : c'est le nom qui doit les distinguer."""
    recues, _, _ = serveur
    f = tmp_path / "son.mp3"
    f.write_bytes(TRAME)
    monkeypatch.setattr(son, "decouper", lambda b, s: [TRAME[:4] + bytes([i]) * 32 for i in range(3)])   # débit constant
    await transcription_service.transcribe(f)
    noms, tailles = _noms(recues), {len(r.content) for r in recues}
    assert len(noms) == 3 and len(tailles) == 1 and len(set(noms)) == 3
    await transcription_service.transcribe(f)
    assert _noms(recues)[3:] == noms


async def test_tout_en_boucle_refuse_sans_envoyer_la_fin(tmp_path, serveur, monkeypatch):
    recues, regles, _ = serveur
    regles["reponse"] = lambda n: httpx.Response(200, json={"text": "Bonjour." if n == 1 else "et puis voilà, " * 200})
    monkeypatch.setattr(transcription_service, "PART_S", 10)
    f = tmp_path / "son.mp3"
    f.write_bytes(_ogg(45))
    with pytest.raises(transcription_service.TranscriptionEnBoucle, match="partie 4 sur 5") as e:
        await transcription_service.transcribe(f)
    assert len(recues) == 4 and "voilà" not in str(e.value)   # le texte entendu ne va pas dans les journaux


@pytest.mark.parametrize("mauvais,attendu", [
    ({1, 3, 4}, "partie 2\n\n[perdu]\n\npartie 5\n\npartie 6\n\npartie 7"),   # part 1 en boucle, puis 2 morceaux sur 5
    ({2, 3, 4, 5}, "partie 1\n\n[perdu]"),                                    # part 2 abandonnée : la 1 est gardée
    ({1, 3, 4, 5}, "partie 2\n\n[perdu]\n\npartie 6"),                       # part 1 abandonnée : ce qui était lu aussi
    ({1, 2, 3, 4, 5, 6, 7, 8}, None),                                        # les deux parts : refusée
])
async def test_part_en_boucle_reprise_par_morceaux_courts(tmp_path, serveur, monkeypatch, mauvais, attendu):
    recues, regles, _ = serveur
    regles["reponse"] = lambda n: httpx.Response(200, json={"text": "et voilà " * 200 if n in mauvais else f"partie {n}"})
    monkeypatch.setattr(transcription_service, "PART_S", 25)
    monkeypatch.setattr(transcription_service, "PART_REPRISE_S", 5)
    monkeypatch.setattr(transcription_service, "PASSAGE_PERDU", "[perdu]")
    f = tmp_path / "son.mp3"
    f.write_bytes(_ogg(50))
    if attendu is None:
        with pytest.raises(transcription_service.TranscriptionEnBoucle, match="partie 2 sur 2"):
            await transcription_service.transcribe(f)
        assert len(recues) == 8
    else:
        assert await transcription_service.transcribe(f) == attendu


async def test_long_enregistrement_transcrit_par_parts_dans_l_ordre(tmp_path, serveur, monkeypatch):
    recues, _, _ = serveur
    monkeypatch.setattr(transcription_service, "PART_S", 10)
    f, avance = tmp_path / "son.mp3", []
    f.write_bytes(_ogg(25))

    async def progres(i, n):
        avance.append((i, n))
    assert await transcription_service.transcribe(f, progres=progres) == "partie 1\n\npartie 2\n\npartie 3"
    assert avance == [(0, 3), (1, 3), (2, 3)]
    assert {str(r.url) for r in recues} == {"http://voxtral.test/v1/audio/transcriptions"}
    noms = _noms(recues)
    assert all(n.startswith("son-") and n.endswith(".ogg") for n in noms)   # l'extension vient du contenu, pas de l'étiquette


async def test_geco_passe_par_l_aiguilleur_avec_une_trace_par_envoi(tmp_path, serveur, traces, monkeypatch):
    recues, _, reglages = serveur
    reglages["transcription_url"] = ""                       # Voxtral local non réglé : GECO marche quand même
    monkeypatch.setattr(transcription_service, "PART_GECO_S", 10)
    f = tmp_path / "son.mp3"
    f.write_bytes(TRAME * 500)
    assert await transcription_service.transcribe(f, garde_geco=_libre) == "partie 1\n\npartie 2"
    assert {str(r.url) for r in recues} == {"http://aiguilleur.test/v1/audio/transcriptions"}
    assert recues[0].headers["X-AI-Project"] and recues[0].headers["X-AI-Usage"] == "transcription"
    assert b"voxtral-geco" in recues[0].content
    assert [a for a, _ in traces] == ["sortie_geco"] * 2 and "partie" not in str(traces)


@pytest.mark.parametrize("coupes, attendu", [
    ({2}, "partie 1\n\npartie 3\n\npartie 4\n\npartie 5"),                 # refaite en deux morceaux : rien de perdu
    ({2, 4}, "partie 1\n\npartie 3\n\n[perdu]\n\npartie 5"),               # une moitié résiste
    ({2, 3, 4}, "partie 1\n\n[perdu]\n\npartie 5"),                        # part abandonnée : le reste est gardé
    (set(range(1, 99)), None),
])
async def test_geco_coupe_une_part_elle_est_refaite_plus_court(tmp_path, serveur, traces, monkeypatch, coupes, attendu):
    """504 à la partie 3 sur 24 : la réunion entière était perdue (21/12/2026)."""
    recues, regles, _ = serveur
    regles["reponse"] = lambda n: (httpx.Response(504, text="<html>Gateway Time-out</html>") if n in coupes
                                   else httpx.Response(200, json={"text": f"partie {n}"}))
    monkeypatch.setattr(transcription_service, "PART_GECO_S", 10)
    monkeypatch.setattr(transcription_service, "PART_REPRISE_S", 5)
    monkeypatch.setattr(transcription_service, "PASSAGE_PERDU", "[perdu]")
    f = tmp_path / "son.ogg"
    f.write_bytes(_ogg(30))
    if attendu is None:
        with pytest.raises(transcription_service.TranscriptionEnBoucle, match="partie 2 sur 3"):
            await transcription_service.transcribe(f, garde_geco=_libre)
    else:
        assert await transcription_service.transcribe(f, garde_geco=_libre) == attendu
    assert len(traces) == len(recues)                        # chaque envoi, reprise comprise, laisse sa trace


async def test_geco_en_panne_autrement_s_arrete_tout_de_suite(tmp_path, serveur, traces):
    recues, regles, _ = serveur
    regles["reponse"] = lambda n: httpx.Response(502)
    f = tmp_path / "son.mp3"
    f.write_bytes(TRAME * 10)
    with pytest.raises(transcription_service.ServeurIndisponible, match="502"):
        await transcription_service.transcribe(f, garde_geco=_libre)
    assert len(recues) == 1


async def test_revenir_sur_ia_local_arrete_l_envoi(tmp_path, serveur, traces, monkeypatch):
    recues, _, _ = serveur
    monkeypatch.setattr(transcription_service, "PART_GECO_S", 10)
    f = tmp_path / "son.mp3"
    f.write_bytes(TRAME * 900)

    async def garde():
        return "Le bouton est revenu sur LOCAL." if recues else None
    with pytest.raises(transcription_service.TranscriptionError, match="revenu sur LOCAL"):
        await transcription_service.transcribe(f, garde_geco=garde)
    assert len(recues) == 1


async def test_sans_journal_rien_ne_part_vers_geco(tmp_path, serveur, monkeypatch):
    recues, _, _ = serveur

    async def panne(*a, **k):
        raise RuntimeError("base arrêtée")
    monkeypatch.setattr(audit, "emit_strict", panne)
    f = tmp_path / "son.mp3"
    f.write_bytes(TRAME * 10)
    with pytest.raises(transcription_service.TranscriptionError, match="journal"):
        await transcription_service.transcribe(f, garde_geco=_libre)
    assert recues == []


async def test_aiguilleur_qui_n_autorise_pas_le_projet_dit_quoi_faire(tmp_path, serveur, traces):
    _, regles, _ = serveur
    regles["reponse"] = lambda n: httpx.Response(403, json={"error": "projet_non_autorise", "detail": "…"})
    f = tmp_path / "son.mp3"
    f.write_bytes(TRAME * 10)
    with pytest.raises(transcription_service.TranscriptionError, match="projets_transcription_geco"):
        await transcription_service.transcribe(f, garde_geco=_libre)


# ─── Relais vers IA GECO quand PC-GAME n'y arrive pas ───────────────────────────────────────────────

@pytest.fixture
def relais(serveur, traces, monkeypatch):
    """Son de 3 parts (la dernière plus courte), 2 morceaux GECO par part ; `local` / `geco` : ce que chacun répond."""
    from services import bascule_geco, geco_secours, ollama_service

    class R:
        permis = pret = authentifie = True
        appels: list = []
        progres: list = []

        @staticmethod
        async def local(n):
            return httpx.Response(200, json={"text": f"local {n}"})

        @staticmethod
        def geco(n):
            return httpx.Response(200, json={"text": f"geco {n}"})
    R.appels, R.progres = [], []

    async def repondre(req):
        qui = "geco" if "aiguilleur" in str(req.url) else "local"
        R.appels.append(qui)
        n = R.appels.count(qui)
        return R.geco(n) if qui == "geco" else await R.local(n)

    async def vrai(champ):
        return getattr(R, champ)
    monkeypatch.setattr(http_partage, "client_partage",
                        lambda nom, timeout=None: httpx.AsyncClient(transport=httpx.MockTransport(repondre)))
    monkeypatch.setattr(geco_secours, "permis_en_base", lambda: vrai("permis"))
    monkeypatch.setattr(bascule_geco, "geco_pret", lambda: vrai("pret"))
    monkeypatch.setattr(ollama_service, "authentification_en_base", lambda: vrai("authentifie"))
    monkeypatch.setattr(geco_secours, "_annoncer", lambda modele: vrai("permis"))
    monkeypatch.setattr(transcription_service, "PART_S", 10)
    monkeypatch.setattr(transcription_service, "PART_GECO_S", 5)
    monkeypatch.setattr(transcription_service, "PATIENCE_S", 0.2)
    return R


async def _transcrire_avec_relais(tmp_path, r, autorise=True):
    from services import geco_secours
    f = tmp_path / "son.mp3"
    f.write_bytes(_ogg(25))

    async def progres(i, n):
        r.progres.append((i, n, geco_secours.utilise()))
    if not autorise:
        return await transcription_service.transcribe(f, progres=progres), None
    with geco_secours.ouvrir("job:plaud_transcription") as s:
        return await transcription_service.transcribe(f, progres=progres), s


async def test_carte_libre_le_son_reste_local(tmp_path, relais, traces):
    texte, s = await _transcrire_avec_relais(tmp_path, relais)
    assert texte == "local 1\n\nlocal 2\n\nlocal 3" and not s.utilise and traces == []


@pytest.mark.parametrize("panne, motif", [("lente", "carte_saturee"), ("504", "pc_game_injoignable"),
                                          ("arretee", "pc_game_injoignable")])
async def test_pc_game_n_y_arrive_pas_geco_fait_la_suite(tmp_path, relais, traces, panne, motif):
    async def local(n):
        if n == 1:
            return httpx.Response(200, json={"text": "local 1"})
        if panne == "lente":
            await asyncio.sleep(5)
        if panne == "arretee":
            raise httpx.ConnectError("refus")
        return httpx.Response(504)
    relais.local = local
    texte, s = await _transcrire_avec_relais(tmp_path, relais)
    assert texte.startswith("local 1\n\ngeco 1\n\ngeco 2\n\ngeco 3")
    assert relais.appels[:2] == ["local", "local"] and "local" not in relais.appels[2:]   # on n'attend qu'une fois
    assert s.utilise and s.motif == motif and len(traces) == relais.appels.count("geco")
    assert (1, 3, True) in relais.progres


@pytest.mark.parametrize("cas", ["sans_marque", "interrupteur", "geco_absent"])
async def test_sans_autorisation_le_son_ne_sort_pas_et_le_local_garde_son_temps(tmp_path, relais, traces, cas):
    async def local(n):
        await asyncio.sleep(0.3)   # au-delà de la patience
        return httpx.Response(200, json={"text": f"local {n}"})
    relais.local = local
    relais.permis, relais.pret = cas != "interrupteur", cas != "geco_absent"
    texte, _ = await _transcrire_avec_relais(tmp_path, relais, cas != "sans_marque")
    assert texte == "local 1\n\nlocal 2\n\nlocal 3" and "geco" not in relais.appels and traces == []


async def test_geco_echoue_on_revient_au_local_sans_limite(tmp_path, relais):
    async def local(n):
        await asyncio.sleep(0.3)
        return httpx.Response(200, json={"text": f"local {n}"})
    relais.local, relais.geco = local, lambda n: httpx.Response(504)
    texte, s = await _transcrire_avec_relais(tmp_path, relais)
    assert texte == "local 2\n\nlocal 3\n\nlocal 4" and relais.appels.count("geco") == 1 and not s.utilise


async def test_relais_coupe_en_route_la_suite_ne_part_pas(tmp_path, relais):
    async def local(n):
        if n == 1:
            await asyncio.sleep(5)
        return httpx.Response(200, json={"text": f"local {n}"})

    def geco(n):
        relais.permis = n < 2
        return httpx.Response(200, json={"text": f"geco {n}"})
    relais.local, relais.geco = local, geco
    texte, s = await _transcrire_avec_relais(tmp_path, relais)
    assert relais.appels.count("geco") == 2 and s.utilise
    assert texte.startswith("geco 1\n\ngeco 2\n\nlocal 2")


async def test_son_refuse_par_le_serveur_n_est_pas_relaye(tmp_path, relais):
    async def local(n):
        return httpx.Response(415, text="format inconnu")
    relais.local = local
    with pytest.raises(transcription_service.TranscriptionError, match="415"):
        await _transcrire_avec_relais(tmp_path, relais)
    assert "geco" not in relais.appels


# ─── 429 de GECO, et GECO qui s'arrête en route (22/12/2026 : 30 min de travail perdues sur un 429) ───────────────────

@pytest.fixture
def pauses(monkeypatch):
    faites: list[float] = []

    async def dormir(s):
        faites.append(s)
    monkeypatch.setattr(transcription_service.asyncio, "sleep", dormir)
    return faites


async def test_geco_429_attend_puis_renvoie_la_meme_partie(tmp_path, serveur, traces, pauses):
    recues, regles, _ = serveur
    regles["reponse"] = lambda n: (httpx.Response(429, headers={"Retry-After": "7"}) if n == 1
                                   else httpx.Response(429) if n == 2 else httpx.Response(200, json={"text": "lu"}))
    f = tmp_path / "son.mp3"
    f.write_bytes(TRAME * 10)
    assert await transcription_service.transcribe(f, garde_geco=_libre) == "lu"
    assert pauses == [7.0, 60.0] and len(recues) == 3 and len(traces) == 3   # Retry-After suivi, sinon l'attente prévue
    assert len(set(_noms(recues))) == 1                                       # la même partie, renvoyée


async def test_geco_429_qui_dure_au_debut_echoue_en_le_disant(tmp_path, serveur, traces, pauses):
    recues, regles, _ = serveur
    regles["reponse"] = lambda n: httpx.Response(429)
    f = tmp_path / "son.mp3"
    f.write_bytes(TRAME * 10)
    with pytest.raises(transcription_service.GecoSaturee, match="429"):
        await transcription_service.transcribe(f, garde_geco=_libre)
    assert len(recues) == 1 + len(transcription_service.ATTENTES_429)


@pytest.mark.parametrize("panne_des, attendu", [
    (4, "partie 1\n\npartie 2\n\npartie 3\n\n[arrêt]"),    # 3 parties sur 4 lues : gardées, la fin signalée
    (2, None),                                               # 1 seule sur 4 : plus de la moitié manque, l'erreur remonte
])
async def test_geco_qui_s_arrete_en_route_garde_ce_qui_a_ete_lu(tmp_path, serveur, traces, pauses, monkeypatch,
                                                                 panne_des, attendu):
    recues, regles, _ = serveur
    regles["reponse"] = lambda n: (httpx.Response(429) if n >= panne_des else httpx.Response(200, json={"text": f"partie {n}"}))
    monkeypatch.setattr(transcription_service, "PART_GECO_S", 10)
    monkeypatch.setattr(transcription_service, "PASSAGE_INTERROMPU", "[arrêt]")
    monkeypatch.setattr(son, "decouper", lambda b, s: [TRAME[:4] + bytes([i]) * 32 for i in range(4)])
    f = tmp_path / "son.mp3"
    f.write_bytes(TRAME)
    if attendu is None:
        with pytest.raises(transcription_service.GecoSaturee):
            await transcription_service.transcribe(f, garde_geco=_libre)
    else:
        texte = await transcription_service.transcribe(f, garde_geco=_libre)
        assert texte == attendu


async def test_marque_d_arret_reconnue_comme_trou():
    assert transcription_service.a_trous("début\n\n" + transcription_service.PASSAGE_INTERROMPU)


async def test_en_local_une_panne_ne_rend_pas_de_texte_a_moitie(tmp_path, serveur, monkeypatch):
    """La reprise partielle est propre à IA GECO : en local, le relais et les nouveaux essais existants s'en chargent."""
    recues, regles, _ = serveur
    regles["reponse"] = lambda n: httpx.Response(502) if n >= 4 else httpx.Response(200, json={"text": f"partie {n}"})
    monkeypatch.setattr(son, "decouper", lambda b, s: [TRAME[:4] + bytes([i]) * 32 for i in range(4)])
    f = tmp_path / "son.mp3"
    f.write_bytes(TRAME)
    with pytest.raises(transcription_service.ServeurIndisponible, match="502"):
        await transcription_service.transcribe(f)
