# Brother HL-1210W Monitor

Monitor stanu drukarki **Brother HL-1210W** (i podobnych z serii HL-1110/1210W) dla Windows.
Pokazuje rzeczywisty poziom tonera i bębna, status drukarki i historię błędów,
podpowiada, co zrobić przy problemach z tonerem (także zamiennikami), i wysyła
powiadomienia Windows.

> **Uczciwie o możliwościach:** program **nie omija** zabezpieczeń drukarki i **nie zeruje
> zdalnie** liczników tonera ani bębna, bo HL-1210W na to nie pozwala. Licznik zeruje się
> przyciskiem na drukarce. Program mówi, co się dzieje i co zrobić.

## Funkcje

- Odczyt z panelu WWW drukarki: status (`Ready`, `No Toner`, `Replace Toner`...), % tonera,
  % bębna i liczba stron, licznik stron, liczba wymian tonera, 10 ostatnich błędów, wersja firmware.
- Diagnoza z podpowiedziami:
  - **`No Toner`**: drukarka **nie wykrywa wkładu**, najczęściej zły typ tonera (np. TN-1090 zamiast TN-1050)
    albo źle osadzony wkład. Ustawienie *Continue* tu nie pomaga.
  - **`Replace Toner`**: toner zużyty według licznika. Po włożeniu nowego wkładu licznik mógł się nie wyzerować.
  - Ostrzeżenie o kończącym się bębnie.
- Przełączanie opcji drukarki **Replace Toner: Continue / Stop** (*Continue* pozwala drukować dalej,
  gdy licznik uzna toner za zużyty).
- **Powiadomienia Windows** (toast) przy problemie, tonerze ≤ 10% i bębnie ≤ 5%.
  Każde powiadomienie przychodzi raz, nie przy każdym odświeżeniu.
- Automatyczne odświeżanie co 30 s.
- Wersja USB: dodatkowo stan kolejek wydruku Windows i strona testowa.
- Wbudowana instrukcja postępowania po wymianie tonera.

## Wymagania

- Windows 10/11 (powiadomienia i odczyt kolejki USB korzystają z PowerShell).
- Python 3.8+ z Tkinter (standardowa instalacja z python.org). **Bez dodatkowych bibliotek.**
- Drukarka podłączona do sieci (Wi-Fi/LAN) z dostępnym panelem WWW. Przez USB Windows nie
  podaje poziomu tonera, dlatego obie wersje czytają dane z panelu WWW.

## Uruchomienie

```
python brother_monitor.py        # wersja sieciowa
python brother_monitor_usb.py    # wersja z kolejką USB i stroną testową
python brother_ews.py [IP]       # szybki odczyt stanu w konsoli
```

Aby uruchamiać bez okna konsoli, użyj `pythonw.exe`, np. ze skrótu na pulpicie:

```
Element docelowy: C:\...\Python313\pythonw.exe "C:\ścieżka\do\brother_monitor_usb.py"
Rozpocznij w:     C:\ścieżka\do\projektu
```

Adres IP drukarki wpisz w oknie i kliknij **Połącz**. Zapisuje się w `brother_config.json`.
Domyślny adres to `192.168.1.51`, możesz go zmienić w `brother_ews.py` (`DEFAULT_IP`).

## Pliki

| Plik | Opis |
|---|---|
| `brother_ews.py` | Moduł wspólny: odczyt panelu WWW, zmiana ustawień, diagnoza, powiadomienia, konfiguracja |
| `brother_monitor.py` | Okno programu (wersja sieciowa) |
| `brother_monitor_usb.py` | Okno programu + kolejki Windows i strona testowa |
| `brother_config.json` | Tworzony automatycznie: IP, włączenie powiadomień, stan wysłanych powiadomień (nie jest w repozytorium) |

## Jak to działa

Drukarka udostępnia wbudowany panel WWW (EWS). Program pobiera z niego strony:

| Strona | Dane |
|---|---|
| `/general/status.html` | Device Status |
| `/general/information.html?kind=item` | Maintenance Information: toner, bęben, liczniki, historia błędów |
| `/general/replacetoner.html` | Ustawienie Replace Toner (odczyt i zapis: pole `B216`, `1` = Continue, `2` = Stop) |

Dane są wyciągane z HTML wyrażeniami regularnymi (`urllib` ze standardowej biblioteki).
Zmiana ustawienia działa tylko wtedy, gdy w panelu nie ustawiono hasła administratora.
Powiadomienia to toasty Windows wywoływane przez PowerShell (WinRT), bez dodatkowych modułów.

## Tonery i bęben: ważne

| Część | HL-1210W | Uwagi |
|---|---|---|
| Toner | **TN-1050** (zamienniki z HL-1210W na liście zgodności) | **TN-1090** (do HL-1222WE/DCP-1622WE) **nie jest wykrywany**: drukarka pokazuje `No Toner`. Sprawdzone. |
| Bęben | DR-1050, w praktyce działa też DR-1090 | Drukarka tylko liczy strony bębna, nie rozpoznaje jego typu. |

Przy zakupie kieruj się **listą drukarek w ofercie**, a nie samym numerem wkładu.

## Po wymianie tonera

1. Włóż toner do bębna, aż zielona dźwignia kliknie. Zdejmij wszystkie zabezpieczenia.
2. Włóż zespół do drukarki, zamknij pokrywę i odśwież program.
3. `Ready` i toner 100%: gotowe.
4. `No Toner`: drukarka nie widzi wkładu. Sprawdź typ tonera i osadzenie.
   Test: włóż stary wkład. Jeśli z nim status zmieni się na `Replace Toner`, winny jest nowy wkład.
5. `Replace Toner` przy nowym wkładzie: licznik się nie wyzerował. Spróbuj resetu przyciskiem
   (instrukcja w programie, przycisk *Instrukcja po wymianie tonera*) albo ustaw *Continue*.

> Procedura resetu przyciskiem pochodzi z ogólnodostępnych opisów dla tej serii i **może nie
> działać na każdym egzemplarzu i wersji firmware**. W HL-1210W przycisk Go to przycisk
> z ikoną włącznika. Przytrzymany przy włączonej drukarce wyłącza ją.

## Ograniczenia

- Brak zdalnego zerowania liczników i omijania wykrywania wkładu: drukarka tego nie udostępnia.
- Powiadomienia działają tylko, gdy okno programu jest otwarte.
- Parsowanie HTML jest dopasowane do firmware 1.21 HL-1210W. Inne modele i wersje firmware
  mogą wymagać poprawek w `brother_ews.py`.

## Licencja

[MIT](LICENSE): możesz swobodnie używać, kopiować, zmieniać i rozpowszechniać kod,
pod warunkiem zachowania informacji o licencji. Oprogramowanie jest udostępniane
„tak jak jest”, bez żadnych gwarancji.

## Zastrzeżenie

Projekt nie jest powiązany z Brother Industries, Ltd. „Brother” i nazwy modeli są
znakami towarowymi ich właścicieli. Używasz na własną odpowiedzialność.
