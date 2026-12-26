# -*- coding: utf-8 -*-
"""Sprawdzanie i pobieranie nowej wersji wtyczki z katalogu dist na GitHubie."""
import json
import re
from hashlib import sha256
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from .version import VERSION

REPOSITORY = "bzyk83/Filmweb-by-Bzyk83"
DIST = "https://raw.githubusercontent.com/%s/main/dist/" % REPOSITORY
PACKAGE = "/tmp/enigma2-plugin-extensions-filmweb.ipk"
TIMEOUT = 20


class UpdateError(Exception):
	pass


class Release:
	def __init__(self, version, url, digest, notes):
		self.version = version
		self.url = url
		self.sha256 = digest
		self.notes = notes


def versionTuple(version):
	return tuple(int(number) for number in re.findall(r"\d+", version))


def read(url):
	request = Request(url, headers={"User-Agent": "FilmwebRating/" + VERSION, "Accept": "*/*"})
	try:
		with urlopen(request, timeout=TIMEOUT) as response:
			return response.read()
	except HTTPError as err:
		if err.code == 404:
			raise UpdateError("Na GitHubie nie znaleziono paczki z wtyczką.")
		raise UpdateError("GitHub odpowiedział błędem %d." % err.code)
	except OSError as err:
		raise UpdateError("Brak połączenia z GitHubem (%s)." % getattr(err, "reason", err))


def newerRelease():
	"""Wydanie nowsze od zainstalowanego albo None."""
	try:
		data = json.loads(read(DIST + "latest.json").decode("utf-8"))
		release = Release(data["version"], DIST + quote(data["file"], safe=""), data["sha256"], data.get("notes") or "")
		return release if versionTuple(release.version) > versionTuple(VERSION) else None
	except (ValueError, KeyError, TypeError):
		raise UpdateError("GitHub przysłał niezrozumiałą odpowiedź.")


def downloadRelease(release):
	"""Zapisuje paczkę w /tmp. Suma kontrolna wykrywa urwane lub uszkodzone pobieranie."""
	content = read(release.url)
	if release.sha256 != sha256(content).hexdigest():
		raise UpdateError("Pobrana paczka jest uszkodzona.")
	try:
		with open(PACKAGE, "wb") as package:
			package.write(content)
	except OSError as err:
		raise UpdateError("Nie można zapisać paczki (%s)." % err)
	return release


def installedVersion(path):
	"""Wersja zapisana na dysku; po instalacji różni się od wczytanej do pamięci."""
	try:
		with open(path) as source:
			return source.read().split('"')[1]
	except (OSError, IndexError):
		return ""
