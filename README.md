# Filmweb by Bzyk83

Wtyczka Enigma2 dla OpenATV, która pokazuje oceny filmów i seriali z [filmweb.pl](https://www.filmweb.pl).

- dopisuje ocenę do opisu audycji (przycisk INFO/EPG),
- ma własne okno z oceną, okładką, wykresem rozkładu głosów, opisem i najpopularniejszymi opiniami,
- pozwala wybrać inny wynik albo wpisać tytuł ręcznie,
- potrafi się zaktualizować z tego repozytorium.

Wymaga OpenATV 7.0 lub nowszego.

## Najnowsza wersja: 1.5.1

- oceny krótkich filmów, na przykład „Epoka lodowcowa: Mamucia gwiazdka”

[Pobierz paczkę .ipk](dist/enigma2-plugin-extensions-filmweb_1.5.1_all.ipk)

## Zrzuty ekranu

Ocena, wykres głosów, okładka i opis:

![Okno wtyczki z oceną, wykresem, okładką i opisem](screenshots/opis.jpg)

Najpopularniejsze opinie:

![Okno wtyczki z opiniami](screenshots/opinie.jpg)

Lista audycji kanału z EPG:

![Lista audycji kanału](screenshots/epg.jpg)

## Instalacja

Pobierz paczkę `.ipk` z katalogu [dist](dist), skopiuj go do `/tmp` na dekoderze i wpisz w terminalu:

```
opkg install /tmp/enigma2-plugin-extensions-filmweb_*_all.ipk
```

Potem zrestartuj GUI. Kolejne wersje zainstalujesz z okna wtyczki: **MENU > Sprawdź aktualizację**.

## Sterowanie w oknie wtyczki

| Przycisk | Działanie |
|---|---|
| zielony | inne wyniki wyszukiwania |
| żółty | wpisanie tytułu |
| niebieski | przełączanie: opis / opinie |
| lewo, prawo | poprzednia i następna audycja na kanale |
| EPG | lista audycji kanału |
| góra, dół | przewijanie |
| MENU | program kanału, ustawienia i aktualizacja |

## Dla programistów

```
python3 -m unittest discover tests   # testy, wymagają pakietu twisted
sh build_ipk.sh                      # buduje paczkę .ipk
```

Nowa wersja: zmień numer w `src/Filmweb/version.py`, opisz zmiany w `NOTES.txt` i w sekcji „Najnowsza wersja” powyżej, uruchom `sh build_ipk.sh` i wyślij wszystko razem z katalogiem `dist` do gałęzi `main`. W `dist` zostaje tylko najnowsza paczka. Od tej chwili wtyczki na dekoderach widzą aktualizację.

Filmweb nie udostępnia oficjalnego API. Wtyczka korzysta z adresów używanych przez jego stronę, więc po zmianach w serwisie może wymagać poprawki. Projekt nie jest powiązany z Filmwebem.
