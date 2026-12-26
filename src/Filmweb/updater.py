# -*- coding: utf-8 -*-
"""Sprawdzanie i pobieranie nowej wersji wtyczki z wydań na GitHubie."""
import json
import re
from hashlib import sha256
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from .version import VERSION

REPOSITORY = "bzyk83/Filmweb-by-Bzyk83"
LATEST = "https://api.github.com/repos/%s/releases/latest" % REPOSITORY
DOWNLOADS = "https://github.com/%s/releases/download/" % REPOSITORY
PACKAGE = "/tmp/enigma2-plugin-extensions-filmweb.ipk"
TIMEOUT = 20


class UpdateError(Exception):
	pass


class Release:
	def __init__(self, version, url, digest, notes):
		self.version = version
		self.url = url
		self.digest = digest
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
			raise UpdateError("Na GitHubie nie ma jeszcze publicznego wydania wtyczki.")
		raise UpdateError("GitHub odpowiedział błędem %d." % err.code)
	except OSError as err:
		raise UpdateError("Brak połączenia z GitHubem (%s)." % getattr(err, "reason", err))


def newerRelease():
	"""Wydanie nowsze od zainstalowanego albo None."""
	try:
		data = json.loads(read(LATEST).decode("utf-8"))
		version = data["tag_name"].lstrip("v")
		packages = [asset for asset in data["assets"] if asset["name"].endswith("_all.ipk")]
	except (ValueError, KeyError, TypeError):
		raise UpdateError("GitHub przysłał niezrozumiałą odpowiedź.")
	if versionTuple(version) <= versionTuple(VERSION):
		return None
	if not packages or not packages[0]["browser_download_url"].startswith(DOWNLOADS):
		raise UpdateError("Wydanie %s nie zawiera paczki .ipk." % version)
	return Release(version, packages[0]["browser_download_url"], packages[0].get("digest") or "", (data.get("body") or "").strip())


def downloadRelease(release):
	"""Zapisuje paczkę w /tmp. Suma kontrolna wykrywa urwane lub uszkodzone pobieranie."""
	content = read(release.url)
	if not content.startswith(b"!<arch>") or (release.digest.startswith("sha256:") and release.digest[7:] != sha256(content).hexdigest()):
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
