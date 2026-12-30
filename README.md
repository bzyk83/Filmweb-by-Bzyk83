# Filmweb by Bzyk83

Wtyczka Enigma2 dla OpenATV, która pokazuje oceny filmów i seriali z [filmweb.pl](https://www.filmweb.pl).

- dopisuje ocenę do opisu audycji (przycisk INFO/EPG),
- ma własne okno z oceną, okładką, wykresem rozkładu głosów, opisem i najpopularniejszymi opiniami,
- pozwala wybrać inny wynik albo wpisać tytuł ręcznie,
- pokazuje, gdzie można obejrzeć film: w telewizji, w serwisach VOD i w kinach,
- pokazuje oceny nagrań i filmów z dysku dekodera.

Wymaga OpenATV 7.0 lub nowszego.

## Najnowsza wersja: 1.10

[Pobierz paczkę .ipk](dist/enigma2-plugin-extensions-filmweb_1.10_all.ipk)

## Zrzuty ekranu

Ocena, wykres głosów, okładka i opis:

![Okno wtyczki z oceną, wykresem, okładką i opisem](screenshots/opis.jpg)

Wykres można wyłączyć w ustawieniach, wtedy mieści się więcej opisu:

![Okno wtyczki bez wykresu](screenshots/bez-wykresu.jpg)

Najpopularniejsze opinie:

![Okno wtyczki z opiniami](screenshots/opinie.jpg)

Opinie przy wyłączonym wykresie:

![Okno wtyczki z opiniami bez wykresu](screenshots/opinie-bez-wykresu.jpg)

Gdzie obejrzeć film: w telewizji i w serwisach VOD:

![Okno wtyczki z listą miejsc, gdzie można obejrzeć film](screenshots/gdzie-obejrzec.jpg)

Oceny z Filmwebu i IMDb w opisie audycji (przycisk INFO). Kolor można wybrać w ustawieniach, a ocena IMDb wymaga [klucza OMDb](#ocena-imdb):

![Opis audycji z oceną z Filmwebu i IMDb](screenshots/info.jpg)

Inne wyniki dla filmu (zielony przycisk):

![Lista innych wyników dla tytułu](screenshots/inne-wyniki.jpg)

Lista audycji kanału z EPG:

![Lista audycji kanału](screenshots/epg.jpg)

Ocena filmu z dysku:

![Okno wtyczki z oceną nagrania z dysku](screenshots/dysk.jpg)

Menu:

![Menu wtyczki](screenshots/menu.jpg)

Ustawienia:

![Ustawienia wtyczki](screenshots/ustawienia.jpg)

## Instalacja

Pobierz paczkę `.ipk` z katalogu [dist](dist), skopiuj go do `/tmp` na dekoderze i wpisz w terminalu:

```
opkg install /tmp/enigma2-plugin-extensions-filmweb_*_all.ipk
```

Potem zrestartuj GUI. O nowej wersji wtyczka powie sama po otwarciu jej okna. Możesz też wybrać **MENU > Sprawdź aktualizację**.

## Sterowanie w oknie wtyczki

| Przycisk | Działanie |
|---|---|
| zielony | inne wyniki wyszukiwania |
| żółty | wpisanie tytułu |
| niebieski | przełączanie: opis / opinie / gdzie obejrzeć |
| lewo, prawo | poprzednia i następna audycja na kanale |
| EPG | lista audycji kanału |
| góra, dół | przewijanie |
| MENU | gdzie obejrzeć, program kanału, filmy na dysku, ustawienia (między innymi folder z filmami, wykres i kolor oceny w opisie audycji) i aktualizacja |

## Filmy na dysku

Wybierz **MENU > Filmy na dysku**, a potem film z listy (OK). Folder ustawisz w **MENU > Ustawienia > Folder z filmami**. Ocenę otworzysz też z menu listy filmów OpenATV, pozycją „Ocena filmu z Filmwebu”.

Możesz też przypisać ocenę do jednego przycisku. Na liście filmów OpenATV naciśnij **MENU > Ustawienia...**, znajdź wśród ustawień przycisków wybrany kolor (na przykład długie naciśnięcie żółtego), ustaw „Ocena filmu z Filmwebu” i zapisz. Ten przycisk działa także na zaznaczonym folderze.

Serial ocenisz bez wchodzenia w odcinki. Zaznacz jego folder na liście „Filmy na dysku” i naciśnij zielony przycisk (OK otwiera folder). Nazwa może mieć dopisek sezonu, na przykład `Fargo S01`, a przy folderze `Sezon 1` liczy się nazwa folderu wyżej.

Tytuł i rok wtyczka odczytuje z danych nagrania albo z nazwy pliku. Najpewniej rozpoznaje nazwy z rokiem, na przykład `Matrix (1999).mkv`.

## Ocena IMDb

W opisie audycji obok oceny z Filmwebu może być też ocena IMDb. Potrzebny jest do tego własny, darmowy klucz z [omdbapi.com](https://www.omdbapi.com/apikey.aspx) (1000 zapytań dziennie). Wpisz go w **MENU > Ustawienia > Klucz OMDb**. Bez klucza wtyczka pokazuje tylko ocenę z Filmwebu.

## Uwagi

 Projekt nie jest powiązany z Filmwebem.
