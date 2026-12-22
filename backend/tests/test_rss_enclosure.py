"""
Extraction de l'audio d'un flux podcast (`<enclosure>`).

Le parseur RSS servait la veille, qui n'a que faire du média attaché : il jetait donc
l'`<enclosure>`. Or **un podcast EST un flux RSS dont chaque item porte son audio** — c'est
exactement ce champ qu'il faut pour lister les épisodes, puis les envoyer sur une enceinte.

Les cas testés sont ceux qui cassent en vrai : les deux dialectes (RSS 2.0 et Atom, qui ne
déclarent pas l'audio de la même façon), un flux d'articles sans audio, et des valeurs
illisibles — un éditeur qui écrit `length="inconnu"` ne doit pas faire tomber la lecture.
"""

import xml.etree.ElementTree as ET

from services.rss_service import _enclosure, parse_feed


def _el(xml: str) -> ET.Element:
    return ET.fromstring(xml)


class TestEnclosure:
    def test_rss2_avec_duree_hms(self):
        it = _el("""<item xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
            <title>Episode 12</title>
            <enclosure url="https://cdn.exemple.fr/ep12.mp3" type="audio/mpeg" length="48210944"/>
            <itunes:duration>1:02:03</itunes:duration></item>""")
        assert _enclosure(it) == {
            "audio_url": "https://cdn.exemple.fr/ep12.mp3", "audio_type": "audio/mpeg",
            "audio_octets": 48210944, "duree": 3723,
        }

    def test_duree_en_secondes_simples(self):
        it = _el("""<item xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
            <enclosure url="https://x/y.mp3" type="audio/mpeg" length="1"/>
            <itunes:duration>1800</itunes:duration></item>""")
        assert _enclosure(it)["duree"] == 1800

    def test_atom_link_rel_enclosure(self):
        """Atom n'a pas de <enclosure> : l'audio passe par <link rel="enclosure">."""
        e = _el("""<entry xmlns="http://www.w3.org/2005/Atom">
            <link rel="alternate" href="https://exemple.fr/page"/>
            <link rel="enclosure" href="https://cdn.exemple.fr/a.m4a" type="audio/mp4" length="1234"/>
            </entry>""")
        r = _enclosure(e)
        assert r["audio_url"] == "https://cdn.exemple.fr/a.m4a"     # pas le lien « alternate »
        assert r["audio_type"] == "audio/mp4"

    def test_article_sans_audio_rend_un_dict_vide(self):
        """Un flux d'articles n'est pas une anomalie : on ne doit rien inventer."""
        assert _enclosure(_el("<item><title>Un article</title><link>https://e.fr</link></item>")) == {}

    def test_valeurs_illisibles_ne_font_pas_tomber(self):
        it = _el("""<item xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
            <enclosure url="https://x/y.mp3" type="audio/mpeg" length="inconnu"/>
            <itunes:duration>bizarre</itunes:duration></item>""")
        r = _enclosure(it)
        assert r["audio_url"] == "https://x/y.mp3"
        assert r["audio_octets"] == 0 and r["duree"] is None


class TestFluxComplet:
    def test_les_episodes_portent_leur_audio(self):
        flux = b"""<?xml version="1.0"?>
        <rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
          <channel>
            <title>La Matrescence</title>
            <item><title>Ep 2</title><pubDate>Tue, 02 Sep 2026 08:00:00 +0000</pubDate>
              <enclosure url="https://cdn/2.mp3" type="audio/mpeg" length="200"/></item>
            <item><title>Ep 1</title><pubDate>Mon, 01 Sep 2026 08:00:00 +0000</pubDate>
              <enclosure url="https://cdn/1.mp3" type="audio/mpeg" length="100"/></item>
          </channel></rss>"""
        titre, items = parse_feed(flux)
        assert titre == "La Matrescence"
        # Les plus récents d'abord — c'est l'ordre qu'on veut proposer à l'écoute.
        assert [i["titre"] for i in items] == ["Ep 2", "Ep 1"]
        assert [i["audio_url"] for i in items] == ["https://cdn/2.mp3", "https://cdn/1.mp3"]

    def test_la_veille_reste_intacte(self):
        """
        Le même parseur sert la veille RSS. Ajouter des clés ne doit rien changer aux siennes :
        elle lit `guid`, `titre`, `url`, `auteur`, `resume`, `date_pub` et rien d'autre.
        """
        _, items = parse_feed(b"""<?xml version="1.0"?><rss version="2.0"><channel>
          <item><title>Article</title><link>https://e.fr/a</link>
            <description>Texte</description><guid>g-1</guid></item>
        </channel></rss>""")
        it = items[0]
        for cle in ("guid", "titre", "url", "auteur", "resume", "date_pub"):
            assert cle in it
        assert "audio_url" not in it        # pas d'audio → pas de clé parasite


class TestPlafondItems:
    """
    Le plafond est un PARAMÈTRE, pas une constante : la veille ne veut que les nouveautés
    (40 suffisent), la liste des épisodes d'un podcast veut tout le catalogue. Proposer
    « du plus ancien d'abord » sur les 40 derniers épisodes d'une émission qui en compte 210
    donnerait un ordre juste sur une sélection fausse — c'est ce que ce test empêche.
    """

    def _flux(self, n: int) -> bytes:
        items = "".join(
            f"<item><title>Ep {i}</title><guid>g{i}</guid>"
            f"<enclosure url='https://cdn/{i}.mp3' type='audio/mpeg' length='1'/></item>"
            for i in range(n)
        )
        return f"<?xml version='1.0'?><rss version='2.0'><channel>{items}</channel></rss>".encode()

    def test_plafond_par_defaut_a_40(self):
        _, items = parse_feed(self._flux(100))
        assert len(items) == 40

    def test_plafond_relevable_pour_les_episodes(self):
        _, items = parse_feed(self._flux(100), max_items=500)
        assert len(items) == 100

    def test_un_long_catalogue_passe_entier(self):
        # Régression : le plafond des épisodes était à 500 et coupait en silence les émissions longues.
        from services.rss_service import MAX_EPISODES
        _, items = parse_feed(self._flux(1206), max_items=MAX_EPISODES)
        assert len(items) == 1206

    def test_un_flux_plus_court_que_le_plafond_passe_entier(self):
        _, items = parse_feed(self._flux(7), max_items=500)
        assert len(items) == 7


def test_un_titre_encode_deux_fois_est_rendu_lisible():
    # Régression : « Un podcast à soi » encode deux fois ses apostrophes ; le titre gardé était
    # « Céder n&#x27;est pas consentir ». Le guid, lui, ne bouge pas (pas de doublon à la relecture).
    flux = (b'<?xml version="1.0"?><rss version="2.0"><channel><title>Emission</title>'
            b'<item><title>C\xc3\xa9der n&amp;#x27;est pas consentir &amp;amp; co</title>'
            b'<link>https://exemple.invalid/1</link></item>'
            b'<item><title>Parents &amp; enfants</title><guid>g2</guid></item></channel></rss>')
    _, items = parse_feed(flux)
    titres = {i["guid"]: i["titre"] for i in items}
    assert titres["https://exemple.invalid/1"] == "Céder n'est pas consentir & co"
    assert titres["g2"] == "Parents & enfants"
