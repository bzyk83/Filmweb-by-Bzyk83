# Filmweb dla OpenATV

Wtyczka Enigma2, która pokazuje oceny filmów i seriali z [filmweb.pl](https://www.filmweb.pl).

- dopisuje ocenę do opisu audycji (przycisk INFO/EPG),
- ma własne okno z oceną, wykresem rozkładu głosów, opisem i najpopularniejszymi opiniami,
- pozwala wybrać inny wynik albo wpisać tytuł ręcznie,
- potrafi się zaktualizować z wydań w tym repozytorium.

Wymaga OpenATV 7.0 lub nowszego.

## Instalacja

Pobierz plik `.ipk` z [najnowszego wydania](https://github.com/bzyk83/Filmweb-by-Bzyk83/releases/latest), skopiuj go do `/tmp` na dekoderze i wpisz w terminalu:

```
opkg install /tmp/enigma2-plugin-extensions-filmweb_*_all.ipk
```

Potem zrestartuj GUI. Kolejne wersje zainstalujesz z okna wtyczki: **MENU > Sprawdź aktualizację**.

## Sterowanie w oknie wtyczki

| Przycisk | Działanie |
|---|---|
| zielony | inne wyniki wyszukiwania |
| żółty | wpisanie tytułu |
| niebieski, lewo, prawo | przełączanie: opis / opinie |
| góra, dół | przewijanie |
| MENU | ustawienia i aktualizacja |

## Dla programistów

```
python3 -m unittest discover tests   # testy, wymagają pakietu twisted
sh build_ipk.sh                      # buduje paczkę .ipk
```

Nowa wersja: zmień numer w `src/Filmweb/version.py`, zbuduj paczkę i dodaj ją do wydania z tagiem `vX.Y`.

Filmweb nie udostępnia oficjalnego API. Wtyczka korzysta z adresów używanych przez jego stronę, więc po zmianach w serwisie może wymagać poprawki. Projekt nie jest powiązany z Filmwebem.
