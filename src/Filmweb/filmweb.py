# -*- coding: utf-8 -*-
"""Klient Filmwebu: czyszczenie tytułu z EPG, wyszukiwanie i pobieranie oceny.

Ten moduł nie importuje niczego z Enigmy2, więc można go uruchomić na komputerze:
    python3 filmweb.py "Matrix" "film science fiction, USA 1999"

Filmweb nie ma oficjalnego API. Używane są te same adresy, z których korzysta
strona www.filmweb.pl, więc mogą się zmienić bez zapowiedzi.
"""
import json
import re
import unicodedata
from collections import OrderedDict
from difflib import SequenceMatcher
from html import unescape
from threading import Lock
from time import time
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

try:
	from .version import VERSION
except ImportError:  # Uruchomienie jako skrypt.
	from version import VERSION

SITE = "https://www.filmweb.pl"
API = SITE + "/api/v1"
POSTERS = "https://fwcdn.pl/fpo"
HEADERS = {
	"User-Agent": "Mozilla/5.0 (Linux; Enigma2) FilmwebRating/" + VERSION,
	"Accept": "application/json",
	"x-locale": "pl_PL",
}
TIMEOUT = 8
CACHE_SIZE = 300
CACHE_TTL = 12 * 3600
MAX_CANDIDATES = 4  # Tyle wyników wyszukiwania sprawdzamy dokładnie (każdy to jedno zapytanie).
MIN_SCORE = 80
SHORT_SLOT = 60  # min; w krótszej audycji film musi się zmieścić, żeby dostać ocenę.


class FilmwebError(Exception):
	"""Filmweb nie odpowiedział albo odpowiedział czymś niezrozumiałym."""


# --- Tytuł i rok z EPG ------------------------------------------------------

_BRACKETS = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")
_EPISODE = re.compile(
	r"[\s,.:;\-–]*\b(?:"
	r"s\d{1,2}\s*[.,]?\s*e\d{1,3}"
	r"|(?:sezon|seria|season)\s+(?:\d+|[ivx]+)\b.*"
	r"|(?:odc|ep)(?:\.\s*|\s+)\d+.*"
	r"|(?:odcinek|episode)\s+\d+.*"
	r").*$", re.IGNORECASE)
_PREFIX = re.compile(r"^(?:film|serial|kino|premiera|hit na sobotę|megahit)\s*:\s*", re.IGNORECASE)
_SUFFIX = re.compile(r"\s*[-–,]\s*(?:film|serial|komedia|dramat|thriller|horror|western)(?:\s+\w+){0,3}$", re.IGNORECASE)
_TAGS = re.compile(r"\s+(?:HD|UHD|4K|AD|JM|N)$")
_CONTROL = {0x86: None, 0x87: None, 0xE086: None, 0xE087: None}  # Znaczniki wyróżnienia z DVB.
_NUMBER = re.compile(r"\b\d+\b")
_PART = re.compile(r"\w \d{1,2}$")
_ROMAN = {roman: str(number) for number, roman in enumerate(
	"ii iii iv v vi vii viii ix x xi xii xiii xiv xv xvi xvii xviii xix xx".split(), 2)}
_YEAR = re.compile(r"(?<!\d)(19[0-9]{2}|20[0-4][0-9])(?!\d)")
_SERIES = re.compile(r"\b(?:serial|sezon|odcinek|odc\.|s\d{1,2}\s*e\d{1,3})", re.IGNORECASE)


def cleanTitle(name):
	"""Usuwa z nazwy audycji numery odcinków, dopiski w nawiasach itp."""
	original = " ".join((name or "").translate(_CONTROL).split())
	title = _PREFIX.sub("", original)
	title = _BRACKETS.sub("", title)
	title = _EPISODE.sub("", title)
	title = _SUFFIX.sub("", title)
	title = _TAGS.sub("", title).strip(" -–,;:")
	return title or original


def findYears(text):
	return {int(year) for year in _YEAR.findall(text or "")}


_VIDEO = re.compile(r"\.(?:mkv|mp4|m4v|avi|ts|m2ts|mts|mpe?g|mov|wmv|divx|flv|webm|vob|iso|img|ogm|asf|3gp|stream)$", re.IGNORECASE)
_RECORDING = re.compile(r"^\d{8} \d{4} - .+? - ")  # "20261227 1205 - TV PULS HD - Tytuł.ts"
_RELEASE = re.compile(
	r"(?<!\w)(?:\d{3,4}[pi]|4k|uhd|blu-?ray|b[dr]-?rip|bdremux|remux|web-?(?:dl|rip)|hd-?(?:tv|rip)|dvd(?:-?(?:rip|scr|[59]))?"
	r"|[xh] ?26[45]|hevc|avc|xvid|divx|10bit|hdr(?:10)?|aac|ac3|e?ac-?3|dts|dubbing|lektor|napisy|pldub|plsub(?:bed)?"
	r"|(?-i:PL|WEB|MULTI|EXTENDED|UNRATED|UNCUT|REMASTERED|PROPER|REPACK|LIMITED))(?!\w).*$", re.IGNORECASE)


def isVideoFile(name):
	return bool(_VIDEO.search(name or ""))


def fileTitles(filename):
	"""Możliwe tytuły z nazwy pliku: lista par (tytuł, rok), od najbardziej dosłownego.

	"Matrix.1999.1080p.BluRay.x264-GRUPA.mkv" daje [("Matrix 1999", ""), ("Matrix", "1999")], bo liczba
	na końcu może też należeć do tytułu ("Wonder Woman 1984", "Blade Runner 2049").
	"""
	name = _RECORDING.sub("", _VIDEO.sub("", filename or ""))
	name = name.replace("_", " ")
	if " " not in name.strip():
		name = name.replace(".", " ")
	name = re.sub(r"[\[{(]\s*(\d{4})\s*[\]})]", r"(\1)", name)
	name = re.sub(r"[\[{][^\]}]*[\]}]", " ", name)
	name = " ".join(name.split())
	release = _RELEASE.search(name)
	if release and release.start():
		name = name[:release.start()]
	name = name.lstrip(" -–,;.").rstrip(" -–,;(.") or filename or ""
	leading = re.match(r"\((\d{4})\)[ -]*(?=\w)", name)
	if leading:
		return [(name[leading.end():], leading.group(1))]
	years = [match for match in _YEAR.finditer(name) if match.start()]  # Rok na początku to raczej tytuł ("1917").
	if not years:
		return [(name, "")]
	year = years[-1]
	title = name[:year.start()].rstrip(" -–,;(.")
	if not title:
		return [(name, "")]
	titles = [(title, year.group())]
	if name[year.start() - 1] != "(":
		titles.insert(0, (name[:year.end()], ""))
	return titles


def looksLikeSeries(name, description=""):
	return bool(_SERIES.search(name or "") or _SERIES.search((description or "")[:200]))


def normalize(text):
	"""Tytuł do porównań: bez wielkości liter, znaków i polskich liter, z cyframi zamiast rzymskich."""
	text = (text or "").lower().replace("ł", "l").replace("&", " and ")
	text = unicodedata.normalize("NFKD", text)
	text = "".join(char for char in text if not unicodedata.combining(char))
	words = [_ROMAN.get(word, word) for word in re.sub(r"[^\w]+", " ", text).split()]
	if len(words) > 1 and words[-1] == "i":  # W środku tytułu "i" to spójnik.
		words[-1] = "1"
	return " ".join(words)


def similarity(first, second):
	first, second = normalize(first), normalize(second)
	if not first or not second:
		return 0.0
	if first == second:
		return 1.0
	ratio = SequenceMatcher(None, first, second).ratio() * 0.95
	if _NUMBER.findall(first) != _NUMBER.findall(second):
		ratio -= 0.4  # "Rocky II" i "Rocky III" to różne filmy.
	elif _PART.search(first) and second.startswith(first + " "):
		ratio = max(ratio, 0.9)  # EPG często pomija podtytuł kolejnej części.
	return max(ratio, 0.0)


# --- Wynik ------------------------------------------------------------------

def formatRate(rate):
	return ("%.1f" % rate).replace(".", ",")


def formatCount(count):
	if count >= 1000000:
		return "%s mln ocen" % formatRate(count / 1000000.0)
	if count >= 10000:
		return "%d tys. ocen" % round(count / 1000.0)
	if count == 1:
		return "1 ocena"
	if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
		return "%d oceny" % count
	return "%d ocen" % count


class Movie:
	def __init__(self, info, rating=None, critics=None):
		self.id = info["id"]
		self.title = info.get("title") or info.get("originalTitle") or ""
		self.originalTitle = info.get("originalTitle") or ""
		self.year = info.get("year")
		self.type = info.get("type") or "film"
		self.poster = info.get("posterPath") or ""
		self.rate = (rating or {}).get("rate") or None
		self.count = (rating or {}).get("count") or 0
		self.votes = [(rating or {}).get("countVote%d" % note) or 0 for note in range(1, 11)]
		self.criticsRate = (critics or {}).get("rate") or None
		self.criticsCount = (critics or {}).get("count") or 0

	def fullTitle(self):
		return "%s (%s)" % (self.title, self.year) if self.year else self.title

	def summary(self, critics=True, imdbRate=None):
		"""Jedna linia do opisu audycji."""
		text = "Filmweb: "
		text += "%s/10" % formatRate(self.rate) if self.rate else "brak ocen"
		if imdbRate:
			text += ", IMDb: %s/10" % formatRate(imdbRate)
		if critics and self.criticsRate:
			text += ", krytycy %s/10" % formatRate(self.criticsRate)
		return "%s - %s" % (text, self.fullTitle())


def formatShare(count, total):
	"""Udział głosów w procentach, np. na słupku wykresu."""
	if not count or not total:
		return "0%"
	share = 100.0 * count / total
	return "%d%%" % round(share) if share >= 1 else "<1%"


class Opinion:
	def __init__(self, user, rate, date, likes, text):
		self.user = user
		self.rate = rate
		self.date = date
		self.likes = likes
		self.text = text  # None, gdy autor oznaczył opinię jako zdradzającą fabułę.


_EMOJI = re.compile("[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f\u200d]")  # Czcionki dekodera ich nie mają.


def _property(html, name):
	match = re.search(r'itemprop="%s"[^>]*\bcontent="([^"]*)"' % name, html)
	return unescape(match.group(1)).strip() if match else ""


def _plain(html):
	return " ".join(unescape(re.sub(r"<[^>]+>", " ", html)).split())


def parseCast(page):
	"""Pary (aktor, rola) w kolejności ze strony obsady."""
	cast = []
	for item in re.split(r'class="castRoleListElement__header"', page)[1:]:
		person = re.search(r"data-person-source[^>]*>(.*?)</a>", item, re.DOTALL)
		role = re.search(r'class="castRoleListElement__roles">(.*?)</div>', item, re.DOTALL)
		if person:
			cast.append((_plain(person.group(1)), _plain(role.group(1)) if role else ""))
	return cast


def parseOpinions(page):
	"""Opinie ze strony /opinie; na początku są te z największą liczbą polubień."""
	opinions = []
	for box in re.split(r'<div class="opinionBox OpinionBox"', page)[1:]:
		user = re.search(r'data-user-name="([^"]*)"', box)
		comment = re.search(r'class="opinionBox__commentWrapper">(.*?)</span>', box, re.DOTALL)
		text = None
		if comment:
			text = re.sub(r"<br\s*/?>", "\n", comment.group(1))
			text = unescape(re.sub(r"<[^>]+>", "", text))
			text = _EMOJI.sub("", text).strip()
		elif "opinionBox__spoilerAlert" not in box:
			continue
		rate = _property(box, "ratingValue")
		likes = _property(box, "userInteractionCount")
		opinions.append(Opinion(
			unescape(user.group(1)) if user else "?",
			int(rate) if rate.isdigit() else 0,
			_property(box, "datePublished")[:10],
			int(likes) if likes.isdigit() else 0,
			text,
		))
	return opinions


# --- Klient -----------------------------------------------------------------

def downloadBytes(url):
	"""Treść odpowiedzi albo None, gdy serwer odpowie 404."""
	try:
		with urlopen(Request(url, headers=HEADERS), timeout=TIMEOUT) as response:
			return response.read()
	except HTTPError as err:
		if err.code == 404:
			return None
		raise FilmwebError("Filmweb odpowiedział błędem %d" % err.code)
	except OSError as err:
		raise FilmwebError("Brak połączenia z Filmwebem (%s)" % getattr(err, "reason", err))


def download(url):
	body = downloadBytes(url)
	return None if body is None else body.decode("utf-8", "replace")


def posterUrl(path):
	"""Znak $ w ścieżce zastępuje numer rozmiaru; 5 to około 360 x 530 pikseli."""
	return POSTERS + quote(path.replace("$", "5")) if path else ""


def downloadPoster(path):
	"""Okładka jako JPEG albo None."""
	image = downloadBytes(posterUrl(path)) if path else None
	return image if image and image.startswith(b"\xff\xd8") else None


class FilmwebClient:
	def __init__(self, fetch=download):
		self._fetch = fetch
		self._cache = OrderedDict()
		self._lock = Lock()

	def _cached(self, url, parse):
		"""Pobiera adres i zapamiętuje już przetworzony wynik."""
		with self._lock:
			entry = self._cache.get(url)
			if entry and entry[0] > time():
				self._cache.move_to_end(url)
				return entry[1]
		body = self._fetch(url)
		data = parse(body) if body and body.strip() else None
		with self._lock:
			self._cache[url] = (time() + CACHE_TTL, data)
			self._cache.move_to_end(url)
			while len(self._cache) > CACHE_SIZE:
				self._cache.popitem(last=False)
		return data

	def _get(self, path):
		try:
			return self._cached(API + path, json.loads)
		except ValueError:
			raise FilmwebError("Filmweb przysłał niezrozumiałą odpowiedź")

	def search(self, title):
		"""Lista trafień: słowniki z polami id, type i matchedTitle."""
		data = self._get("/live/search?query=%s" % quote(title)) or {}
		return [
			hit for hit in data.get("searchHits") or []
			if hit.get("id") and hit.get("type") in ("film", "serial")
		]

	def info(self, movieId):
		return self._get("/title/%d/info" % movieId)

	def movie(self, movieId):
		"""Film albo serial razem z ocenami. Oceny seriali są pod tym samym adresem."""
		info = self.info(movieId)
		if not info:
			return None
		return Movie(info, self._get("/film/%d/rating" % movieId), self._get("/film/%d/critics/rating" % movieId))

	def details(self, movieId):
		return self._get("/film/%d/preview" % movieId) or {}

	def description(self, movieId):
		"""Pełny opis fabuły, bez znaczników w rodzaju [person=87]Keanu Reeves[/person]."""
		text = (self._get("/film/%d/description" % movieId) or {}).get("synopsis") or ""
		return re.sub(r"\n\s*\n+", "\n\n", re.sub(r"\[/?[a-z]+(?:=[^\]]*)?\]", "", text)).strip()

	def cast(self, movieId, kind="film"):
		return self._cached("%s/%s/x-1-%d/cast/actors" % (SITE, kind, movieId), parseCast) or []

	def opinions(self, movieId, kind="film"):
		"""Najpopularniejsze opinie. Nie ma ich w API, więc pochodzą ze strony tytułu."""
		return self._cached("%s/%s/x-1-%d/opinie" % (SITE, kind, movieId), parseOpinions) or []

	def find(self, name, description="", minutes=0):
		"""Najlepiej pasujący tytuł albo None. minutes to długość audycji, 0 oznacza nieznaną."""
		title = cleanTitle(name)
		if len(title) < 2:
			return None
		best = self._best(title, title, name, description, minutes)
		if not best:
			# Numer części potrafi zepsuć wyszukiwanie: na "Zasady walki 3 - Kara" Filmweb zwraca same obce tytuły z trójką.
			words = normalize(title).split()
			query = " ".join(word for word in words if not word.isdigit())
			if query and len(query.split()) < len(words):
				best = self._best(query, title, name, description, minutes)
		return self.movie(best["id"]) if best else None

	def _best(self, query, title, name, description, minutes):
		hits = [(similarity(title, hit.get("matchedTitle")), index, hit) for index, hit in enumerate(self.search(query))]
		hits.sort(key=lambda item: (-item[0], item[1]))
		years = findYears(name) | findYears(description)
		series = looksLikeSeries(name, description)
		best = None
		bestScore = MIN_SCORE - 1
		for ratio, _index, hit in hits[:MAX_CANDIDATES]:
			info = self.info(hit["id"])
			if not info:
				continue
			score = self._score(title, description, years, series, ratio, info)
			# Przy remisie wygrywa kolejność Filmwebu, czyli popularność.
			if score > bestScore and (info.get("type") == "serial" or self._fitsSlot(title, years, minutes, info)):
				best, bestScore = info, score
		return best

	def _fitsSlot(self, title, years, minutes, info):
		"""Czy film może być krótką audycją.

		Programy informacyjne nazywają się tak jak filmy ("Panorama", "Pogoda"), dlatego
		jednowyrazowy tytuł albo nieznany czas trwania musi potwierdzić rok z opisu.
		"""
		if not 0 < minutes < SHORT_SLOT:
			return True
		duration = self.details(info["id"]).get("duration")
		if duration and duration > minutes + 5:
			return False
		return info.get("year") in years or bool(duration and " " in normalize(title))

	@staticmethod
	def _score(title, description, years, series, ratio, info):
		original = info.get("originalTitle") or ""
		ratio = max(ratio, similarity(title, info.get("title")), similarity(title, original))
		score = ratio * 100
		year = info.get("year")
		if years and year:
			if year in years:
				score += 30
			elif info.get("type") == "film":
				# Rok w EPG bywa przesunięty o jeden; inny rok zwykle oznacza inny film.
				score += 15 if any(abs(year - other) == 1 for other in years) else -15
		if ratio > 0.8 and len(original) > 3 and normalize(original) != normalize(title):
			if " %s " % normalize(original) in " %s " % normalize(description):
				score += 20
		if series != (info.get("type") == "serial"):
			score -= 10
		return score


if __name__ == "__main__":
	import sys
	if len(sys.argv) < 2:
		sys.exit('Użycie: python3 filmweb.py "tytuł" ["opis z EPG"]')
	found = FilmwebClient().find(sys.argv[1], " ".join(sys.argv[2:]))
	print(found.summary() if found else "Nie znaleziono")
