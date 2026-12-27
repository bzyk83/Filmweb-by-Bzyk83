# Filmweb by Bzyk83

Wtyczka Enigma2 dla OpenATV, która pokazuje oceny filmów i seriali z [filmweb.pl](https://www.filmweb.pl).

- dopisuje ocenę do opisu audycji (przycisk INFO/EPG),
- ma własne okno z oceną, okładką, wykresem rozkładu głosów, opisem i najpopularniejszymi opiniami,
- pozwala wybrać inny wynik albo wpisać tytuł ręcznie.

Wymaga OpenATV 7.0 lub nowszego.

## Najnowsza wersja: 1.6.3

[Pobierz paczkę .ipk](dist/enigma2-plugin-extensions-filmweb_1.6.3_all.ipk)

## Zrzuty ekranu

Ocena, wykres głosów, okładka i opis:

![Okno wtyczki z oceną, wykresem, okładką i opisem](screenshots/opis.jpg)

Wykres można wyłączyć w ustawieniach, wtedy mieści się więcej opisu:

![Okno wtyczki bez wykresu](screenshots/bez-wykresu.jpg)

Najpopularniejsze opinie:

![Okno wtyczki z opiniami](screenshots/opinie.jpg)

Opinie przy wyłączonym wykresie:

![Okno wtyczki z opiniami bez wykresu](screenshots/opinie-bez-wykresu.jpg)

Ocena w opisie audycji (przycisk INFO), kolor można wybrać w ustawieniach:

![Opis audycji z oceną z Filmwebu](screenshots/info.jpg)

Inne wyniki dla filmu (zielony przycisk):

![Lista innych wyników dla tytułu](screenshots/inne-wyniki.jpg)

Lista audycji kanału z EPG:

![Lista audycji kanału](screenshots/epg.jpg)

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
| niebieski | przełączanie: opis / opinie |
| lewo, prawo | poprzednia i następna audycja na kanale |
| EPG | lista audycji kanału |
| góra, dół | przewijanie |
| MENU | program kanału, ustawienia (między innymi wykres i kolor oceny w opisie audycji) i aktualizacja |

## Uwagi

Filmweb nie udostępnia oficjalnego API. Wtyczka korzysta z adresów używanych przez jego stronę, więc po zmianach w serwisie może wymagać poprawki. Projekt nie jest powiązany z Filmwebem.
