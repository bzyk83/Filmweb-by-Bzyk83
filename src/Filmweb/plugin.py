# -*- coding: utf-8 -*-
from os.path import dirname, join
from time import time

from enigma import eTimer
from twisted.internet.threads import deferToThread

from Components.ActionMap import ActionMap
from Components.config import ConfigSubsection, ConfigYesNo, config
from Components.Label import Label
from Components.ProgressBar import ProgressBar
from Components.ScrollLabel import ScrollLabel
from Components.Sources.StaticText import StaticText
from Plugins.Plugin import PluginDescriptor
from Screens.ChoiceBox import ChoiceBox
from Screens.Console import Console
from Screens.EventView import EventViewBase
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Screens.Setup import Setup
from Screens.Standby import QUIT_RESTART, TryQuitMainloop
from Screens.VirtualKeyBoard import VirtualKeyBoard

from .filmweb import FilmwebClient, FilmwebError, cleanTitle, formatCount, formatRate, formatShare
from .updater import PACKAGE, UpdateError, downloadRelease, installedVersion, newerRelease
from .version import VERSION

config.plugins.filmweb = ConfigSubsection()
config.plugins.filmweb.showInEventView = ConfigYesNo(default=True)
config.plugins.filmweb.showCritics = ConfigYesNo(default=True)
config.plugins.filmweb.checkUpdates = ConfigYesNo(default=True)

LOOKUP_DELAY = 600  # ms; przy szybkim przeglądaniu EPG nie pytamy o każdą audycję.
MAX_CAST = 20
MIN_FILM_DURATION = 60 * 60  # s; krótsze audycje mogą być najwyżej serialem.
MIN_SERIES_DURATION = 15 * 60
SKIPPED_GENRES = (2, 4)  # Rodzaje DVB: wiadomości i sport.

client = FilmwebClient()


def eventDescription(event):
	return "%s\n%s" % (event.getShortDescription() or "", event.getExtendedDescription() or "")


def allowedTypes(event):
	"""(czy szukać w ogóle, czy dopuścić filmy) na podstawie długości i rodzaju audycji."""
	try:
		genres = event.getGenreDataList() or []
	except AttributeError:
		genres = []
	duration = event.getDuration()
	if any(genre[0] in SKIPPED_GENRES for genre in genres) or 0 < duration < MIN_SERIES_DURATION:
		return False, False
	return True, duration <= 0 or duration >= MIN_FILM_DURATION


# --- Ocena w opisie audycji ---------------------------------------------------

def insertSummary(text, name, summary):
	"""Wstawia ocenę pod tytułem albo na początku, gdy opis nie zaczyna się od tytułu."""
	if name and text.startswith(name):
		rest = text[len(name):].lstrip("\n")
		return "%s\n%s\n\n%s" % (name, summary, rest)
	return "%s\n\n%s" % (summary, text)


def startLookup(screen):
	event = screen.event
	if not event or not config.plugins.filmweb.showInEventView.value:
		return
	wanted, films = allowedTypes(event)
	if not wanted:
		return
	name = event.getEventName() or ""
	token = screen.filmwebToken

	def found(movie):
		# Okno mogło zostać zamknięte albo pokazuje już inną audycję.
		if not movie or not movie.rate or screen.filmwebToken is not token:
			return
		summary = movie.summary(config.plugins.filmweb.showCritics.value)
		screen["epg_description"].setText(insertSummary(screen["epg_description"].getText(), name, summary))
		if "FullDescription" in screen:
			screen["FullDescription"].setText("%s\n\n%s" % (summary, screen["FullDescription"].getText()))

	def failed(failure):
		print("[Filmweb] '%s': %s" % (name, failure.getErrorMessage()))

	deferToThread(client.find, name, eventDescription(event), films).addCallback(found).addErrback(failed)


def patchEventView():
	if hasattr(EventViewBase, "filmwebToken"):
		return
	originalSetEvent = EventViewBase.setEvent

	def cancel(screen):
		screen.filmwebToken = None
		screen.filmwebTimer.stop()

	def setEvent(self, event, *args, **kwargs):
		result = originalSetEvent(self, event, *args, **kwargs)
		try:
			if self.filmwebTimer is None:
				self.filmwebTimer = eTimer()
				self.filmwebTimer.callback.append(lambda: startLookup(self))
				self.onClose.append(lambda: cancel(self))
			self.filmwebToken = object()
			self.filmwebTimer.start(LOOKUP_DELAY, True)
		except Exception as err:  # Błąd wtyczki nie może zablokować opisu audycji.
			print("[Filmweb] setEvent: %s" % err)
		return result

	EventViewBase.filmwebToken = None
	EventViewBase.filmwebTimer = None
	EventViewBase.setEvent = setEvent


# --- Okno wtyczki ---------------------------------------------------------------

def formatOpinions(opinions):
	texts = []
	for opinion in opinions:
		facts = [fact for fact in (opinion.date, "polubienia: %d" % opinion.likes if opinion.likes else "") if fact]
		header = "%s  %s" % ("%d/10" % opinion.rate if opinion.rate else "bez oceny", opinion.user)
		if facts:
			header += "  (%s)" % ", ".join(facts)
		texts.append("%s\n%s" % (header, "[Opinia zdradza fabułę, więc jest ukryta]" if opinion.text is None else opinion.text))
	return "\n\n".join(texts) or "Nikt jeszcze nie napisał opinii."


class FilmwebScreen(Screen):
	skin = """
	<screen name="FilmwebScreen" position="center,center" size="1000,600" resolution="1280,720">
		<widget name="title" position="20,15" size="960,40" font="Regular;30" noWrap="1" />
		<widget name="subtitle" position="20,58" size="960,28" font="Regular;20" noWrap="1" />
		<widget name="rate" position="20,100" size="180,80" font="Regular;64" foregroundColor="#00ffc200" valign="center" />
		<widget name="votes" position="205,100" size="365,80" font="Regular;22" valign="center" />
		<eLabel text="Procent głosów na oceny od 1 do 10" position="580,90" size="400,20" font="Regular;16" halign="center" transparent="1" />
		<widget name="share1" position="580,112" size="40,18" font="Regular;14" halign="center" foregroundColor="#00ffc200" />
		<widget name="bar1" position="586,132" size="28,66" orientation="orBottomToTop" foregroundColor="#00ffc200" backgroundColor="#40404040" />
		<eLabel text="1" position="580,200" size="40,22" font="Regular;17" halign="center" transparent="1" />
		<widget name="share2" position="620,112" size="40,18" font="Regular;14" halign="center" foregroundColor="#00ffc200" />
		<widget name="bar2" position="626,132" size="28,66" orientation="orBottomToTop" foregroundColor="#00ffc200" backgroundColor="#40404040" />
		<eLabel text="2" position="620,200" size="40,22" font="Regular;17" halign="center" transparent="1" />
		<widget name="share3" position="660,112" size="40,18" font="Regular;14" halign="center" foregroundColor="#00ffc200" />
		<widget name="bar3" position="666,132" size="28,66" orientation="orBottomToTop" foregroundColor="#00ffc200" backgroundColor="#40404040" />
		<eLabel text="3" position="660,200" size="40,22" font="Regular;17" halign="center" transparent="1" />
		<widget name="share4" position="700,112" size="40,18" font="Regular;14" halign="center" foregroundColor="#00ffc200" />
		<widget name="bar4" position="706,132" size="28,66" orientation="orBottomToTop" foregroundColor="#00ffc200" backgroundColor="#40404040" />
		<eLabel text="4" position="700,200" size="40,22" font="Regular;17" halign="center" transparent="1" />
		<widget name="share5" position="740,112" size="40,18" font="Regular;14" halign="center" foregroundColor="#00ffc200" />
		<widget name="bar5" position="746,132" size="28,66" orientation="orBottomToTop" foregroundColor="#00ffc200" backgroundColor="#40404040" />
		<eLabel text="5" position="740,200" size="40,22" font="Regular;17" halign="center" transparent="1" />
		<widget name="share6" position="780,112" size="40,18" font="Regular;14" halign="center" foregroundColor="#00ffc200" />
		<widget name="bar6" position="786,132" size="28,66" orientation="orBottomToTop" foregroundColor="#00ffc200" backgroundColor="#40404040" />
		<eLabel text="6" position="780,200" size="40,22" font="Regular;17" halign="center" transparent="1" />
		<widget name="share7" position="820,112" size="40,18" font="Regular;14" halign="center" foregroundColor="#00ffc200" />
		<widget name="bar7" position="826,132" size="28,66" orientation="orBottomToTop" foregroundColor="#00ffc200" backgroundColor="#40404040" />
		<eLabel text="7" position="820,200" size="40,22" font="Regular;17" halign="center" transparent="1" />
		<widget name="share8" position="860,112" size="40,18" font="Regular;14" halign="center" foregroundColor="#00ffc200" />
		<widget name="bar8" position="866,132" size="28,66" orientation="orBottomToTop" foregroundColor="#00ffc200" backgroundColor="#40404040" />
		<eLabel text="8" position="860,200" size="40,22" font="Regular;17" halign="center" transparent="1" />
		<widget name="share9" position="900,112" size="40,18" font="Regular;14" halign="center" foregroundColor="#00ffc200" />
		<widget name="bar9" position="906,132" size="28,66" orientation="orBottomToTop" foregroundColor="#00ffc200" backgroundColor="#40404040" />
		<eLabel text="9" position="900,200" size="40,22" font="Regular;17" halign="center" transparent="1" />
		<widget name="share10" position="940,112" size="40,18" font="Regular;14" halign="center" foregroundColor="#00ffc200" />
		<widget name="bar10" position="946,132" size="28,66" orientation="orBottomToTop" foregroundColor="#00ffc200" backgroundColor="#40404040" />
		<eLabel text="10" position="940,200" size="40,22" font="Regular;17" halign="center" transparent="1" />
		<widget name="tab" position="20,226" size="960,28" font="Regular;20" foregroundColor="#00ffc200" />
		<widget name="description" position="20,258" size="960,280" font="Regular;22" />
		<eLabel position="20,548" size="5,40" backgroundColor="#00c00000" />
		<widget source="key_red" render="Label" position="32,548" size="200,40" font="Regular;20" valign="center" />
		<eLabel position="260,548" size="5,40" backgroundColor="#0000a000" />
		<widget source="key_green" render="Label" position="272,548" size="200,40" font="Regular;20" valign="center" />
		<eLabel position="500,548" size="5,40" backgroundColor="#00c0a000" />
		<widget source="key_yellow" render="Label" position="512,548" size="200,40" font="Regular;20" valign="center" />
		<eLabel position="740,548" size="5,40" backgroundColor="#000040c0" />
		<widget source="key_blue" render="Label" position="752,548" size="200,40" font="Regular;20" valign="center" />
	</screen>"""

	lastUpdateCheck = 0

	def __init__(self, session, name="", description=""):
		Screen.__init__(self, session)
		self.setTitle("Filmweb %s  (MENU: ustawienia i aktualizacja)" % VERSION)
		self.query = cleanTitle(name)
		self.request = (name, description)
		self.tokens = {}
		self.lastResult = None
		self.infoText = ""
		self.opinionsShown = False
		self["title"] = Label(self.query)
		self["subtitle"] = Label()
		self["rate"] = Label()
		self["votes"] = Label()
		for note in range(1, 11):
			self["bar%d" % note] = ProgressBar()
			self["share%d" % note] = Label()
		self["tab"] = Label()
		self["description"] = ScrollLabel()
		self["key_red"] = StaticText("Zamknij")
		self["key_green"] = StaticText("Inne wyniki")
		self["key_yellow"] = StaticText("Wpisz tytuł")
		self["key_blue"] = StaticText("Opinie")
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions", "MenuActions"], {
			"cancel": self.close,
			"ok": self.close,
			"red": self.close,
			"green": self.chooseResult,
			"yellow": self.enterTitle,
			"blue": self.switchTab,
			"menu": self.openMenu,
			"up": self["description"].pageUp,
			"down": self["description"].pageDown,
			"left": self.switchTab,
			"right": self.switchTab,
		}, -1)
		self.onClose.append(self.forget)
		# Enigma2 przyjmuje tu tylko metody ekranu; lambda kończy się awarią w Screen.createGUIScreen().
		self.onLayoutFinish.append(self.firstLookup)

	def firstLookup(self):
		if self.query:
			self.search(self.showMovie, self.findMovie, *self.request)
		else:
			self["votes"].setText("Brak tytułu. Żółty przycisk pozwala go wpisać.")
		if config.plugins.filmweb.checkUpdates.value and time() - FilmwebScreen.lastUpdateCheck > 24 * 3600:
			FilmwebScreen.lastUpdateCheck = time()
			self.run("update", self.announceUpdate, None, newerRelease)

	def forget(self):
		self.tokens = {}

	def run(self, channel, callback, onError, function, *args):
		"""Uruchamia funkcję w tle. W każdym kanale liczy się tylko ostatnie zapytanie."""
		token = self.tokens[channel] = object()

		def done(result):
			if self.tokens.get(channel) is token:
				callback(result)

		def failed(failure):
			print("[Filmweb] %s" % failure.getErrorMessage())
			if onError and self.tokens.get(channel) is token:
				known = failure.check(FilmwebError, UpdateError)
				onError(failure.getErrorMessage() if known else "Wystąpił błąd wtyczki.")

		deferToThread(function, *args).addCallback(done).addErrback(failed)

	# Film

	def search(self, callback, function, *args):
		self["votes"].setText("Szukam w Filmwebie...")
		self.run("search", callback, self["votes"].setText, function, *args)

	@staticmethod
	def findMovie(name, description):
		movie = client.find(name, description)
		return movie and (movie, client.details(movie.id))

	@staticmethod
	def loadMovie(movieId):
		movie = client.movie(movieId)
		return movie and (movie, client.details(movie.id))

	def showMovie(self, result):
		self.lastResult = result
		self.infoText = ""
		self.tokens.pop("extras", None)
		if not result:
			self["title"].setText(self.query)
			self["subtitle"].setText("")
			self["rate"].setText("")
			self["votes"].setText("Nie znaleziono pewnego dopasowania. Zielony przycisk pokaże podobne tytuły.")
			self.showVotes([0] * 10)
			self.showInfo()
			return
		movie, details = result
		self["title"].setText(movie.fullTitle())
		genres = ", ".join(genre["name"]["text"] for genre in details.get("genres") or [] if (genre.get("name") or {}).get("text"))
		facts = [
			movie.originalTitle if movie.originalTitle != movie.title else "",
			"serial" if movie.type == "serial" else "",
			genres,
			"%d min" % details["duration"] if details.get("duration") else "",
		]
		self["subtitle"].setText("  |  ".join(fact for fact in facts if fact))
		self["rate"].setText(formatRate(movie.rate) if movie.rate else "-")
		votes = formatCount(movie.count) if movie.rate else "Brak ocen"
		if movie.criticsRate and config.plugins.filmweb.showCritics.value:
			votes += "\nKrytycy: %s (%s)" % (formatRate(movie.criticsRate), formatCount(movie.criticsCount))
		self["votes"].setText(votes)
		self.showVotes(movie.votes)
		cast = [(person["name"], "") for person in details.get("mainCast") or [] if person.get("name")]
		self.infoText = self.formatInfo(details, "", cast)
		self.showInfo()
		# Pełny opis i obsada to osobne zapytania, więc okno nie czeka na nie z pokazaniem oceny.
		self.run("extras", self.showExtras, None, self.loadExtras, movie, cast)

	@staticmethod
	def loadExtras(movie, cast):
		description = ""
		try:
			description = client.description(movie.id)
			cast = client.cast(movie.id, movie.type) or cast
		except FilmwebError as err:
			print("[Filmweb] %s" % err)  # Zostaje to, co udało się pobrać.
		return description, cast

	def showExtras(self, result):
		self.infoText = self.formatInfo(self.lastResult[1], *result)
		if not self.opinionsShown:
			self["description"].setText(self.infoText)

	@staticmethod
	def formatInfo(details, description, cast):
		text = [description or details.get("plotOrDescriptionSynopsis") or "Brak opisu."]
		directors = ", ".join(person["name"] for person in details.get("directors") or [] if person.get("name"))
		if directors:
			text.append("Reżyseria: %s" % directors)
		if cast:
			text.append("Obsada:\n%s" % "\n".join("%s - %s" % (person, role) if role else person for person, role in cast[:MAX_CAST]))
		return "\n\n".join(text)

	def showVotes(self, votes):
		highest = max(votes) or 1
		total = sum(votes)
		for note, count in enumerate(votes, 1):
			self["bar%d" % note].setValue(int(round(100.0 * count / highest)))
			self["share%d" % note].setText(formatShare(count, total) if total else "")

	# Zakładki

	def showInfo(self):
		self.tokens.pop("opinions", None)
		self.opinionsShown = False
		self["tab"].setText("Opis i obsada  (góra/dół: przewijanie)")
		self["key_blue"].setText("Opinie")
		self["description"].setText(self.infoText)

	def switchTab(self):
		if self.opinionsShown:
			self.showInfo()
		elif self.lastResult:
			movie = self.lastResult[0]
			self.opinionsShown = True
			self["tab"].setText("Najpopularniejsze opinie  (góra/dół: przewijanie)")
			self["key_blue"].setText("Opis")
			self["description"].setText("Pobieram opinie...")
			self.run("opinions", self.showOpinions, self["description"].setText, client.opinions, movie.id, movie.type)

	def showOpinions(self, opinions):
		self["description"].setText(formatOpinions(opinions))

	# Inne wyniki i ręczne wpisywanie

	def chooseResult(self):
		if self.query:
			self.search(self.showResults, self.loadResults, self.query)

	@staticmethod
	def loadResults(query):
		results = []
		for hit in client.search(query)[:8]:
			info = client.info(hit["id"]) or {}
			title = info.get("title") or hit.get("matchedTitle") or "?"
			kind = ", serial" if hit["type"] == "serial" else ""
			results.append(("%s (%s%s)" % (title, info.get("year") or "?", kind), hit["id"]))
		return results

	def showResults(self, results):
		if not results:
			self["votes"].setText("Filmweb nie zna takiego tytułu.")
			return
		self.session.openWithCallback(self.resultChosen, ChoiceBox, title="Wyniki dla: %s" % self.query, list=results)

	def resultChosen(self, choice):
		if choice:
			self.search(self.showMovie, self.loadMovie, choice[1])
		else:
			self.showMovie(self.lastResult)

	def enterTitle(self):
		self.session.openWithCallback(self.titleEntered, VirtualKeyBoard, title="Tytuł filmu lub serialu", text=self.query)

	def titleEntered(self, text):
		if text and text.strip():
			self.query = text.strip()
			self["title"].setText(self.query)
			self.search(self.showMovie, self.findMovie, self.query, "")

	# Menu i aktualizacja

	def openMenu(self):
		choices = [("Ustawienia", self.openSetup), ("Sprawdź aktualizację", self.checkUpdate)]
		self.session.openWithCallback(self.menuChosen, ChoiceBox, title="Filmweb %s" % VERSION, list=choices)

	def menuChosen(self, choice):
		if choice:
			choice[1]()

	def openSetup(self):
		self.session.open(Setup, "Filmweb", plugin="Extensions/Filmweb")

	def announceUpdate(self, release):
		if release:
			self.setTitle("Filmweb %s  (MENU: jest nowa wersja %s)" % (VERSION, release.version))

	def showMessage(self, text, error=True):
		self.session.open(MessageBox, text, MessageBox.TYPE_ERROR if error else MessageBox.TYPE_INFO, timeout=10)

	def checkUpdate(self):
		self.run("update", self.offerUpdate, self.showMessage, newerRelease)

	def offerUpdate(self, release):
		if not release:
			self.showMessage("Masz najnowszą wersję wtyczki (%s)." % VERSION, error=False)
			return
		self.release = release
		text = "Dostępna jest wersja %s, a masz %s." % (release.version, VERSION)
		if release.notes:
			text += "\n\n%s" % release.notes[:500]
		self.session.openWithCallback(self.updateAccepted, MessageBox, "%s\n\nZainstalować?" % text, MessageBox.TYPE_YESNO)

	def updateAccepted(self, answer):
		if answer:
			self.run("update", self.installUpdate, self.showMessage, downloadRelease, self.release)

	def installUpdate(self, release):
		self.session.openWithCallback(self.updateInstalled, Console, title="Aktualizacja wtyczki Filmweb", cmdlist=["opkg install %s" % PACKAGE], closeOnSuccess=True)

	def updateInstalled(self, *args):
		if installedVersion(join(dirname(__file__), "version.py")) != self.release.version:
			self.showMessage("Instalacja się nie udała. Nadal masz wersję %s." % VERSION)
			return
		self.session.openWithCallback(self.restartAccepted, MessageBox, "Zainstalowano wersję %s. Zacznie działać po restarcie GUI.\n\nZrestartować teraz?" % self.release.version, MessageBox.TYPE_YESNO)

	def restartAccepted(self, answer):
		if answer:
			self.session.open(TryQuitMainloop, QUIT_RESTART)


# --- Podłączenie do Enigmy2 --------------------------------------------------------

def currentProgramme(session):
	"""Nazwa i opis tego, co jest teraz odtwarzane."""
	service = session.nav.getCurrentService()
	info = service and service.info()
	if not info:
		return "", ""
	event = info.getEvent(0)
	if event and event.getEventName():
		return event.getEventName(), eventDescription(event)
	reference = session.nav.getCurrentlyPlayingServiceReference()
	# Nazwa ma sens tylko dla nagrania lub pliku; na żywo byłaby to nazwa kanału.
	return (info.getName() or "", "") if reference and reference.getPath() and "://" not in reference.getPath() else ("", "")


def main(session, service=None, event=None, eventName="", **kwargs):
	if event:
		name, description = eventName or event.getEventName(), eventDescription(event)
	else:
		name, description = currentProgramme(session)
	session.open(FilmwebScreen, name, description)


def sessionStart(session=None, **kwargs):
	patchEventView()


def Plugins(**kwargs):
	return [
		PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, needsRestart=True, fnc=sessionStart),
		PluginDescriptor(
			name="Filmweb",
			description="Ocena filmu lub serialu z filmweb.pl",
			where=[PluginDescriptor.WHERE_EVENTINFO, PluginDescriptor.WHERE_EXTENSIONSMENU, PluginDescriptor.WHERE_PLUGINMENU],
			icon="plugin.png",
			needsRestart=False,
			fnc=main,
		),
	]
