# RCBitSide V1.0 — instrukcja obsługi

RCBitSide to wtyczka JSFX do REAPER-a, która robi stereo z jednej ścieżki mono (np. ze
sprężynowego pogłosu nagranego jednym kablem). Zasada jest jedna: **Mid zostaje oryginałem**.
Wtyczka niczego nie zmienia w tym, co słychać w mono — dodaje tylko kanał **Side**.
Dzięki temu po zsumowaniu do mono (telefon, radio, nagłośnienie) dostajesz dokładnie to,
co nagrałeś, bez filtra grzebieniowego i bez zmiany barwy.

Poziomy ustawia się w **bitach**, tak jak w RCBitRangeGain: wzmocnienie = 2^bity,
krok 0,05 bita. −1 bit = połowa amplitudy, −2,5 bita ≈ −15 dB.

Autor: Dima Gorelik, 2026. Licencja GPL v3.

---

## 1. Instalacja

1. Skopiuj plik `RCBitSide V1.0` do folderu efektów REAPER-a:
   `Options → Show REAPER resource path…` → folder `Effects` (dowolny podfolder).
2. W przeglądarce FX kliknij prawym przyciskiem i wybierz **Rescan**.
3. Dodaj efekt **JS: RCBitSide V1.0** na ścieżkę z nagraniem mono.

Wtyczka ma 2 wejścia i 2 wyjścia. Na ścieżce mono REAPER podaje ten sam sygnał na oba
wejścia — tak ma być.

---

## 2. Jak to działa

Wyjście jest liczone tak:

- **L** = wejście L + S
- **R** = wejście R − S

więc (L + R) / 2 to zawsze oryginał. Cała praca dzieje się w S. Jeśli na wejściu jest już
stereo, jego własny Side przechodzi bez zmian, a S jest do niego dodawane.

Stereo jest trochę głośniejsze od mono o 10·log10(1 + S²/M²). Przy domyślnych −2,5 bita to
tylko **+0,13 dB** — dlatego szerokość jest „skuteczna, a nie głośna”.

### Opóźnienie

Wtyczka ma stałe opóźnienie (około 107 ms przy 48 kHz i 96 kHz, 2,5 bloku FFT), które
REAPER kompensuje sam (PDC). Opóźnienie nie zmienia się przy włączaniu i wyłączaniu części.
Wtyczka jest przeznaczona do produkcji i miksu, nie do grania na żywo przez monitor.

---

## 3. Trzy części

Każda część ma własny przełącznik (checkbox w nagłówku sekcji). Wyłączona część nie zużywa
procesora. Wszystkie przełączenia są płynne (5 ms), bez trzasków.

### Część 1 — Width (szerokość)

S = dokładna, opóźniona kopia oryginału. To klasyczna pseudo-stereofonia (efekt Haasa
z odwróconą fazą po jednej stronie) — ale tylko w Side, więc mono się nie zmienia.

| Kontrolka | Co robi |
|---|---|
| **Width On** | Włącza część. |
| **Level (bit)** | Poziom Side, od −12 do 0 bitów, krok 0,05. Domyślnie −2,5. |
| **Delay (ms)** | Opóźnienie kopii, 1–40 ms, krok 0,5. Domyślnie **15 ms** (wybrane na odsłuchu). |
| **Polarity** | + albo −: zamienia strony obrazu. |
| **Side HP** | Filtr górnoprzepustowy tylko na Side: Off, 150, 300, 500 Hz. Zabiera bas z Side, czyli „przywraca środek” — bas zostaje w mono, a szerokość jest od środka pasma w górę. |
| **HP Type** | **Causal** — klasyczny filtr Linkwitz-Riley 24 dB/okt; **Linear** — filtr liniowo-fazowy, bardzo stromy. |

Na sprężynie opóźniona kopia może lekko przechylić bas w jedną stronę (rezonans sprężyny).
Jeśli bas „ucieka” w bok, włącz Side HP 150 albo 300 Hz.

### Część 2 — Panorama (psychoakustyczna mapa fazowa)

S = Mid przesunięty w fazie, z innym kątem w każdym zakresie częstotliwości. Kąt decyduje,
gdzie słychać dany zakres:

- 0° — w lewo, 180° — w prawo,
- ±90° — w środku, „nad głową”, przestrzennie.

Pięć punktów P1–P5 (częstotliwość + kąt). W trybie **Zones** każdy punkt trzyma swój kąt od
swojej częstotliwości do następnego punktu (przejścia są gładkie). W trybie **Smooth** kąt
płynnie przechodzi przez punkty.

| Kontrolka | Co robi |
|---|---|
| **Panorama On** | Włącza część. |
| **Level (bit)** | Poziom Side tej części, krok 0,05 bita. Domyślnie −2,5. |
| **Curve** | Zones albo Smooth. |
| **P1…P5 Freq / Angle** | Punkty mapy. W oknie: przeciągnij punkt po łuku nad głową (kąt), kółko myszy nad punktem zmienia częstotliwość. |

Presety:

- **ChatGPT map** — 20/400/2000/6000/11000 Hz, kąty 25/60/120/160/180 (domyślny).
- **±90 Air** — te same częstotliwości, kąty +90/−90/+90/−90/+90: obraz w środku, „nad głową”.

Ruch punktów **słychać od razu** i można go automatyzować. Wtyczka przesuwa kąt najwyżej o 20°
na blok przetwarzania (ok. 43 ms), więc nawet szybki ruch jest płynny: chwilowy spadek
poziomu wynosi najwyżej 0,13 dB.

### Część 3 — Low ITD (przesunięcie basu)

Przesuwa niski zakres (poniżej zwrotnicy, domyślnie 1000 Hz) w czasie albo w fazie między
kanałami. Ujemne wartości — obraz w lewo, dodatnie — w prawo. Zakres ±0,7 ms (naturalna
różnica czasu między uszami).

| Kontrolka | Co robi |
|---|---|
| **Low ITD On** | Włącza część. |
| **Shift (ms)** | Przesunięcie, −0,7 … +0,7 ms, krok 0,01. |
| **Crossover (Hz)** | Górna granica przesuwanego basu, 200–1500 Hz. |
| **Mode** | **Time** albo **Phase** (opis niżej). |

- **Phase** — przesunięcie fazy Side, mono **zostaje oryginałem**. Bezpieczny wybór.
- **Time** — prawdziwe opóźnienie niskiego pasma po jednej stronie (jak łańcuch z Time
  Adjustment Delay). Brzmi naturalnie, ale **w mono powstaje filtr grzebieniowy** w basie:

> **Uwaga:** przy 0,7 ms dziura w mono wypada na **714 Hz**, a przy 500 Hz bas jest cichszy
> w mono o **6,9 dB**. Przy 0,5 ms: −3 dB przy 500 Hz. Okno pokazuje to na bieżąco.
> Gdy mono ma znaczenie — używaj trybu Phase.

---

## 4. Wskaźniki

| Wskaźnik | Znaczenie |
|---|---|
| **S/M** | Poziom Side względem Mid (dB). −15 dB = domyślna szerokość. |
| **Stereo vs mono** | O ile stereo jest głośniejsze niż mono (dB). |
| **Correlation** | Korelacja L/R: 1 = mono, 0 = zupełnie szeroko. |
| **MONO = ORIGINAL** | Świeci, gdy suma mono jest dokładnie oryginałem (zawsze, poza Low ITD w trybie Time). |

---

## 5. Szybki start dla sprężyny mono

1. Width On, Level −2,5 bita, Delay 15 ms — to już działa.
2. Jeśli bas ucieka w bok: Side HP 150 albo 300 Hz.
3. Dla bardziej „otwartego” obrazu: Panorama On, preset **±90 Air** albo **ChatGPT map**,
   poziom −2,5 bita; obie części sumują się.
4. Bas w jedną stronę: Low ITD, tryb **Phase**, np. −0,5 ms (lewo).
5. Sprawdź mono (np. przyciskiem mono na masterze): ma brzmieć jak oryginał.

Do zwężania materiału, który już jest stereo, służy Freqphaser — RCBitSide tylko poszerza.
