"""Testy klienta i podłączenia do Enigmy2 (na atrapach, bez sieci).

Uruchomienie: python3 -m unittest discover tests
Kształt odpowiedzi Filmwebu odpowiada zapisanym odpowiedziom z projektu b44x/filmweb-api (MIT).
"""
import importlib
import io
import json
import os
import re
import sys
import tempfile
import time
import types
import unittest
from unittest import mock
from urllib.error import HTTPError
from urllib.parse import unquote

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from Filmweb import disk, filmweb, imdb, updater  # noqa: E402
from Filmweb.filmweb import FilmwebClient, FilmwebError, cleanTitle, fileTitles, formatCount, parseOpinions  # noqa: E402

INFO = {
	628: {"id": 628, "title": "Matrix", "originalTitle": "The Matrix", "year": 1999, "type": "film", "posterPath": "/06/28/628/7685907_1.$.jpg"},
	7603: {"id": 7603, "title": "Matrix Reaktywacja", "originalTitle": "The Matrix Reloaded", "year": 2003, "type": "film"},
	151046: {"id": 151046, "title": "Matrix", "originalTitle": "Matrix", "year": 1993, "type": "serial"},
	1: {"id": 1, "title": "Znachor", "year": 1981, "type": "film"},
	2: {"id": 2, "title": "Znachor", "year": 2023, "type": "film"},
	4: {"id": 4, "title": "Mamucia gwiazdka", "year": 2011, "type": "film"},
	5: {"id": 5, "title": "Panorama", "year": 2020, "type": "film"},
	6: {"id": 6, "title": "Sport", "year": 1976, "type": "film"},
	7: {"id": 7, "title": "Zasady walki II - Zdrada", "originalTitle": "The Art of War II: Betrayal", "year": 2008, "type": "film"},
	8: {"id": 8, "title": "Zasady walki 3: Kara", "originalTitle": "The Art of War III: Retribution", "year": 2009, "type": "film"},
	9: {"id": 9, "title": "Fargo", "year": 1996, "type": "film"},
	10: {"id": 10, "title": "Fargo", "year": 2014, "type": "serial"},
	3: {"id": 3, "title": "Rocky III", "originalTitle": "Rocky III", "year": 1982, "type": "film"},
}
SEARCH = {"Fargo": [9, 10], "Matrix": [628, 7603, 151046], "Znachor": [2, 1], "Rocky II": [3], "Rocky 3": [3], "Rocky 2": [3], "Zasady walki 2 - Zdrada": [3, 7], "Zasady walki 3 - Zdrada": [7], "zasady walki kara": [7, 8], "Zasady walki 3": [7, 8], "Mamucia gwiazdka": [4], "Panorama": [5], "Sport": [6]}
DURATION = {4: 26, 5: 18, 6: None}


OPINION = """<div class="opinionBox OpinionBox" data-user-name="%s" data-uuid="x"><meta itemprop="ratingValue" content="%s"/>
<meta itemprop="datePublished" content="2026-03-13 10:36:33 +0100"/>%s<meta itemprop="userInteractionCount" content="44"></div>"""
COMMENT = '<div class="opinionBox__comment"><span class="opinionBox__commentWrapper"> %s </span></div>'
PAGE = '<meta itemprop="ratingValue" content="7.4"/>' + "".join([
	OPINION % ("Jan &amp; Ola", "7", COMMENT % "Klasyka gatunk&oacute;w<br/>&quot;Super&quot;"),
	OPINION % ("Zdrajca", "9", '<div class="opinionBox__spoilerAlert"></div>'),
	OPINION % ("BezOceny", "", COMMENT % "Dobre 🩵❤️"),
	OPINION % ("Pusta", "5", ""),
])


CAST = """<div class="castRoleListElement__header"><a href="/person/x" data-person-source>Keanu Reeves</a><div class="castRoleListElement__roles">
<span data-role-source><a href="/character/x" class="link"> Neo </a></span></div></div>
<div class="castRoleListElement__header"><a href="/person/y" data-person-source>Ada N&oacute;żka</a><div class="castRoleListElement__roles"><span data-n-id="1">Wyrocznia</span></div></div>
<div class="castRoleListElement__header"><a href="/person/z" data-person-source>Jan Kot</a><div class="castRoleListElement__roles"></div></div>"""


CHANNELS = [{"id": 3, "name": "Polsat"}, {"id": 4, "name": "TVN"}]
PROVIDERS = [
	{"id": 2, "displayName": "Netflix", "order": 1, "abonaments": "3700,5500"},
	{"id": 7, "displayName": "TVP VOD", "order": 7, "abonaments": "1299"},
	{"id": 6, "displayName": "Player", "order": 6},
	{"id": 11, "displayName": "Chili", "order": 30},
]


def fakeFetch(url):
	if url.endswith("/cast/actors"):
		return CAST
	if url.endswith("/opinie"):
		return PAGE
	if re.search(r"/film/x-1-\d+$", url):
		return '<a class="availabilityInfoButton inverted" data-type="cinema">'
	data = fakeApi(url[len(filmweb.API):])
	return None if data is None else json.dumps(data)


def fakeApi(path):
	if path == "/channels":
		return CHANNELS
	if path == "/vod/providers/list":
		return PROVIDERS
	if path.endswith("/tv"):
		return [{"channel": 3, "zonedStartTime": "2099-01-03T15:15:00+01:00"}] if "/628/" in path else []
	if path.startswith("/vod/film/"):
		return [{"vodProvider": 2, "start": "2020-01-01T00:00:00"}] if "/628/" in path else []
	if path.startswith("/live/search?query="):
		ids = SEARCH.get(unquote(path.split("=", 1)[1]), [])
		return {"total": len(ids), "searchHits": [{"id": i, "type": INFO[i]["type"], "matchedTitle": INFO[i]["title"]} for i in ids]}
	if path.endswith("/info"):
		return INFO[int(path.split("/")[2])]
	if path.endswith("/critics/rating"):
		return {"count": 90, "rate": 8.06667} if "/628/" in path else None
	if path.endswith("/rating"):
		return {"count": 872129, "rate": 7.60197, "countVote1": 15656, "countVote8": 226219, "countVote10": 113110}
	if path.endswith("/preview"):
		return {"genres": [{"name": {"text": "Sci-Fi"}}], "duration": DURATION.get(int(path.split("/")[2]), 136), "directors": [{"name": "Lana Wachowski"}], "plotOrDescriptionSynopsis": "Haker poznaje prawdę."}
	if path.endswith("/description"):
		return {"synopsis": "Neo ([person=87]Keanu Reeves[/person]) jest hakerem.\r\n\r\n\r\n"} if "/628/" in path else None
	raise AssertionError(path)


class TitleTest(unittest.TestCase):
	def test_clean(self):
		for name, expected in {
			"Matrix": "Matrix",
			"Matrix (1999)": "Matrix",
			"Film: Matrix HD": "Matrix",
			"Gra o tron, sezon 2, odc. 5": "Gra o tron",
			"Gra o tron S02E05": "Gra o tron",
			"Ranczo (12)": "Ranczo",
			"M jak miłość - odcinek 1500": "M jak miłość",
			"Znachor - film obyczajowy": "Znachor",
			"\x86Matrix\x87": "Matrix",
			"Ocean's 11": "Ocean's 11",
			"1917": "1917",
			"Seria niefortunnych zdarzeń": "Seria niefortunnych zdarzeń",
			"Spider-Man: Bez drogi do domu": "Spider-Man: Bez drogi do domu",
			"Epidemia": "Epidemia",
		}.items():
			self.assertEqual(cleanTitle(name), expected)

	def test_count(self):
		self.assertEqual([formatCount(n) for n in (1, 3, 12, 25, 872129, 1250000)],
			["1 ocena", "3 oceny", "12 ocen", "25 ocen", "872 tys. ocen", "1,2 mln ocen"])


	def test_file(self):
		for name, expected in {
			"Matrix.1999.1080p.BluRay.x264-GRUPA.mkv": [("Matrix 1999", ""), ("Matrix", "1999")],
			"Znachor (1981) [1080p] Lektor PL.avi": [("Znachor", "1981")],
			"[2023] Znachor.mp4": [("Znachor", "2023")],
			"1917.mkv": [("1917", "")],
			"1917 (2019).mkv": [("1917", "2019")],
			"Epoka_lodowcowa_2_DVDRip.XviD.avi": [("Epoka lodowcowa 2", "")],
			"Gra.o.tron.S01E02.1080p.WEB.mkv": [("Gra o tron S01E02", "")],
			"20261227 1205 - TV PULS HD - Zakonnica w przebraniu.ts": [("Zakonnica w przebraniu", "")],
			"Mr. Nobody.mkv": [("Mr. Nobody", "")],
			"(1981).mkv": [("(1981)", "")],
			"1080p.mkv": [("1080p", "")],
			"Matrix": [("Matrix", "")],
		}.items():
			self.assertEqual(fileTitles(name), expected)


class ImdbTest(unittest.TestCase):
	def setUp(self):
		self.movie = FilmwebClient(fakeFetch).movie(628)
		self.queries = []

	def client(self, *answers):
		answers = list(answers)

		def fetch(query):
			self.queries.append(query)
			return answers.pop(0)
		return imdb.ImdbClient(fetch)

	def test_rate(self):
		client = self.client({"Response": "True", "Title": "The Matrix", "Year": "1999", "imdbRating": "8.7"})
		self.assertEqual([client.rate(self.movie, "k"), client.rate(self.movie, "k")], [8.7, 8.7])
		self.assertEqual(self.queries, [{"t": "The Matrix", "type": "movie", "y": 1999, "apikey": "k"}])

	def test_year_shift_and_wrong_film(self):
		missing = {"Response": "False", "Error": "Movie not found!"}
		shifted = {"Response": "True", "Title": "The Matrix", "Year": "1998", "imdbRating": "8.7"}
		self.assertEqual(self.client(missing, shifted).rate(self.movie, "k"), 8.7)
		other = {"Response": "True", "Title": "Inny film", "Year": "1999", "imdbRating": "3.0", "Director": "Lana Wachowski, Ktoś"}
		self.assertIsNone(self.client(other, missing).rate(self.movie, "k", ["Jan Kot"]))
		self.assertEqual(self.client(other).rate(self.movie, "k", lambda: ["Lana Wachowski"]), 3.0)
		self.assertIsNone(self.client(dict(shifted, Year="2015"), dict(shifted, Year="2015")).rate(self.movie, "k"))
		self.assertIsNone(self.client(dict(shifted, imdbRating="N/A")).rate(self.movie, "k"))

	def test_key_errors(self):
		for message, expected in (("Invalid API key!", "nie przyjął"), ("Request limit reached!", "limit")):
			client = self.client({"Response": "False", "Error": message}, {"Response": "True"})
			with self.assertRaisesRegex(imdb.ImdbError, expected):
				client.rate(self.movie, "tajny")
			self.assertIsNone(client.rate(self.movie, "tajny"))  # Bez kolejnego zapytania.
			client.check("tajny")

	def test_download_errors_hide_key(self):
		error = HTTPError(imdb.API + "apikey=tajny", 401, "x", {}, io.BytesIO(b'{"Response":"False","Error":"Invalid API key!"}'))
		with mock.patch.object(imdb, "urlopen", side_effect=error):
			self.assertEqual(imdb.download({"apikey": "tajny"})["Error"], "Invalid API key!")
		for error in (HTTPError(imdb.API + "apikey=tajny", 503, "x", {}, None), OSError("brak")):
			with mock.patch.object(imdb, "urlopen", side_effect=error), self.assertRaises(imdb.ImdbError) as caught:
				imdb.download({"apikey": "tajny"})
			self.assertNotIn("tajny", str(caught.exception))


class DiskTest(unittest.TestCase):
	def test_list(self):
		with tempfile.TemporaryDirectory() as root:
			for path in ("Seriale", ".Trash", "Płyta (1999)/VIDEO_TS"):
				os.makedirs(os.path.join(root, path))
			for name, text in {"b.mkv": "", "opis.txt": "", ".x.mkv": "", "1.ts": "", "1.ts.meta": "1:0:1:\nAlfa\nopis\n", "2.TS": ""}.items():
				with open(os.path.join(root, name), "w") as target:
					target.write(text)
			self.assertEqual([(entry.name, entry.folder) for entry in disk.listMovies(root)],
				[("Seriale", True), ("2.TS", False), ("Alfa", False), ("b.mkv", False), ("Płyta (1999)", False)])
		self.assertRaises(OSError, disk.listMovies, root)
		self.assertTrue(disk.isInside("/media/hdd/movie/x", "/media/hdd/movie/"))
		self.assertFalse(disk.isInside("/media/hdd/movie2", "/media/hdd/movie/"))


	def test_requests(self):
		fargo = [("Fargo", "serial")]
		tree = {
			"Fargo/Sezon 1/01.mkv": fargo,
			"Fargo/Sezon 1/S01E02 - Pilot.mkv": fargo,
			"Fargo/Sezon 1": fargo,
			"Fargo": fargo,
			"Fargo.S02.1080p.WEB/Fargo.S02E03.1080p.mkv": fargo,
			"Fargo.S02.1080p.WEB": fargo,
			"Fargo - Season 1 (2014)/a.mkv": [("Fargo", "serial 2014")],
			"Fargo (1996)/x.mkv": [("x", "")],
			"Fargo (1996)": [("Fargo", "1996")],
			"The.Office.US/The.Office.US.1x02.mkv": [("The Office", "serial")],
			"Stranger Things 4/E01.mkv": [("Stranger Things 4", "serial"), ("Stranger Things", "serial")],
			"Czterej pancerni/01 - Zaloga.avi": [("01 - Zaloga", ""), ("Czterej pancerni", "serial")],
			"Czterej pancerni/02 - Radosc.avi": [("02 - Radosc", ""), ("Czterej pancerni", "serial")],
			"Filmy/300.mkv": [("300", "")],
			"Filmy/12 malp.mkv": [("12 malp", "")],
			"Seriale/S01E01.mkv": [("S01E01", "")],
			"Sezon na misia": [("Sezon na misia", "")],
		}
		with tempfile.TemporaryDirectory() as root:
			for name in tree:
				path = os.path.join(root, name)
				if name.endswith((".mkv", ".avi")):
					os.makedirs(os.path.dirname(path), exist_ok=True)
					open(path, "w").close()
				else:
					os.makedirs(path, exist_ok=True)
			for name, expected in tree.items():
				self.assertEqual(disk.pathRequests(os.path.join(root, name)), expected, name)
			for name in ("Fargo/Sezon 1/01.mkv", "Fargo/Sezon 1/", "Fargo.S02.1080p.WEB/Fargo.S02E03.1080p.mkv", "Fargo (1996)"):
				self.assertEqual(disk.pathTitle(os.path.join(root, name)), "Fargo", name)
		self.assertEqual(disk.folderRequests("/media/hdd/Sezon 1"), [])


class FindTest(unittest.TestCase):
	def setUp(self):
		self.client = FilmwebClient(fakeFetch)

	def test_film(self):
		movie = self.client.find("Matrix", "film science fiction, USA 1999")
		self.assertEqual(movie.id, 628)
		self.assertEqual(movie.summary(), "Filmweb: 7,6/10, krytycy 8,1/10 - Matrix (1999)")
		self.assertEqual(movie.summary(imdbRate=8.7), "Filmweb: 7,6/10, IMDb: 8,7/10, krytycy 8,1/10 - Matrix (1999)")
		self.assertNotIn("krytycy", movie.summary(critics=False))

	def test_year_decides(self):
		self.assertEqual(self.client.find("Znachor", "dramat, Polska 1981").id, 1)
		self.assertEqual(self.client.find("Znachor", "dramat, Polska 2023").id, 2)
		self.assertEqual(self.client.find("Znachor").id, 2)

	def test_series(self):
		self.assertEqual(self.client.find("Matrix odc. 3").id, 151046)
		self.assertEqual(self.client.find("Matrix", minutes=30).id, 151046)
		self.assertIsNone(self.client.find("Znachor", minutes=30))

	def test_short_films(self):
		self.assertEqual(self.client.find("Mamucia gwiazdka", minutes=25).id, 4)
		self.assertIsNone(self.client.find("Mamucia gwiazdka", minutes=15))
		self.assertIsNone(self.client.find("Panorama", minutes=25))
		self.assertEqual(self.client.find("Panorama", "film dokumentalny, 2020", minutes=25).id, 5)
		self.assertIsNone(self.client.find("Sport", minutes=10))
		self.assertIsNone(self.client.find("Znachor", "Polska 1981", minutes=30))

	def test_roman_numbers(self):
		self.assertEqual(self.client.find("Zasady walki 2 - Zdrada", minutes=135).id, 7)
		self.assertEqual(self.client.find("Rocky 3").id, 3)
		self.assertIsNone(self.client.find("Rocky 2"))
		self.assertIsNone(self.client.find("Zasady walki 3 - Zdrada"))
		self.assertEqual(filmweb.similarity("Część I", "Część 1"), 1.0)
		self.assertEqual(filmweb.normalize("Flip i Flap"), "flip i flap")

	def test_number_confuses_search(self):
		self.assertEqual(self.client.find("Zasady walki 3 - Kara", minutes=135).id, 8)

	def test_missing_subtitle(self):
		self.assertEqual(self.client.find("Zasady walki 3").id, 8)
		self.assertIsNone(self.client.find("Zasady walki"))

	def test_rejects_other_part_and_unknown(self):
		self.assertIsNone(self.client.find("Rocky II"))
		self.assertIsNone(self.client.find("Nie ma takiego filmu"))

	def test_cache(self):
		fetch = mock.Mock(side_effect=fakeFetch)
		client = FilmwebClient(fetch)
		client.find("Matrix")
		calls = fetch.call_count
		client.find("Matrix")
		self.assertEqual(fetch.call_count, calls)

	def test_network_error(self):
		with mock.patch.object(filmweb, "urlopen", side_effect=OSError("brak sieci")):
			with self.assertRaises(FilmwebError):
				FilmwebClient().find("Matrix")


	def test_not_json(self):
		with self.assertRaises(FilmwebError):
			FilmwebClient(lambda url: "<html>").find("Matrix")

	def test_poster_address(self):
		self.assertEqual(filmweb.posterUrl("/06/28/628/7685907_1.$.jpg"), "https://fwcdn.pl/fpo/06/28/628/7685907_1.5.jpg")
		for body, expected in ((b"\xff\xd8abc", b"\xff\xd8abc"), (b"<xml>", None), (None, None)):
			with mock.patch.object(filmweb, "downloadBytes", return_value=body):
				self.assertEqual(filmweb.downloadPoster("/a.$.jpg"), expected)
		self.assertIsNone(filmweb.downloadPoster(""))

	def test_share(self):
		self.assertEqual([filmweb.formatShare(n, 1000) for n in (0, 4, 10, 275)], ["0%", "<1%", "1%", "28%"])

	def test_opinions(self):
		opinions = parseOpinions(PAGE)
		self.assertEqual([(o.user, o.rate, o.likes, o.date, o.text) for o in opinions], [
			("Jan & Ola", 7, 44, "2026-03-13", 'Klasyka gatunków\n"Super"'),
			("Zdrajca", 9, 44, "2026-03-13", None),
			("BezOceny", 0, 44, "2026-03-13", "Dobre"),
		])


class AvailabilityTest(unittest.TestCase):
	def pay(self, kind, price=0, currency=0):
		return {"currency": currency, "price": price, kind: True}

	def test_offers(self):
		now = time.mktime((2026, 12, 30, 12, 0, 0, 0, 0, -1))
		items = [
			{"vodProvider": 11, "start": "2021-04-27T14:16:15", "payments": [self.pay("buy", 3990), self.pay("rent", 990), self.pay("rent", 690), self.pay("buy", 100, currency=1)]},
			{"vodProvider": 2, "start": "2021-04-27T14:16:15"},
			{"vodProvider": 7, "start": "2010-04-13T15:00:00", "end": "2120-04-13T14:36:01", "payments": [self.pay("subscription", 1299), self.pay("free")]},
			{"vodProvider": 6, "start": "2010-04-13T15:00:00", "end": "2026-12-29T23:59:00", "payments": [self.pay("rent", 1000)]},  # Wygasła.
			{"vodProvider": 6, "start": "2027-01-15T00:00:00"},
			{"vodProvider": 999, "start": "2021-04-27T14:16:15"},
		]
		offers = filmweb.parseOffers(items, PROVIDERS, now)
		self.assertEqual([filmweb.formatOffer(offer) for offer in offers], [
			"TVP VOD - za darmo, w abonamencie",
			"Netflix - w abonamencie",
			"Chili - wypożyczenie od 6,90 zł, zakup od 39,90 zł",
			"Player (od 15.01.2027)",
		])

	def test_broadcasts(self):
		now = time.mktime((2026, 12, 30, 12, 0, 0, 0, 0, -1))

		def item(channel, seconds):
			return {"channel": channel, "zonedStartTime": filmweb.datetime.fromtimestamp(now + seconds).astimezone().isoformat()}
		broadcasts = filmweb.parseBroadcasts([item(4, 86400), item(3, 3600), item(3, -60), {"channel": 3, "zonedStartTime": None}], CHANNELS, now)
		self.assertEqual([filmweb.formatBroadcast(broadcast, now) for broadcast in broadcasts], ["dziś, 13:00 - Polsat", "czw. 31.12, 12:00 - TVN"])
		text = filmweb.formatAvailability(filmweb.Availability(broadcasts * 6, []), now)
		self.assertTrue(text.endswith("i kolejne emisje: 2"))

	def test_client(self):
		client = FilmwebClient(fakeFetch)
		old = client.availability(client.movie(628))
		self.assertEqual(([b.channel for b in old.broadcasts], [o.name for o in old.offers], old.inCinemas), (["Polsat"], ["Netflix"], False))
		movie = client.movie(1)
		movie.year = time.localtime().tm_year
		self.assertIn("W kinach", filmweb.formatAvailability(client.availability(movie), time.time()))
		self.assertFalse(filmweb.isInCinemas('<a class="availabilityInfoButton " data-type="vod">'))


class UpdaterTest(unittest.TestCase):
	def latest(self, version, file="x_9.0_all.ipk"):
		data = {"version": version, "file": file, "sha256": "00", "notes": "Nowości"}
		return mock.patch.object(updater, "read", return_value=json.dumps(data).encode())

	def test_versions(self):
		self.assertGreater(updater.versionTuple("1.10"), updater.versionTuple("1.9"))
		self.assertGreater(updater.versionTuple("1.2.1"), updater.versionTuple("1.2"))
		with self.latest("9.0"):
			self.assertEqual(updater.newerRelease().url, updater.DIST + "x_9.0_all.ipk")
		for version in (updater.VERSION, "0.1"):
			with self.latest(version):
				self.assertIsNone(updater.newerRelease())

	def test_bad_answer(self):
		with mock.patch.object(updater, "read", return_value=b"<html>"), self.assertRaises(updater.UpdateError):
			updater.newerRelease()

	def test_download(self):
		content = b"!<arch>\nabc"
		digest = updater.sha256(content).hexdigest()
		with tempfile.TemporaryDirectory() as folder, mock.patch.object(updater, "PACKAGE", folder + "/x.ipk"):
			with mock.patch.object(updater, "read", return_value=content):
				updater.downloadRelease(updater.Release("9.0", "", digest, ""))
				with open(folder + "/x.ipk", "rb") as package:
					self.assertEqual(package.read(), content)
				with self.assertRaises(updater.UpdateError):
					updater.downloadRelease(updater.Release("9.0", "", "00", ""))


# --- Atrapy Enigmy2 ---

class Point:
	def __init__(self, x, y):
		self.x, self.y = (lambda: x), (lambda: y)


class Widget:
	def __init__(self, text=""):
		self.text = text
		self.visible = True
		self.instance = mock.Mock(position=lambda: Point(20, 300))

	def show(self):
		self.visible = True

	def hide(self):
		self.visible = False

	def setText(self, text):
		self.text = text

	def getText(self):
		return self.text

	def setValue(self, value):
		self.value = value

	def pageUp(self):
		pass

	pageDown = pageUp


class PicLoad:
	def __init__(self):
		self.callbacks = []
		self.PictureData = mock.Mock(get=lambda: self.callbacks)

	def setPara(self, values):
		pass

	def startDecode(self, path):
		return 0

	def getData(self):
		return "obraz"


class Timer:
	def __init__(self):
		self.callback = []
		self.running = False

	def start(self, delay, single):
		self.running = True

	def stop(self):
		self.running = False

	def fire(self):
		if self.running:
			self.running = False
			for function in self.callback:
				function()


class Screen(dict):
	def __init__(self, session):
		self.session = session
		self.onClose = []
		self.onLayoutFinish = []
		self.execing = True
		self.shown = True  # Pole Enigmy2: bez niego Screen.hide() nie schowa okna.

	def setTitle(self, title):
		pass

	def createGUIScreen(self):
		for method in self.onLayoutFinish:
			# Tak samo robi Screens/Screen.py: wszystko poza metodami trafia do exec().
			if not isinstance(method, type(self.close)):
				exec(method, globals(), locals())
			else:
				method()

	def close(self):
		for function in self.onClose:
			function()


class EventViewBase:
	def setEvent(self, event):
		self.event = event
		self["epg_description"].setText("%s\n\n%s" % (event.getEventName(), event.getExtendedDescription()))
		self["FullDescription"].setText(event.getExtendedDescription())


NOW = int(time.time())


class Event:
	def __init__(self, name, text="", duration=7200, genres=()):
		self.name, self.text, self.duration, self.genres = name, text, duration, list(genres)

	def getEventName(self):
		return self.name

	def getShortDescription(self):
		return ""

	def getExtendedDescription(self):
		return self.text

	def getDuration(self):
		return self.duration

	def getBeginTime(self):
		return NOW

	def getGenreDataList(self):
		return self.genres


class Node:
	pass


def stub(name, **attributes):
	module = types.ModuleType(name)
	module.__dict__.update(attributes)
	return module


class Value:
	def __init__(self, default):
		self.value = default


class Descriptor:
	WHERE_EXTENSIONSMENU, WHERE_PLUGINMENU, WHERE_MOVIELIST, WHERE_SESSIONSTART, WHERE_EVENTINFO = 1, 3, 4, 8, 12

	def __init__(self, **kwargs):
		self.__dict__.update(kwargs)


class Reference:
	mustDescent = 1

	def __init__(self, kind, flags, path):
		self.path, self.flags = path, flags

	def getPath(self):
		return self.path


class Setup(Screen):
	def __init__(self, session, setup, plugin=None):
		Screen.__init__(self, session)
		self["config"] = mock.Mock()

	def keySelect(self):
		self.selected = True


def loadPlugin():
	from twisted.internet import defer
	config = Node()
	config.plugins = Node()
	pending = []

	def deferToThread(function, *args):
		deferred = defer.Deferred()
		pending.append(lambda: defer.maybeDeferred(function, *args).chainDeferred(deferred))
		return deferred

	modules = {
		"enigma": stub("enigma", eTimer=Timer, ePoint=Point, eServiceCenter=mock.Mock(), eServiceReference=Reference, ePicLoad=PicLoad, eEPGCache=mock.Mock()),
		"twisted.internet.threads": stub("threads", deferToThread=deferToThread),
		"Components": stub("Components"),
		"Components.ActionMap": stub("a", ActionMap=lambda *args: args),
		"Components.config": stub("c", ConfigSubsection=Node, ConfigYesNo=Value, ConfigDirectory=Value, ConfigPassword=lambda default, fixed_size: Value(default), ConfigSelection=lambda default, choices: Value(default), config=config),
		"Components.Label": stub("l", Label=Widget),
		"Components.MenuList": stub("ml", MenuList=lambda items: mock.Mock(items=items)),
		"Components.Pixmap": stub("px", Pixmap=Widget),
		"Components.ProgressBar": stub("pb", ProgressBar=Widget),
		"Components.ScrollLabel": stub("s", ScrollLabel=Widget),
		"Components.Sources": stub("cs"),
		"Components.Sources.StaticText": stub("st", StaticText=Widget),
		"Components.UsageConfig": stub("uc", defaultMoviePath=lambda: "/media/hdd/movie/"),
		"Screens.LocationBox": stub("lb", LocationBox="LocationBox"),
		"Plugins": stub("P"),
		"Plugins.Plugin": stub("PP", PluginDescriptor=Descriptor),
		"ServiceReference": stub("sr", ServiceReference=lambda reference: mock.Mock(getServiceName=lambda: "Polsat")),
		"Screens": stub("S"),
		"Screens.ChoiceBox": stub("cb", ChoiceBox="ChoiceBox"),
		"Screens.Console": stub("co", Console="Console"),
		"Screens.EventView": stub("ev", EventViewBase=type("EventViewBase", (EventViewBase,), {})),
		"Screens.MessageBox": stub("mb", MessageBox=mock.Mock(TYPE_YESNO=0, TYPE_INFO=1, TYPE_ERROR=3)),
		"Screens.MovieSelection": stub("ms", MovieSelection=type("MovieSelection", (), {"_callButton": lambda self, name: self.called.append(name)})),
		"Screens.Screen": stub("sc", Screen=Screen),
		"Screens.Setup": stub("se", Setup=Setup),
		"Screens.Standby": stub("sb", QUIT_RESTART=3, TryQuitMainloop="TryQuitMainloop"),
		"Screens.VirtualKeyBoard": stub("vk", VirtualKeyBoard="VirtualKeyBoard"),
	}
	sys.modules.pop("Filmweb.plugin", None)
	with mock.patch.dict(sys.modules, modules):
		plugin = importlib.import_module("Filmweb.plugin")
		plugin.sessionStart()  # Tu działa import MovieSelection wewnątrz funkcji.
		plugin.MovieSelectionForTest = sys.modules["Screens.MovieSelection"].MovieSelection
	plugin.client = FilmwebClient(fakeFetch)
	plugin.config.plugins.filmweb.checkUpdates.value = False
	plugin.downloadPoster = lambda path: b"\xff\xd8" if path else None
	plugin.POSTER_FILE = os.devnull

	def flush():
		while pending:
			pending.pop(0)()
	return plugin, flush


class PluginTest(unittest.TestCase):
	def setUp(self):
		self.plugin, self.flush = loadPlugin()
		self.plugin.sessionStart(reason=0, session=None)
		self.plugin.sessionStart(reason=0, session=None)  # Podwójne wywołanie nie może zdublować oceny.

		class View(Screen, self.plugin.EventViewBase):
			pass
		self.view = View(None)
		self.view["epg_description"] = Widget()
		self.view["FullDescription"] = Widget()

	def show(self, event):
		self.view.setEvent(event)
		self.view.filmwebTimer.fire()
		self.flush()
		return self.view["epg_description"].text

	def test_event_view(self):
		text = self.show(Event("Matrix", "Film SF, USA 1999"))
		self.assertEqual(text, "Matrix\nFilmweb: 7,6/10, krytycy 8,1/10 - Matrix (1999)\n\nFilm SF, USA 1999")
		self.assertTrue(self.view["FullDescription"].text.startswith("Filmweb: 7,6/10"))

	def test_event_view_color(self):
		self.view["epg_description"].getForegroundColor = lambda: 0x00EFEFEF
		text = self.show(Event("Matrix", "Film SF, USA 1999"))
		self.assertEqual(text, "Matrix\n\\c00FFC200Filmweb: 7,6/10, krytycy 8,1/10 - Matrix (1999)\\c00EFEFEF\n\nFilm SF, USA 1999")
		self.plugin.config.plugins.filmweb.summaryColor.value = "0050E050"
		self.assertIn("\\c0050E050Filmweb: 7,6", self.show(Event("Matrix")))
		self.plugin.config.plugins.filmweb.summaryColor.value = "skin"
		self.assertNotIn("\\c", self.show(Event("Matrix")))

	def test_event_view_imdb(self):
		self.plugin.config.plugins.filmweb.omdbKey.value = " klucz "
		self.plugin.imdb = imdb.ImdbClient(lambda query: {"Response": "True", "Title": "The Matrix", "Year": "1999", "imdbRating": "8.7"} if query["apikey"] == "klucz" else {})
		self.assertIn("Filmweb: 7,6/10, IMDb: 8,7/10, krytycy", self.show(Event("Matrix")))
		self.plugin.imdb = mock.Mock(rate=mock.Mock(side_effect=self.plugin.ImdbError("awaria")))
		self.assertIn("Filmweb: 7,6/10, krytycy", self.show(Event("Matrix")))

	def test_key_check(self):
		screen = self.window("Matrix")
		for answer, expected in (({"Response": "True"}, "działa"), ({"Response": "False", "Error": "Invalid API key!"}, "nie przyjął")):
			self.plugin.imdb = imdb.ImdbClient(lambda query: answer)
			screen.openSetup()
			self.plugin.config.plugins.filmweb.omdbKey.value += "x"
			screen.settingsClosed()
			self.flush()
			self.assertIn(expected, screen.session.open.call_args[0][1])

	def test_event_view_skips(self):
		for event in (Event("Matrix", duration=300), Event("Matrix", genres=[(2, 0, 0, 0)]), Event("Znachor", duration=1800)):
			self.assertNotIn("Filmweb", self.show(event))
		self.plugin.config.plugins.filmweb.showInEventView.value = False
		self.assertNotIn("Filmweb", self.show(Event("Matrix")))

	def test_late_answer_is_ignored(self):
		self.view.setEvent(Event("Matrix"))
		self.view.filmwebTimer.fire()
		self.view.setEvent(Event("Wiadomości"))
		self.flush()
		self.assertNotIn("Filmweb", self.view["epg_description"].text)
		self.view.setEvent(Event("Matrix"))
		self.view.filmwebTimer.fire()
		self.view.close()
		self.flush()
		self.assertNotIn("Filmweb", self.view["epg_description"].text)

	def window(self, *args, **kwargs):
		screen = self.plugin.FilmwebScreen(mock.Mock(), *args, **kwargs)
		screen.createGUIScreen()
		self.flush()
		return screen

	def test_window(self):
		screen = self.window("Matrix", "USA 1999")
		self.assertIs(screen.shown, True)
		self.assertEqual(screen["rate"].text, "7,6")
		self.assertIn("Krytycy: 8,1", screen["votes"].text)
		self.assertIn("The Matrix  |  Sci-Fi  |  136 min", screen["subtitle"].text)
		self.assertEqual(screen["description"].text,
			"Neo (Keanu Reeves) jest hakerem.\n\nReżyseria: Lana Wachowski\n\nObsada:\nKeanu Reeves - Neo\nAda Nóżka - Wyrocznia\nJan Kot")
		screen.chooseResult()
		self.flush()
		results = screen.session.openWithCallback.call_args[1]["list"]
		self.assertEqual(results[2], ("Matrix (1993, serial)", 151046))
		screen.resultChosen(None)
		self.assertEqual(screen["rate"].text, "7,6")
		self.assertIn("872 tys.", screen["votes"].text)
		screen.resultChosen(results[1])
		self.flush()
		self.assertEqual(screen["title"].text, "Matrix Reaktywacja (2003)")

	def test_chart_and_opinions(self):
		screen = self.window("Matrix", "USA 1999")
		self.assertEqual([screen["bar%d" % note].value for note in (1, 2, 8, 10)], [7, 0, 100, 50])
		self.assertEqual([screen["share%d" % note].text for note in (1, 2, 8, 10)], ["4%", "0%", "64%", "32%"])
		screen.switchTab()
		self.flush()
		text = screen["description"].text
		self.assertTrue(text.startswith("7/10  Jan & Ola  (2026-03-13, polubienia: 44)\nKlasyka"))
		self.assertIn("9/10  Zdrajca  (2026-03-13, polubienia: 44)\n[Opinia zdradza", text)
		self.assertIn("bez oceny  BezOceny", text)
		self.assertEqual(screen["key_blue"].text, "Gdzie obejrzeć")
		screen.switchTab()
		self.flush()
		self.assertIn("Polsat\n\nW internecie\nNetflix - w abonamencie", screen["description"].text)
		screen.switchTab()
		self.assertTrue(screen["description"].text.startswith("Neo (Keanu"))
		screen.openMenu()
		choices = dict(screen.session.openWithCallback.call_args[1]["list"])
		screen.menuChosen(("Gdzie obejrzeć", choices["Gdzie obejrzeć"]))
		self.flush()
		self.assertIn("Netflix", screen["description"].text)
		screen.switchTab()
		for _press in range(3):
			screen.switchTab()
		self.flush()  # Odpowiedzi przyszły po powrocie do opisu.
		self.assertTrue(screen["description"].text.startswith("Neo (Keanu"))

	def test_poster(self):
		screen = self.window("Matrix", "USA 1999")
		self.assertFalse(screen["poster"].visible)
		screen.picLoad.callbacks[0]()
		self.assertTrue(screen["poster"].visible)
		screen["poster"].instance.setPixmap.assert_called_with("obraz")
		screen.titleEntered("Znachor")  # Ten film w teście nie ma okładki.
		self.flush()
		self.assertFalse(screen["poster"].visible)
		screen.posterDecoded()
		self.assertFalse(screen["poster"].visible)

	def test_programmes(self):
		reference = mock.Mock(toString=lambda: "1:0:1")
		lookup = self.plugin.eEPGCache.getInstance().lookupEvent
		lookup.return_value = [
			(NOW + 9000, 1800, "Matrix", "", ""),
			(NOW, 7200, "Matrix", "USA 1999", None),
			(NOW + 7200, 1800, "Znachor", "", ""),
			(NOW + 90000, 9000, "Znachor", "Polska 1981", ""),
		]
		screen = self.window("Matrix", "USA 1999", reference, NOW)
		self.assertEqual(lookup.call_args[0][0][1][0], "1:0:1")
		self.assertIn("Polsat", screen["event"].text)
		screen.previousProgramme()
		self.assertEqual((screen.position, screen["rate"].text), (0, "7,6"))

		def go(step):
			step()
			self.assertEqual(screen["rate"].text, "")
			screen.browseTimer.fire()
			self.flush()
			return screen["title"].text
		self.assertEqual(go(screen.nextProgramme), "Znachor")  # Pół godziny to nie film.
		self.assertIn("Nie znaleziono", screen["votes"].text)
		self.assertEqual(go(screen.nextProgramme), "Matrix (1993)")  # Krótka audycja: serial.
		self.assertEqual(go(screen.nextProgramme), "Znachor (1981)")
		screen.nextProgramme()
		self.assertEqual(screen.position, 3)

		screen.chooseProgramme()
		choices = screen.session.openWithCallback.call_args[1]
		self.assertEqual((len(choices["list"]), choices["selection"]), (4, 3))
		self.assertEqual(go(lambda: screen.programmeChosen(choices["list"][0])), "Matrix (1999)")

		screen.nextProgramme()  # Szybkie przejście dalej: liczy się tylko ostatnia audycja.
		screen.browseTimer.fire()
		screen.selectProgramme(3)
		self.flush()
		self.assertEqual(screen["rate"].text, "")
		screen.browseTimer.fire()
		self.flush()
		self.assertEqual(screen["title"].text, "Znachor (1981)")

	def test_no_programmes(self):
		screen = self.window("Matrix")
		screen.nextProgramme()
		screen.previousProgramme()
		screen.chooseProgramme()
		screen.session.openWithCallback.assert_not_called()
		self.assertEqual(screen["rate"].text, "7,6")

	def test_extras_fail_quietly(self):
		def fetch(url):
			if url.endswith(("/description", "/actors")):
				raise FilmwebError("awaria")
			return fakeFetch(url)
		self.plugin.client = FilmwebClient(fetch)
		self.assertTrue(self.window("Matrix")["description"].text.startswith("Haker poznaje"))

	def test_update(self):
		screen = self.window("Matrix")
		release = updater.Release("9.0", "", "", "Nowości")
		with mock.patch.object(self.plugin, "newerRelease", return_value=release):
			screen.checkUpdate()
			self.flush()
		self.assertIn("9.0", screen.session.openWithCallback.call_args[0][2])
		with mock.patch.object(self.plugin, "downloadRelease", return_value=release) as download:
			screen.updateAccepted(False)
			self.flush()
			download.assert_not_called()
			screen.updateAccepted(True)
			self.flush()
		self.assertIn("opkg install /tmp/", screen.session.openWithCallback.call_args[1]["cmdlist"][0])
		screen.updateInstalled()  # Na dysku jest nadal stara wersja.
		self.assertIn("nie udała", screen.session.open.call_args[0][1])
		with mock.patch.object(self.plugin, "installedVersion", return_value="9.0"):
			screen.updateInstalled()
		self.assertIn("Zrestartować", screen.session.openWithCallback.call_args[0][2])

	def test_chart_setting(self):
		names = ["chartTitle", "note1", "bar1", "share10"]
		screen = self.window("Matrix")
		self.assertTrue(all(screen[name].visible for name in names))
		screen.openSetup()
		self.plugin.config.plugins.filmweb.showChart.value = False
		screen.session.openWithCallback.call_args[0][0]()
		self.flush()
		screen.session.open.assert_not_called()
		self.assertFalse(any(screen[name].visible for name in names))
		screen = self.window("Matrix")
		self.assertFalse(any(screen[name].visible for name in names))
		self.assertEqual(screen["rate"].text, "7,6")

	def test_description_moves_up_without_chart(self):
		screen = self.window("Matrix")
		screen["descriptionHigh"].instance.position = lambda: Point(224, 254)

		def state():
			tops = [screen[name].instance.move.call_args[0][0].y() for name in ("tab", "poster")]
			return screen["description"].visible, screen["descriptionHigh"].visible, tops
		self.assertEqual(state(), (True, False, [300, 300]))
		for _ in range(2):  # Ponowne zapisanie ustawień nie może przesuwać dalej.
			self.plugin.config.plugins.filmweb.showChart.value = False
			screen.applySettings()
			self.assertEqual(state(), (False, True, [254, 254]))
		self.assertEqual(screen["descriptionHigh"].text, screen["description"].text)
		self.assertTrue(screen["descriptionHigh"].text.startswith("Neo"))
		self.plugin.config.plugins.filmweb.showChart.value = True
		screen.applySettings()
		self.assertEqual(state(), (True, False, [300, 300]))

	def test_update_popup(self):
		self.plugin.config.plugins.filmweb.checkUpdates.value = True
		with mock.patch.object(self.plugin, "newerRelease", return_value=None):
			self.window("Matrix").session.openWithCallback.assert_not_called()
		with mock.patch.object(self.plugin, "newerRelease", return_value=updater.Release("9.0", "", "", "Nowości")):
			screen = self.window("Matrix")
			self.assertIn("9.0", screen.session.openWithCallback.call_args[0][2])
			screen.session.openWithCallback.reset_mock()
			screen.execing = False  # Na wierzchu jest inne okno.
			screen.firstLookup()
			self.flush()
			screen.updateTimer.fire()
			screen.session.openWithCallback.assert_not_called()
			screen.execing = True
			screen.updateTimer.fire()
			screen.session.openWithCallback.assert_called_once()
			screen.updateAccepted(False)
			screen = self.window("Matrix")
			screen.session.openWithCallback.assert_not_called()
			screen.checkUpdate()  # Ręcznie można wrócić do odrzuconej wersji.
			self.flush()
			screen.session.openWithCallback.assert_called_once()

	def test_skin_matches_widgets(self):
		screen = self.window("Matrix")
		names = set(re.findall(r'(?:name|source)="(\w+)"', self.plugin.FilmwebScreen.skin)) - {"FilmwebScreen"}
		self.assertEqual(names, set(screen) - {"actions", "epgActions"})

	def test_update_error(self):
		screen = self.window("Matrix")
		with mock.patch.object(self.plugin, "newerRelease", side_effect=updater.UpdateError("Brak połączenia z GitHubem")):
			screen.checkUpdate()
			self.flush()
			self.assertIn("GitHubem", screen.session.open.call_args[0][1])
			screen.session.open.reset_mock()
			self.plugin.config.plugins.filmweb.checkUpdates.value = True
			screen.firstLookup()  # Automatyczne sprawdzanie nie pokazuje błędów.
			self.flush()
			screen.session.open.assert_not_called()

	def test_disk(self):
		screen = self.window("Znachor", "Polska 1981")
		with tempfile.TemporaryDirectory() as root:
			os.makedirs(os.path.join(root, "Filmy"))
			os.makedirs(os.path.join(root, "Fargo/Sezon 1"))
			for name in ("Fargo/Sezon 1/01.mkv", "Filmy/Matrix.1999.1080p.mkv", "Filmy/Nieznany.avi", "nagranie.ts"):
				open(os.path.join(root, name), "w").close()
			self.plugin.config.plugins.filmweb.movieFolder.value = root + "/"
			opened = screen.session.openWithCallback

			def names():
				return [name for name, _entry in opened.call_args[0][3]]

			def choose(index, action="open"):
				self.assertEqual(opened.call_args[0][1], self.plugin.FilmwebDisk)
				screen.diskChosen(opened.call_args[0][3][index][1], action)
				self.flush()
			screen.openDisk()
			self.flush()
			self.assertEqual(names(), ["[Fargo]", "[Filmy]", "nagranie.ts"])
			choose(0, "rate")  # Ocena folderu bez wchodzenia do niego.
			self.assertEqual((screen["title"].text, screen["event"].text), ("Fargo (2014)", "Dysk: Fargo"))
			screen.openDisk()
			self.flush()
			self.assertEqual((names()[0], opened.call_args[0][4]), ("[Fargo]", 0))
			choose(0)
			self.assertEqual(names(), ["[..]", "[Sezon 1]"])
			screen.clearMovie("")
			choose(0, "rate")  # Zielony na [..] ocenia otwarty folder.
			self.assertEqual(screen["title"].text, "Fargo (2014)")
			choose(0)
			screen.diskChosen()  # EXIT
			choose(1)
			self.assertEqual(names(), ["[..]", "Matrix.1999.1080p.mkv", "Nieznany.avi"])
			choose(1)
			self.assertEqual(screen["title"].text, "Matrix (1999)")
			self.assertEqual(screen["event"].text, "Dysk: Matrix.1999.1080p.mkv")
			screen.openDisk()  # Wraca do ostatniego folderu i filmu.
			self.flush()
			self.assertEqual(opened.call_args[0][4], 1)
			choose(2)
			self.assertIn("Nie znaleziono", screen["votes"].text)
			self.assertEqual(screen.query, "Nieznany")
			choose(0)
			self.assertEqual((names()[1], opened.call_args[0][4]), ("[Filmy]", 1))
			info = self.plugin.eServiceCenter.getInstance().info.return_value
			info.getName.return_value = "Znachor"
			info.getEvent.return_value = Event("Znachor", "Polska 1981")
			choose(2)
			self.assertEqual(screen["title"].text, "Znachor (1981)")
			screen.openFolder(root + "/brak")
			self.flush()
			self.assertIn("Nie można odczytać", screen.session.open.call_args[0][1])
			opened.reset_mock()
			screen.openDisk()
			screen.execing = False
			self.flush()
			opened.assert_not_called()
			screen.execing = True
		screen.openDisk()  # Folderu już nie ma, więc trzeba wybrać inny.
		self.assertEqual(opened.call_args[0][1], "LocationBox")

	def test_disk_window(self):
		entry = disk.Entry("/x/Fargo", "Fargo", True)
		screen = self.plugin.FilmwebDisk(mock.Mock(), "Filmy", [("[..]", None), ("[Fargo]", entry)], 1)
		screen.createGUIScreen()
		screen["list"].moveToIndex.assert_called_with(1)
		names = set(re.findall(r'(?:name|source)="(\w+)"', screen.skin)) - {"FilmwebDisk"}
		self.assertEqual(names, set(screen) - {"actions"})
		screen.close = mock.Mock()
		screen["list"].getCurrent.return_value = ("[Fargo]", entry)
		screen.openCurrent()
		screen.rateCurrent()
		screen["list"].getCurrent.return_value = None
		screen.rateCurrent()
		self.assertEqual([call[0] for call in screen.close.call_args_list], [(entry, "open"), (entry, "rate")])

	def test_movie_list_button_on_folder(self):
		movies = self.plugin.MovieSelectionForTest()
		movies.called, movies.session = [], mock.Mock()
		button = "@" + self.plugin.NAME

		def press(name, item):
			movies.getCurrentSelection = lambda: item
			movies._callButton(name)
		folder = Reference(2, 1, "/media/hdd/movie/Fargo/")
		press(button, (folder, "info"))
		self.assertEqual(movies.called, [])
		self.assertEqual(self.window(**movies.session.open.call_args[1])["title"].text, "Fargo (1996)")
		movies.session.open.reset_mock()
		press(button, (folder, None))  # ".."
		press(button, (Reference(1, 0, "/x.mkv"), "info"))
		press(button, None)
		press("delete", (folder, "info"))
		self.assertEqual(movies.called, [button] * 3 + ["delete"])
		movies.session.open.assert_not_called()

	def test_folder_setting(self):
		setup = self.plugin.FilmwebSetup(mock.Mock())
		setup.getCurrentItem = lambda: None
		setup.keySelect()
		self.assertTrue(setup.selected)
		folder = self.plugin.config.plugins.filmweb.movieFolder
		setup.getCurrentItem = lambda: folder
		setup.keySelect()
		callback = setup.session.openWithCallback.call_args[0][0]
		callback(None)
		self.assertEqual(folder.value, "/media/hdd/movie/")
		callback("/media/usb/filmy/")
		self.assertEqual(folder.value, "/media/usb/filmy/")

	def test_movie_list(self):
		session = mock.Mock()
		self.plugin.movieList(session, Reference(4097, 0, "/media/hdd/Matrix.1999.mkv"))
		screen = self.window(**session.open.call_args[1])
		self.assertEqual(screen["title"].text, "Matrix (1999)")
		self.assertEqual(screen["event"].text, "Dysk: Matrix.1999.mkv")
		wheres = [plugin.where for plugin in self.plugin.Plugins()]
		self.assertIn(Descriptor.WHERE_MOVIELIST, wheres)

	def test_window_without_result_or_network(self):
		self.assertIn("Nie znaleziono", self.window("Nie ma takiego filmu")["votes"].text)
		self.assertIn("Brak tytułu", self.window("", "")["votes"].text)
		self.plugin.client = FilmwebClient(mock.Mock(side_effect=FilmwebError("Brak połączenia z Filmwebem")))
		self.assertIn("Brak połączenia", self.window("Matrix")["votes"].text)

	def test_infobar_call(self):
		session = mock.Mock()
		session.nav.getCurrentlyPlayingServiceReference().getPath.return_value = "/media/hdd/movie/x.ts"
		session.nav.getCurrentService().info().getEvent.return_value = Event("Matrix", "USA 1999")
		self.plugin.main(session, servicelist=None)
		self.assertEqual(session.open.call_args[0][1:], ("Matrix", "\nUSA 1999", None, NOW))


if __name__ == "__main__":
	unittest.main()
