# -*- coding: utf-8 -*-
from os.path import basename, dirname, isdir, join, normpath
from time import localtime, strftime, time

from enigma import eEPGCache, ePicLoad, ePoint, eServiceCenter, eServiceReference, eTimer
from twisted.internet.threads import deferToThread

from Components.ActionMap import ActionMap
from Components.config import ConfigDirectory, ConfigPassword, ConfigSelection, ConfigSubsection, ConfigYesNo, config
from Components.Label import Label
from Components.MenuList import MenuList
from Components.Pixmap import Pixmap
from Components.ProgressBar import ProgressBar
from Components.ScrollLabel import ScrollLabel
from Components.Sources.StaticText import StaticText
from Components.UsageConfig import defaultMoviePath
from Plugins.Plugin import PluginDescriptor
from Screens.ChoiceBox import ChoiceBox
from Screens.Console import Console
from Screens.EventView import EventViewBase
from Screens.LocationBox import LocationBox
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Screens.Setup import Setup
from Screens.Standby import QUIT_RESTART, TryQuitMainloop
from Screens.VirtualKeyBoard import VirtualKeyBoard
from ServiceReference import ServiceReference

from .disk import isInside, listMovies, pathRequests, pathTitle
from .filmweb import WEEKDAYS, FilmwebClient, FilmwebError, cleanTitle, downloadPoster, formatAvailability, formatCount, formatRate, formatShare, isVideoFile
from .imdb import ImdbClient, ImdbError
from .updater import PACKAGE, UpdateError, downloadRelease, installedVersion, newerRelease
from .version import VERSION

config.plugins.filmweb = ConfigSubsection()
config.plugins.filmweb.showInEventView = ConfigYesNo(default=True)
config.plugins.filmweb.summaryColor = ConfigSelection(default="00FFC200", choices=[
	("00FFC200", "żółty"),  # Ten sam co ocena w oknie wtyczki.
	("00FF8000", "pomarańczowy"),
	("00FF5050", "czerwony"),
	("00FF80C0", "różowy"),
	("0050E050", "zielony"),
	("0040D0FF", "błękitny"),
	("006090FF", "niebieski"),
	("00FFFFFF", "biały"),
	("skin", "jak reszta opisu"),
])
config.plugins.filmweb.showCritics = ConfigYesNo(default=True)
config.plugins.filmweb.showChart = ConfigYesNo(default=True)
config.plugins.filmweb.omdbKey = ConfigPassword(default="", fixed_size=False)  # Zasłonięty, żeby klucz nie trafił na zrzuty ekranu.
config.plugins.filmweb.movieFolder = ConfigDirectory(default=defaultMoviePath() or "/media/hdd/movie/")
config.plugins.filmweb.checkUpdates = ConfigYesNo(default=True)

LOOKUP_DELAY = 600  # ms; przy szybkim przeglądaniu EPG nie pytamy o każdą audycję.
DIALOG_DELAY = 1000  # ms; tyle czekamy z pytaniem o aktualizację, gdy otwarte jest inne okno.
BROWSE_DELAY = 400  # ms; to samo przy przechodzeniu między audycjami w oknie wtyczki.
EPG_RANGE = 48 * 60  # min
SYSTEM_FOLDERS = ["/bin", "/boot", "/dev", "/etc", "/lib", "/proc", "/run", "/sbin", "/sys", "/tmp", "/usr", "/var"]
MAX_CAST = 20
POSTER_FILE = "/tmp/filmweb-poster.jpg"
MIN_DURATION = 10 * 60  # s; przy krótszych audycjach nie dopisujemy oceny do opisu.
SKIPPED_GENRES = (2, 4)  # Rodzaje DVB: wiadomości i sport.

NAME = "Filmweb by Bzyk83"

client = FilmwebClient()
imdb = ImdbClient()


def eventDescription(event):
	return "%s\n%s" % (event.getShortDescription() or "", event.getExtendedDescription() or "")


def isWorthLookup(event):
	try:
		genres = event.getGenreDataList() or []
	except AttributeError:
		genres = []
	return not any(genre[0] in SKIPPED_GENRES for genre in genres) and not 0 < event.getDuration() < MIN_DURATION


# --- Ocena w opisie audycji ---------------------------------------------------

def insertSummary(text, name, summary):
	"""Wstawia ocenę pod tytułem albo na początku, gdy opis nie zaczyna się od tytułu."""
	if name and text.startswith(name):
		rest = text[len(name):].lstrip("\n")
		return "%s\n%s\n\n%s" % (name, summary, rest)
	return "%s\n\n%s" % (summary, text)


def colorize(widget, text):
	"""Koloruje tekst i wraca do koloru ze skórki. Starsze OpenATV (przed 7.6) go nie podaje, tam tekst zostaje zwykły."""
	color = config.plugins.filmweb.summaryColor.value
	if color == "skin":
		return text
	try:
		return r"\c%s%s\c%08X" % (color, text, widget.getForegroundColor() & 0xFFFFFFFF)
	except AttributeError:
		return text


def omdbKey():
	return config.plugins.filmweb.omdbKey.value.strip()


def findWithImdb(key, *request):
	"""Film i jego ocena IMDb. Brak klucza albo błąd OMDb nie może zabrać oceny z Filmwebu."""
	movie = client.find(*request)
	rate = None
	if movie and movie.rate and key:
		try:
			rate = imdb.rate(movie, key, lambda: [person.get("name") for person in client.details(movie.id).get("directors") or []])
		except (ImdbError, FilmwebError) as err:
			print("[Filmweb] %s" % err)
	return movie, rate


def startLookup(screen):
	event = screen.event
	if not event or not config.plugins.filmweb.showInEventView.value:
		return
	if not isWorthLookup(event):
		return
	name = event.getEventName() or ""
	token = screen.filmwebToken

	def found(result):
		movie, imdbRate = result
		# Okno mogło zostać zamknięte albo pokazuje już inną audycję.
		if not movie or not movie.rate or screen.filmwebToken is not token:
			return
		summary = movie.summary(config.plugins.filmweb.showCritics.value, imdbRate)
		widget = screen["epg_description"]
		widget.setText(insertSummary(widget.getText(), name, colorize(widget, summary)))
		if "FullDescription" in screen:
			widget = screen["FullDescription"]
			widget.setText("%s\n\n%s" % (colorize(widget, summary), widget.getText()))

	def failed(failure):
		print("[Filmweb] '%s': %s" % (name, failure.getErrorMessage()))

	deferToThread(findWithImdb, omdbKey(), name, eventDescription(event), event.getDuration() // 60).addCallback(found).addErrback(failed)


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

class Programme:
	"""Audycja z EPG kanału."""

	def __init__(self, begin, duration, name, short, extended):
		self.begin = begin or 0
		self.duration = duration or 0
		self.name = name or ""
		self.description = "%s\n%s" % (short or "", extended or "")

	def time(self):
		start = localtime(self.begin)
		day = "" if start[:3] == localtime()[:3] else "%s " % WEEKDAYS[start.tm_wday]
		return "%s%s-%s" % (day, strftime("%H:%M", start), strftime("%H:%M", localtime(self.begin + self.duration)))


def channelProgrammes(reference, begin):
	"""Audycje kanału od podanej chwili lub od teraz, zależnie od tego, co jest wcześniej."""
	start = min(begin or time(), time())
	events = eEPGCache.getInstance().lookupEvent(["BDTSE", (reference.toString(), 0, int(start), EPG_RANGE)]) or []
	return sorted((Programme(*event) for event in events if event[0] and event[2]), key=lambda programme: programme.begin)


def formatOpinions(opinions):
	texts = []
	for opinion in opinions:
		facts = [fact for fact in (opinion.date, "polubienia: %d" % opinion.likes if opinion.likes else "") if fact]
		header = "%s  %s" % ("%d/10" % opinion.rate if opinion.rate else "bez oceny", opinion.user)
		if facts:
			header += "  (%s)" % ", ".join(facts)
		texts.append("%s\n%s" % (header, "[Opinia zdradza fabułę, więc jest ukryta]" if opinion.text is None else opinion.text))
	return "\n\n".join(texts) or "Nikt jeszcze nie napisał opinii."


class DiskError(Exception):
	pass


def isRecording(reference):
	return bool(reference and reference.getPath() and "://" not in reference.getPath())


def recordingRequests(reference):
	"""Tytuł i opis z EPG dla nagrania albo None, gdy trzeba je odczytać z nazwy pliku."""
	path = reference.getPath()
	if path.lower().endswith(".ts"):
		info = eServiceCenter.getInstance().info(reference)
		name = info and info.getName(reference)
		if name and not isVideoFile(name):
			event = info.getEvent(reference)
			return [(name, eventDescription(event) if event else "")]
	return None


def readFolder(folder):
	try:
		return folder, listMovies(folder)
	except OSError as err:
		raise DiskError("Nie można odczytać folderu %s (%s)." % (folder, err.strerror))


def chooseFolder(session, callback):
	folder = config.plugins.filmweb.movieFolder.value
	session.openWithCallback(callback, LocationBox, text="Wybierz folder z filmami", currDir=folder if isdir(folder) else None, windowTitle="Folder z filmami", inhibitDirs=SYSTEM_FOLDERS)


class FilmwebSetup(Setup):
	def __init__(self, session):
		Setup.__init__(self, session, "Filmweb", plugin="Extensions/Filmweb")

	def keySelect(self):
		if self.getCurrentItem() is config.plugins.filmweb.movieFolder:
			chooseFolder(self.session, self.folderChosen)
		else:
			Setup.keySelect(self)

	def folderChosen(self, folder):
		if folder:
			config.plugins.filmweb.movieFolder.value = folder
			self["config"].invalidateCurrent()


class FilmwebDisk(Screen):
	"""Lista folderów i filmów. Zamyka się z pozycją i sposobem jej użycia ("open" albo "rate")."""

	skin = """
	<screen name="FilmwebDisk" position="center,center" size="1000,626" resolution="1280,720">
		<widget name="folder" position="20,12" size="960,34" font="Regular;24" foregroundColor="#00ffc200" noWrap="1" />
		<widget name="list" position="20,56" size="960,504" font="Regular;24" itemHeight="36" scrollbarMode="showOnDemand" />
		<eLabel position="20,574" size="5,40" backgroundColor="#00c00000" />
		<widget source="key_red" render="Label" position="32,574" size="170,40" font="Regular;20" valign="center" />
		<eLabel position="212,574" size="5,40" backgroundColor="#0000a000" />
		<widget source="key_green" render="Label" position="224,574" size="250,40" font="Regular;20" valign="center" />
		<widget name="hint" position="490,574" size="490,40" font="Regular;20" halign="right" valign="center" />
	</screen>"""

	def __init__(self, session, title, choices, selection=0):
		Screen.__init__(self, session)
		self.setTitle(title)
		self.selection = selection
		self["folder"] = Label(title)
		self["list"] = MenuList(choices)
		self["key_red"] = StaticText("Zamknij")
		self["key_green"] = StaticText("Pokaż ocenę")
		self["hint"] = Label("OK: otwórz folder lub film")
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"cancel": self.close,
			"red": self.close,
			"ok": self.openCurrent,
			"green": self.rateCurrent,
		}, -1)
		self.onLayoutFinish.append(self.selectPrevious)

	def selectPrevious(self):
		self["list"].moveToIndex(self.selection)

	def openCurrent(self):
		self.finish("open")

	def rateCurrent(self):
		self.finish("rate")

	def finish(self, action):
		current = self["list"].getCurrent()
		if current:
			self.close(current[1], action)


class FilmwebScreen(Screen):
	skin = """
	<screen name="FilmwebScreen" position="center,center" size="1000,626" resolution="1280,720">
		<widget name="event" position="20,12" size="960,26" font="Regular;18" noWrap="1" />
		<widget name="title" position="20,41" size="960,40" font="Regular;30" noWrap="1" />
		<widget name="subtitle" position="20,84" size="960,28" font="Regular;20" noWrap="1" />
		<widget name="rate" position="20,126" size="180,80" font="Regular;64" foregroundColor="#00ffc200" valign="center" />
		<widget name="votes" position="205,126" size="365,80" font="Regular;22" valign="center" />
		<widget name="chartTitle" position="580,116" size="400,20" font="Regular;16" halign="center" transparent="1" />
		<widget name="share1" position="580,138" size="40,18" font="Regular;14" halign="center" foregroundColor="#00ffc200" />
		<widget name="bar1" position="586,158" size="28,66" orientation="orBottomToTop" foregroundColor="#00ffc200" backgroundColor="#40404040" />
		<widget name="note1" position="580,226" size="40,22" font="Regular;17" halign="center" transparent="1" />
		<widget name="share2" position="620,138" size="40,18" font="Regular;14" halign="center" foregroundColor="#00ffc200" />
		<widget name="bar2" position="626,158" size="28,66" orientation="orBottomToTop" foregroundColor="#00ffc200" backgroundColor="#40404040" />
		<widget name="note2" position="620,226" size="40,22" font="Regular;17" halign="center" transparent="1" />
		<widget name="share3" position="660,138" size="40,18" font="Regular;14" halign="center" foregroundColor="#00ffc200" />
		<widget name="bar3" position="666,158" size="28,66" orientation="orBottomToTop" foregroundColor="#00ffc200" backgroundColor="#40404040" />
		<widget name="note3" position="660,226" size="40,22" font="Regular;17" halign="center" transparent="1" />
		<widget name="share4" position="700,138" size="40,18" font="Regular;14" halign="center" foregroundColor="#00ffc200" />
		<widget name="bar4" position="706,158" size="28,66" orientation="orBottomToTop" foregroundColor="#00ffc200" backgroundColor="#40404040" />
		<widget name="note4" position="700,226" size="40,22" font="Regular;17" halign="center" transparent="1" />
		<widget name="share5" position="740,138" size="40,18" font="Regular;14" halign="center" foregroundColor="#00ffc200" />
		<widget name="bar5" position="746,158" size="28,66" orientation="orBottomToTop" foregroundColor="#00ffc200" backgroundColor="#40404040" />
		<widget name="note5" position="740,226" size="40,22" font="Regular;17" halign="center" transparent="1" />
		<widget name="share6" position="780,138" size="40,18" font="Regular;14" halign="center" foregroundColor="#00ffc200" />
		<widget name="bar6" position="786,158" size="28,66" orientation="orBottomToTop" foregroundColor="#00ffc200" backgroundColor="#40404040" />
		<widget name="note6" position="780,226" size="40,22" font="Regular;17" halign="center" transparent="1" />
		<widget name="share7" position="820,138" size="40,18" font="Regular;14" halign="center" foregroundColor="#00ffc200" />
		<widget name="bar7" position="826,158" size="28,66" orientation="orBottomToTop" foregroundColor="#00ffc200" backgroundColor="#40404040" />
		<widget name="note7" position="820,226" size="40,22" font="Regular;17" halign="center" transparent="1" />
		<widget name="share8" position="860,138" size="40,18" font="Regular;14" halign="center" foregroundColor="#00ffc200" />
		<widget name="bar8" position="866,158" size="28,66" orientation="orBottomToTop" foregroundColor="#00ffc200" backgroundColor="#40404040" />
		<widget name="note8" position="860,226" size="40,22" font="Regular;17" halign="center" transparent="1" />
		<widget name="share9" position="900,138" size="40,18" font="Regular;14" halign="center" foregroundColor="#00ffc200" />
		<widget name="bar9" position="906,158" size="28,66" orientation="orBottomToTop" foregroundColor="#00ffc200" backgroundColor="#40404040" />
		<widget name="note9" position="900,226" size="40,22" font="Regular;17" halign="center" transparent="1" />
		<widget name="share10" position="940,138" size="40,18" font="Regular;14" halign="center" foregroundColor="#00ffc200" />
		<widget name="bar10" position="946,158" size="28,66" orientation="orBottomToTop" foregroundColor="#00ffc200" backgroundColor="#40404040" />
		<widget name="note10" position="940,226" size="40,22" font="Regular;17" halign="center" transparent="1" />
		<widget name="tab" position="20,252" size="960,28" font="Regular;20" foregroundColor="#00ffc200" />
		<widget name="poster" position="20,284" size="190,280" />
		<widget name="description" position="224,284" size="756,280" font="Regular;22" />
		<widget name="descriptionHigh" position="224,238" size="756,326" font="Regular;22" />
		<eLabel position="20,574" size="5,40" backgroundColor="#00c00000" />
		<widget source="key_red" render="Label" position="32,574" size="170,40" font="Regular;20" valign="center" />
		<eLabel position="212,574" size="5,40" backgroundColor="#0000a000" />
		<widget source="key_green" render="Label" position="224,574" size="170,40" font="Regular;20" valign="center" />
		<eLabel position="404,574" size="5,40" backgroundColor="#00c0a000" />
		<widget source="key_yellow" render="Label" position="416,574" size="170,40" font="Regular;20" valign="center" />
		<eLabel position="596,574" size="5,40" backgroundColor="#000040c0" />
		<widget source="key_blue" render="Label" position="608,574" size="170,40" font="Regular;20" valign="center" />
		<eLabel position="788,574" size="5,40" backgroundColor="#00909090" />
		<widget source="key_menu" render="Label" position="800,574" size="170,40" font="Regular;20" valign="center" />
	</screen>"""

	folder = ""  # Ostatnio przeglądany folder z filmami.
	declinedVersion = ""  # Do restartu GUI nie pytamy drugi raz o tę samą wersję.

	def __init__(self, session, name="", description="", reference=None, begin=0, requests=None, source=""):
		Screen.__init__(self, session)
		self.setTitle("%s %s" % (NAME, VERSION))
		self.requests = requests or [(name, description)]
		self.source = source  # Film, nagranie albo folder z dysku.
		self.query = cleanTitle(self.requests[0][0]) if requests or not source else pathTitle(source)
		self.channel = ""
		self.programmes = []
		self.position = 0
		if reference:
			self.channel = ServiceReference(reference).getServiceName()
			self.programmes = channelProgrammes(reference, begin)
			for index, programme in enumerate(self.programmes):
				if programme.begin <= begin:
					self.position = index
		self.browseTimer = eTimer()
		self.browseTimer.callback.append(self.searchProgramme)
		self.updateTimer = eTimer()
		self.updateTimer.callback.append(self.announceUpdate)
		self.release = None
		self.tokens = {}
		self.lastResult = None
		self.picLoad = None
		self.infoText = ""
		self.tab = "info"  # Zakładka: "info", "opinions" albo "watch".
		self["event"] = Label()
		self["title"] = Label(self.query)
		self["subtitle"] = Label()
		self["rate"] = Label()
		self["votes"] = Label()
		self["chartTitle"] = Label("Procent głosów na oceny od 1 do 10")
		for note in range(1, 11):
			self["note%d" % note] = Label(str(note))
			self["bar%d" % note] = ProgressBar()
			self["share%d" % note] = Label()
		self["tab"] = Label()
		self["poster"] = Pixmap()
		self["description"] = ScrollLabel()
		self["descriptionHigh"] = ScrollLabel()  # Zastępuje "description", gdy wykres jest wyłączony.
		self["key_red"] = StaticText("Zamknij")
		self["key_green"] = StaticText("Inne wyniki")
		self["key_yellow"] = StaticText("Wpisz tytuł")
		self["key_blue"] = StaticText("Opinie")
		self["key_menu"] = StaticText("MENU: opcje")
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions", "MenuActions"], {
			"cancel": self.close,
			"ok": self.close,
			"red": self.close,
			"green": self.chooseResult,
			"yellow": self.enterTitle,
			"blue": self.switchTab,
			"menu": self.openMenu,
			"up": self.scrollUp,
			"down": self.scrollDown,
			"left": self.previousProgramme,
			"right": self.nextProgramme,
		}, -1)
		self["epgActions"] = ActionMap(["EPGSelectActions"], {"epg": self.chooseProgramme}, -1)
		self.onClose.append(self.forget)
		# Enigma2 przyjmuje tu tylko metody ekranu; lambda kończy się awarią w Screen.createGUIScreen().
		self.onLayoutFinish.append(self.firstLookup)

	def firstLookup(self):
		self["poster"].hide()
		self.positions = {name: self[name].instance.position() for name in ("tab", "poster")}
		self.applySettings()
		self.showProgramme()
		if self.source:
			self["event"].setText("Dysk: %s" % basename(self.source.rstrip("/")))
		if self.query and self.source and not self.requests[0][0]:
			self.search(self.showMovie, self.findPath, self.source)
		elif self.query:
			self.search(self.showMovie, self.findMovie, *self.requests[0])
		else:
			self["votes"].setText("Brak tytułu. Żółty przycisk pozwala go wpisać.")
		if config.plugins.filmweb.checkUpdates.value:
			self.run("update", self.updateFound, None, newerRelease)

	def applySettings(self):
		chart = config.plugins.filmweb.showChart.value
		names = ["chartTitle", "description"] + ["%s%d" % (kind, note) for kind in ("note", "bar", "share") for note in range(1, 11)]
		for name in names:
			self.setVisible(name, chart)
		self.setVisible("descriptionHigh", not chart)
		# Nagłówek i okładka idą w górę razem z opisem.
		shift = 0 if chart else self["description"].instance.position().y() - self["descriptionHigh"].instance.position().y()
		for name, position in self.positions.items():
			self[name].instance.move(ePoint(position.x(), position.y() - shift))

	def setVisible(self, name, visible):
		if visible:
			self[name].show()
		else:
			self[name].hide()

	def setInfo(self, text):
		self["description"].setText(text)
		self["descriptionHigh"].setText(text)

	def scrollUp(self):
		self["description"].pageUp()
		self["descriptionHigh"].pageUp()

	def scrollDown(self):
		self["description"].pageDown()
		self["descriptionHigh"].pageDown()

	def forget(self):
		self.browseTimer.stop()
		self.updateTimer.stop()
		self.tokens = {}
		self.picLoad = None

	def run(self, channel, callback, onError, function, *args):
		"""Uruchamia funkcję w tle. W każdym kanale liczy się tylko ostatnie zapytanie."""
		token = self.tokens[channel] = object()

		def done(result):
			if self.tokens.get(channel) is token:
				callback(result)

		def failed(failure):
			print("[Filmweb] %s" % failure.getErrorMessage())
			if onError and self.tokens.get(channel) is token:
				known = failure.check(FilmwebError, UpdateError, DiskError, ImdbError)
				onError(failure.getErrorMessage() if known else "Wystąpił błąd wtyczki.")

		deferToThread(function, *args).addCallback(done).addErrback(failed)

	# Audycje kanału

	def showProgramme(self):
		if self.programmes:
			programme = self.programmes[self.position]
			self["event"].setText("%s  %s   (lewo/prawo: inne audycje, EPG: lista)" % (self.channel, programme.time()))

	def previousProgramme(self):
		self.selectProgramme(self.position - 1)

	def nextProgramme(self):
		self.selectProgramme(self.position + 1)

	def selectProgramme(self, position):
		if not 0 <= position < len(self.programmes):
			return
		self.position = position
		self.query = cleanTitle(self.programmes[position].name)
		self.tokens.pop("search", None)  # Odpowiedź dla poprzedniej audycji już się nie liczy.
		self.showProgramme()
		self.clearMovie("Szukam w Filmwebie...")
		self.browseTimer.start(BROWSE_DELAY, True)

	def searchProgramme(self):
		programme = self.programmes[self.position]
		self.search(self.showMovie, self.findMovie, programme.name, programme.description, programme.duration // 60)

	def chooseProgramme(self):
		if self.programmes:
			choices = [("%s  %s" % (programme.time(), programme.name), index) for index, programme in enumerate(self.programmes)]
			self.session.openWithCallback(self.programmeChosen, ChoiceBox, title="Program kanału %s" % self.channel, list=choices, selection=self.position)

	def programmeChosen(self, choice):
		if choice:
			self.selectProgramme(choice[1])

	# Filmy na dysku

	def openDisk(self):
		root = config.plugins.filmweb.movieFolder.value
		if not isdir(root):
			chooseFolder(self.session, self.rootChosen)
			return
		folder = FilmwebScreen.folder
		self.openFolder(folder if folder and isInside(folder, root) and isdir(folder) else root)

	def rootChosen(self, folder):
		if folder:
			config.plugins.filmweb.movieFolder.value = folder
			config.plugins.filmweb.movieFolder.save()
			self.openFolder(folder)

	def openFolder(self, folder):
		# W tle, bo uśpiony dysk albo folder sieciowy może odpowiadać kilka sekund.
		self.run("disk", self.showFolder, self.showMessage, readFolder, normpath(folder))

	def showFolder(self, result):
		if not self.execing:  # W międzyczasie otwarto inne okno.
			return
		folder, entries = result
		previous = FilmwebScreen.folder
		FilmwebScreen.folder = folder
		choices = [("[%s]" % entry.name if entry.folder else entry.name, entry) for entry in entries]
		selection = 0
		if folder != normpath(config.plugins.filmweb.movieFolder.value):
			choices.insert(0, ("[..]", None))
		for index, (_name, entry) in enumerate(choices):
			if entry and entry.path in (previous, self.source):
				selection = index  # Po powrocie zaznaczony jest folder, z którego się wyszło, albo ostatni film.
		if choices:
			self.session.openWithCallback(self.diskChosen, FilmwebDisk, "Filmy: %s" % (basename(folder) or folder), choices, selection)
		else:
			self.showMessage("W folderze %s nie ma filmów. Inny folder można wybrać w ustawieniach wtyczki." % folder, error=False)

	def diskChosen(self, entry=None, action=None):
		"""Wybór z listy. entry to pozycja, None oznacza folder wyżej; brak argumentów to zamknięcie listy."""
		if not action:
			return
		if action == "open" and (entry is None or entry.folder):
			self.openFolder(entry.path if entry else dirname(FilmwebScreen.folder))
		else:  # Zielony na [..] ocenia folder, który jest właśnie otwarty.
			self.selectPath(entry.path if entry else FilmwebScreen.folder)

	def selectPath(self, path):
		requests = recordingRequests(eServiceReference(1, 0, path))
		self.source = path
		self.query = cleanTitle(requests[0][0]) if requests else pathTitle(path)
		self["event"].setText("Dysk: %s" % basename(path))
		self.clearMovie("")
		if requests:
			self.search(self.showMovie, self.findMovie, *requests[0])
		else:
			self.search(self.showMovie, self.findPath, path)

	# Film

	def search(self, callback, function, *args):
		self.browseTimer.stop()  # Nowsze zapytanie zastępuje to, które czeka.
		self["votes"].setText("Szukam w Filmwebie...")
		self.run("search", callback, self["votes"].setText, function, *args)

	@staticmethod
	def findMovie(name, description, minutes=0):
		movie = client.find(name, description, minutes)
		return movie and (movie, client.details(movie.id))

	@staticmethod
	def findPath(path):
		for request in pathRequests(path):
			result = FilmwebScreen.findMovie(*request)
			if result:
				return result
		return None

	@staticmethod
	def loadMovie(movieId):
		movie = client.movie(movieId)
		return movie and (movie, client.details(movie.id))

	def clearMovie(self, message):
		self.lastResult = None
		self.infoText = ""
		self.tokens.pop("extras", None)
		self["title"].setText(self.query)
		self["subtitle"].setText("")
		self["rate"].setText("")
		self["votes"].setText(message)
		self.hidePoster()
		self.showVotes([0] * 10)
		self.showInfo()

	def showMovie(self, result):
		if not result:
			self.clearMovie("Nie znaleziono pewnego dopasowania. Zielony przycisk pokaże podobne tytuły.")
			return
		self.lastResult = result
		self.tokens.pop("extras", None)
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
		self.hidePoster()
		self.run("poster", self.showPoster, None, downloadPoster, movie.poster)

	def hidePoster(self):
		self.tokens.pop("poster", None)
		self.picLoad = None  # Kończy też ewentualne dekodowanie poprzedniej okładki.
		self["poster"].hide()

	def showPoster(self, image):
		if not image:
			return
		with open(POSTER_FILE, "wb") as target:
			target.write(image)
		size = self["poster"].instance.size()
		self.picLoad = ePicLoad()
		self.picLoad.PictureData.get().append(self.posterDecoded)
		self.picLoad.setPara((size.width(), size.height(), 1, 1, False, 1, "#00000000"))
		self.picLoad.startDecode(POSTER_FILE)

	def posterDecoded(self, info=None):
		picture = self.picLoad.getData() if self.picLoad else None
		if picture is not None:
			self["poster"].instance.setPixmap(picture)
			self["poster"].show()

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
		if self.tab == "info":
			self.setInfo(self.infoText)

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

	def selectTab(self, tab, title, nextTitle, text):
		self.tokens.pop("tab", None)  # Odpowiedź dla poprzedniej zakładki już się nie liczy.
		self.tab = tab
		self["tab"].setText("%s  (góra/dół: przewijanie)" % title)
		self["key_blue"].setText(nextTitle)
		self.setInfo(text)

	def switchTab(self):
		"""Niebieski przycisk: opis, opinie, gdzie obejrzeć i znowu opis."""
		if self.tab == "watch":
			self.showInfo()
		elif self.lastResult:
			if self.tab == "info":
				self.openOpinions()
			else:
				self.openWatch()

	def showInfo(self):
		self.selectTab("info", "Opis i obsada", "Opinie", self.infoText)

	def openOpinions(self):
		movie = self.lastResult[0]
		self.selectTab("opinions", "Najpopularniejsze opinie", "Gdzie obejrzeć", "Pobieram opinie...")
		self.run("tab", self.showOpinions, self.setInfo, client.opinions, movie.id, movie.type)

	def openWatch(self):
		self.selectTab("watch", "Gdzie obejrzeć", "Opis", "Sprawdzam, gdzie można to obejrzeć...")
		self.run("tab", self.showWatch, self.setInfo, client.availability, self.lastResult[0])

	def showWatch(self, availability):
		self.setInfo(formatAvailability(availability, time()))

	def showOpinions(self, opinions):
		self.setInfo(formatOpinions(opinions))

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
		choices = [("Filmy na dysku", self.openDisk), ("Ustawienia", self.openSetup), ("Sprawdź aktualizację", self.checkUpdate)]
		if self.programmes:
			choices.insert(0, ("Program kanału", self.chooseProgramme))
		if self.lastResult:
			choices.insert(0, ("Gdzie obejrzeć", self.openWatch))
		self.session.openWithCallback(self.menuChosen, ChoiceBox, title="%s %s" % (NAME, VERSION), list=choices)

	def menuChosen(self, choice):
		if choice:
			choice[1]()

	def openSetup(self):
		self.previousKey = omdbKey()
		self.session.openWithCallback(self.settingsClosed, FilmwebSetup)

	def settingsClosed(self, *args):
		self.applySettings()
		key = omdbKey()
		if key and key != self.previousKey:
			self.run("key", self.keyAccepted, self.showMessage, imdb.check, key)

	def keyAccepted(self, _result):
		self.showMessage("Klucz OMDb działa. Ocena IMDb pojawi się w opisie audycji obok oceny z Filmwebu.", error=False)

	def updateFound(self, release):
		if release:
			self.setTitle("%s %s  (jest nowa wersja %s)" % (NAME, VERSION, release.version))
			if release.version != FilmwebScreen.declinedVersion:
				self.release = release
				self.announceUpdate()

	def announceUpdate(self):
		if self.execing:
			self.offerUpdate(self.release)
		else:  # Enigma2 pozwala otworzyć okno tylko z tego, które jest na wierzchu.
			self.updateTimer.start(DIALOG_DELAY, True)

	def showMessage(self, text, error=True):
		if not self.execing:  # Na wierzchu jest inne okno, a Enigma2 nie pozwala wtedy otworzyć następnego.
			return
		self.session.open(MessageBox, text, MessageBox.TYPE_ERROR if error else MessageBox.TYPE_INFO, timeout=10)

	def checkUpdate(self):
		self.updateTimer.stop()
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
		else:
			FilmwebScreen.declinedVersion = self.release.version

	def installUpdate(self, release):
		self.session.openWithCallback(self.updateInstalled, Console, title="Aktualizacja: %s" % NAME, cmdlist=["opkg install %s" % PACKAGE], closeOnSuccess=True)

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
	"""Nazwa, opis i początek tego, co jest teraz odtwarzane."""
	service = session.nav.getCurrentService()
	info = service and service.info()
	if not info:
		return "", "", 0
	event = info.getEvent(0)
	if event and event.getEventName():
		return event.getEventName(), eventDescription(event), event.getBeginTime()
	reference = session.nav.getCurrentlyPlayingServiceReference()
	# Nazwa ma sens tylko dla nagrania lub pliku; na żywo byłaby to nazwa kanału.
	return (info.getName() or "", "", 0) if isRecording(reference) else ("", "", 0)


def main(session, service=None, event=None, eventName="", **kwargs):
	if event:
		name, description, begin = eventName or event.getEventName(), eventDescription(event), event.getBeginTime()
		reference = getattr(service, "ref", service)
	else:
		name, description, begin = currentProgramme(session)
		reference = session.nav.getCurrentlyPlayingServiceReference()
	if isRecording(reference):
		if isVideoFile(name):  # Zamiast tytułu jest tylko nazwa pliku.
			session.open(FilmwebScreen, source=reference.getPath())
			return
		reference = None  # Nagranie nie ma kolejnych audycji.
	session.open(FilmwebScreen, name, description, reference, begin)


def movieList(session, service, **kwargs):
	"""Pozycja w menu listy filmów OpenATV."""
	session.open(FilmwebScreen, requests=recordingRequests(service), source=service.getPath())


def patchMovieList():
	"""Przycisk przypisany do wtyczki na liście filmów OpenATV działa też na folderach. Sam system pomija wtedy wtyczki."""
	from Screens.MovieSelection import MovieSelection
	if hasattr(MovieSelection, "filmwebCallButton"):
		return
	original = MovieSelection._callButton

	def callButton(self, name):
		if name == "@%s" % NAME:
			item = self.getCurrentSelection()
			# Pozycja ".." nie ma danych w item[1].
			if item and item[0] and item[1] and item[0].flags & eServiceReference.mustDescent and item[0].getPath().startswith("/"):
				self.session.open(FilmwebScreen, source=item[0].getPath())
				return
		original(self, name)

	MovieSelection.filmwebCallButton = original
	MovieSelection._callButton = callButton


def sessionStart(session=None, **kwargs):
	patchEventView()
	try:
		patchMovieList()
	except (ImportError, AttributeError) as err:  # Inna wersja systemu; reszta wtyczki działa bez tego.
		print("[Filmweb] Lista filmów: %s" % err)


def Plugins(**kwargs):
	return [
		PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, needsRestart=True, fnc=sessionStart),
		PluginDescriptor(
			name=NAME,
			description="Ocena filmu lub serialu z filmweb.pl",
			where=[PluginDescriptor.WHERE_EVENTINFO, PluginDescriptor.WHERE_EXTENSIONSMENU, PluginDescriptor.WHERE_PLUGINMENU],
			icon="plugin.png",
			needsRestart=False,
			fnc=main,
		),
		PluginDescriptor(name=NAME, description="Ocena filmu z Filmwebu", where=PluginDescriptor.WHERE_MOVIELIST, needsRestart=False, fnc=movieList),
	]
