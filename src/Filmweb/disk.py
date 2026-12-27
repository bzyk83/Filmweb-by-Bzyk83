# -*- coding: utf-8 -*-
"""Lista filmów na dysku. Ten moduł nie importuje niczego z Enigmy2."""
import os

from .filmweb import isVideoFile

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
