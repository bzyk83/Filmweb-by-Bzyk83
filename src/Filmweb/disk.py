# -*- coding: utf-8 -*-
"""Lista filmów na dysku i tytuły z nazw plików i folderów. Ten moduł nie importuje niczego z Enigmy2."""
import os
import re

from .filmweb import cleanTitle, fileTitles, isVideoFile

DISC_FOLDERS = ("VIDEO_TS", "BDMV")  # Folder z taką zawartością to jeden film (płyta DVD albo Blu-ray).


class Entry:
	def __init__(self, path, name, folder=False):
		self.path = path
		self.name = name
		self.folder = folder


def recordingTitle(path):
	"""Tytuł nagrania z pliku .meta, który dekoder zapisuje obok nagrania (druga linijka)."""
	try:
		with open(path + ".meta", encoding="utf-8", errors="replace") as meta:
			return (meta.read(4096).split("\n") + [""])[1].strip()
	except OSError:
		return ""


def isInside(path, root):
	path, root = os.path.normpath(path), os.path.normpath(root)
	return path == root or path.startswith(root.rstrip("/") + "/")


def listMovies(folder):
	"""Podfoldery, a po nich filmy, alfabetycznie. Zgłasza OSError, gdy folderu nie da się odczytać."""
	folders = []
	movies = []
	for name in os.listdir(folder):
		if name.startswith("."):
			continue
		path = os.path.join(folder, name)
		if os.path.isdir(path):
			if any(os.path.isdir(os.path.join(path, disc)) for disc in DISC_FOLDERS):
				movies.append(Entry(path, name))
			else:
				folders.append(Entry(path, name, True))
		elif isVideoFile(name):
			movies.append(Entry(path, recordingTitle(path) or name))
	for entries in (folders, movies):
		entries.sort(key=lambda entry: entry.name.lower())
	return folders + movies


# --- Tytuły -----------------------------------------------------------------

# "S01", "S01-S05", "Sezon 1", "Season.2", "1 sezon", "COMPLETE"
_SEASON = re.compile(
	r"(?<![^\W_])(?:s\d{1,2}(?:\s*-\s*s?\d{1,2})?|(?:sezony?|seria|serie|seasons?)[\s._]*(?:\d+|[ivx]+)|\d{1,2}\.?[\s._]*(?:sezon|seria|season)"
	r"|complete[\s._]+(?:series|season)|(?-i:COMPLETE))(?![^\W_])", re.IGNORECASE)
# "S01E02", "1x02", "odc. 3", "E03"
_EPISODE = re.compile(
	r"(?<![^\W_])(?:s\d{1,2}[\s._-]*e\d{1,3}|\d{1,2}x\d{2,3}|(?:odcinek|odc|ep)[\s._]*\d{1,4}|e\d{2,3})(?!\d)", re.IGNORECASE)
_EPISODE_ONLY = re.compile(r"(?:episode|epizod|part|cz)?[\s._]*(\d{1,3})$", re.IGNORECASE)
_LEADING_NUMBER = re.compile(r"(\d{1,3})(?!\d)")
_BRACKETED_YEAR = re.compile(r"[(\[](?:19|20)\d\d[)\]]")
_COUNTRY = re.compile(r"(?<=\w)[ .]US$")  # "The Office US"; Filmweb nie ma tego dopisku.
_SEASON_NUMBER = re.compile(r"(?<=\w) \d{1,2}$")  # "Stranger Things 4" to czwarty sezon.
# Foldery zbiorcze, których nazwa nie jest tytułem.
SHARED_FOLDERS = ("movie", "movies", "film", "filmy", "serial", "seriale", "series", "tv", "hdd", "usb", "media", "video", "wideo", "nagrania", "recordings", "download", "downloads", "pobrane")


def _split(path):
	parent, name = os.path.split(os.path.normpath(path))
	return parent, name


def _isShared(folder):
	parent, name = _split(folder)
	return not name or name.lower() in SHARED_FOLDERS or parent in ("/", "/media")


def _beforeMark(name, mark):
	"""Tytuł sprzed oznaczenia sezonu lub odcinka, z rokiem w nawiasie, jeśli stoi dalej."""
	title = name[:mark.start()].rstrip(" ._-–,;([")
	year = _BRACKETED_YEAR.search(name, mark.end())
	return "%s %s" % (title, year.group()) if title and year else title


def _seriesRequests(name):
	"""Próby wyszukania serialu. Słowo "serial" w opisie daje mu pierwszeństwo przed filmem o tym samym tytule."""
	titles = fileTitles(_COUNTRY.sub("", name))
	titles += [(_SEASON_NUMBER.sub("", title), year) for title, year in titles if _SEASON_NUMBER.search(title)]
	return [(title, ("serial %s" % year).strip()) for title, year in titles]


def _folderTitle(folder):
	"""Para: tytuł z nazwy folderu i czy nazwa wskazuje na serial. Dla samego "Sezon 1" liczy się folder wyżej."""
	parent, name = _split(folder)
	mark = _SEASON.search(name)
	if not mark:
		return name, False
	title = _beforeMark(name, mark)
	if title:
		return title, True
	return ("" if _isShared(parent) else _folderTitle(parent)[0]), True


def _numbered(names):
	"""Czy pliki są ponumerowane po kolei ("01.mkv", "02.mkv"), czyli wyglądają na odcinki."""
	numbers = [_LEADING_NUMBER.match(name) for name in names]
	if len(numbers) < 2 or not all(numbers):
		return False
	numbers = sorted(int(number.group(1)) for number in numbers)
	return numbers == list(range(numbers[0], numbers[0] + len(numbers)))


def hasEpisodes(folder):
	try:
		names = [name for name in os.listdir(folder) if not name.startswith(".")]
	except OSError:
		return False
	videos = [name for name in names if isVideoFile(name)]
	if any(_EPISODE.search(name) for name in videos) or _numbered(videos):
		return True
	return any(_SEASON.search(name) and os.path.isdir(os.path.join(folder, name)) for name in names)


def folderRequests(folder):
	"""Kolejne próby wyszukania folderu: lista par (tytuł, opis)."""
	title, series = _folderTitle(folder)
	if not title:
		return []
	return _seriesRequests(title) if series or hasEpisodes(folder) else fileTitles(title)


def fileRequests(path):
	"""Kolejne próby wyszukania pliku. Odcinek bez tytułu w nazwie dostaje tytuł z folderu."""
	folder, name = _split(path)
	mark = _EPISODE.search(name)
	title = _beforeMark(name, mark) if mark else ""
	if title:
		return _seriesRequests(title)
	own = fileTitles(name)
	if _isShared(folder):
		return own
	if mark or _SEASON.search(_split(folder)[1]):
		return folderRequests(folder) or own
	if _LEADING_NUMBER.match(name) and hasEpisodes(folder):
		# "01.mkv" to na pewno odcinek, ale "2 Shrek.mkv" może być też filmem z ponumerowanej kolekcji.
		fromFolder = folderRequests(folder)
		return fromFolder + own if _EPISODE_ONLY.match(own[0][0]) else own + fromFolder
	return own


def pathRequests(path):
	return fileRequests(path) if isVideoFile(os.path.basename(path)) else folderRequests(path)


def pathTitle(path):
	"""Tytuł do pokazania przed wyszukaniem, tylko z nazw, bez czytania dysku."""
	folder, name = _split(path)
	if isVideoFile(name):
		mark = _EPISODE.search(name)
		title = _beforeMark(name, mark) if mark else name
		if not _isShared(folder) and (not title or not mark and (_SEASON.search(_split(folder)[1]) or re.match(r"0\d\.", name))):
			title = _folderTitle(folder)[0]
	else:
		title = _folderTitle(path)[0]
	return cleanTitle(fileTitles(title or name)[-1][0])
