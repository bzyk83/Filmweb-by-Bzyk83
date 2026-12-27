# -*- coding: utf-8 -*-
"""Ocena IMDb z serwisu OMDb (www.omdbapi.com). Wymaga własnego, darmowego klucza użytkownika.

Ten moduł nie importuje niczego z Enigmy2. Klucz nie może trafić do logu ani do komunikatów.
"""
import json
import re
from time import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .filmweb import normalize, similarity
from .version import VERSION

API = "https://www.omdbapi.com/?"
TIMEOUT = 5
CACHE_TTL = 12 * 3600
CACHE_SIZE = 300
KEY_PAUSE = 1800  # s; po odrzuceniu klucza albo wyczerpaniu limitu nie pytamy przez pół godziny.
TEST_ID = "tt0133093"


class ImdbError(Exception):
	pass


def download(query):
	"""Odpowiedź OMDb. Błędy klucza przychodzą z kodem 401, ale też jako JSON."""
	request = Request(API + urlencode(query), headers={"User-Agent": "FilmwebRating/" + VERSION, "Accept": "application/json"})
	try:
		with urlopen(request, timeout=TIMEOUT) as response:
			return json.loads(response.read().decode("utf-8"))
	except HTTPError as err:
		if err.code == 401:
			try:
				return json.loads(err.read().decode("utf-8"))
			except ValueError:
				return {"Response": "False", "Error": "Invalid API key!"}
		raise ImdbError("OMDb odpowiedział błędem %d." % err.code)
	except ValueError:
		raise ImdbError("OMDb przysłał niezrozumiałą odpowiedź.")
	except OSError as err:
		raise ImdbError("Brak połączenia z OMDb (%s)." % getattr(err, "reason", err))


class ImdbClient:
	def __init__(self, fetch=download):
		self._fetch = fetch
		self._cache = {}
		self._blocked = ("", 0)

	def _ask(self, key, **query):
		data = self._fetch(dict(query, apikey=key))
		error = data.get("Error") or ""
		if "limit" in error.lower():
			self._blocked = (key, time() + KEY_PAUSE)
			raise ImdbError("Dzienny limit zapytań OMDb został wyczerpany.")
		if "api key" in error.lower():
			self._blocked = (key, time() + KEY_PAUSE)
			raise ImdbError("OMDb nie przyjął klucza. Sprawdź, czy jest dobrze przepisany i aktywowany linkiem z e-maila.")
		return data if data.get("Response") == "True" else None

	def check(self, key):
		"""Zgłasza ImdbError, gdy klucz nie działa."""
		self._blocked = ("", 0)
		if not self._ask(key, i=TEST_ID):
			raise ImdbError("OMDb nie odpowiedział na zapytanie testowe.")

	def rate(self, movie, key, directors=()):
		"""Ocena IMDb jako liczba albo None. directors to funkcja lub lista nazwisk reżyserów z Filmwebu."""
		if not movie.year or (self._blocked[0] == key and self._blocked[1] > time()):
			return None
		cached = self._cache.get(movie.id)
		if cached and cached[0] > time():
			return cached[1]
		title = movie.originalTitle or movie.title
		query = {"t": title, "type": "series" if movie.type == "serial" else "movie"}
		data = self._ask(key, y=movie.year, **query)
		if not (data and self._matches(movie, data, directors)):
			data = self._ask(key, **query)  # Rok premiery w obu serwisach bywa przesunięty o jeden.
			if not (data and self._matches(movie, data, directors)):
				data = None
		try:
			rate = float(data["imdbRating"]) if data else None
		except (KeyError, ValueError):  # "N/A", gdy ocen jest za mało.
			rate = None
		if len(self._cache) >= CACHE_SIZE:
			self._cache.clear()
		self._cache[movie.id] = (time() + CACHE_TTL, rate)
		return rate

	@staticmethod
	def _matches(movie, data, directors):
		year = re.match(r"\d{4}", data.get("Year") or "")
		if not year or abs(int(year.group()) - movie.year) > 1:
			return False
		if max(similarity(data.get("Title"), title) for title in (movie.originalTitle, movie.title)) >= 0.85:
			return True
		# IMDb może podawać tytuł międzynarodowy ("Znachor" to tam "The Quack"), wtedy decyduje reżyser.
		names = {normalize(name) for name in (data.get("Director") or "").split(",")}
		return any(normalize(name) in names for name in (directors() if callable(directors) else directors) if name)
