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

## 3. Cztery części

Każda część ma własny przełącznik (checkbox w nagłówku sekcji). Wyłączona część nie zużywa
procesora. Wszystkie przełączenia są płynne (5 ms), bez trzasków.

### Część 1 — Width (szerokość)

S = dokładna, opóźniona kopia oryginału. To klasyczna pseudo-stereofonia (efekt Haasa
z odwróconą fazą po jednej stronie) — ale tylko w Side, więc mono się nie zmienia.

| Kontrolka | Co robi |
|---|---|
| **Width On** | Włącza część. |
| **Level (bit)** | Poziom Side, od −12 do 0 bitów, krok 0,05. Domyślnie −2,5. |
| **Delay (ms)** | Opóźnienie kopii, 1–40 ms, krok 0,5. Domyślnie **15 ms** (wybrane na odsłuchu). Powyżej 192 kHz maksimum to ok. 32 ms. |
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
| **Center (%)** | Ile zostawić „synfazowej” części Side (0–100 %, domyślnie 100). To ona naprawdę przechyla obraz w lewo lub w prawo — jeden kanał robi się fizycznie głośniejszy. Przy **0 %** obraz jest obiektywnie na środku (wskaźnik BALANCE pokazuje 0), a zostaje tylko różnica faz: przestrzeń „nad głową”. Mono się nie zmienia, procesor też nie. |
| **Max tilt (dB)** | Ogranicznik przechyłu: w każdym paśmie zmniejsza część synfazową dokładnie tyle, żeby różnica głośności L/R nie przekraczała zadanej wartości (0 = Off). Tam, gdzie przechył i tak jest mniejszy, nic nie zmienia — szerokość zostaje maksymalna. |
| **Compensation** | Wspólny przełącznik Center + Max tilt do porównania A/B. Off = jakby Center 100 % i Max tilt Off, ale ustawione wartości zostają. Przełączenie jest płynne. Domyślnie On. |
| **P1…P5 Freq / Angle** | Punkty mapy. W oknie: przeciągnij punkt po łuku nad głową (kąt), kółko myszy nad punktem zmienia częstotliwość. |

Jak działają Level, Center i Max tilt. Każdy kanał to Mid ± Side, więc w każdym paśmie
L = 1 + g·(c·cos φ + j·sin φ), R = 1 − g·(…), gdzie g = 2^Level, c = Center:

- **część kwadraturowa** (sin φ) dodaje się do obu kanałów jednakowo: oba trochę głośniejsze
  (przy ±90° i Level 0 bitów: +3 dB w każdym), obraz szeroki, „nad głową”, bez przechyłu;
- **część synfazowa** (c·cos φ) dodaje się do jednego kanału, a odejmuje od drugiego: to ona
  przechyla obraz. Przy 0°/180° i Level 0 bitów jeden kanał dostaje +6 dB, a drugi znika
  całkowicie — dlatego przy ekstremalnym Level widać półkę albo wręcz filtr dolnoprzepustowy
  po jednej stronie. Przy Level −2,5 bita przechył to najwyżej +1,4 / −1,7 dB.

**Level** skaluje obie części (całą szerokość), **Center** tylko część synfazową, równo we
wszystkich pasmach, a **Max tilt** tylko tam, gdzie przechył przekracza limit.

Presety:

- **ChatGPT map** — 20/400/2000/6000/11000 Hz, kąty 25/60/120/160/180 (domyślny).
- **±90 Air** — te same częstotliwości, kąty +90/−90/+90/−90/+90: obraz w środku, „nad głową”.

Ruch punktów **słychać od razu** i można go automatyzować. Wtyczka zmienia fazę w każdym
paśmie najwyżej o 20° na blok przetwarzania (ok. 43 ms), więc każdy ruch — kąt, częstotliwość
(także przez sąsiedni punkt), Zones↔Smooth, Center — jest płynny: chwilowy spadek poziomu
wynosi najwyżej 0,13 dB. Duża zmiana (np. zmiana presetu) trwa do ok. 0,4 s.

### Część 3 — Low ITD (przesunięcie basu)

Przesuwa niski zakres (poniżej zwrotnicy, domyślnie 1000 Hz) w czasie albo w fazie między
kanałami. Ujemne wartości — obraz w lewo, dodatnie — w prawo. Zakres ±0,7 ms (naturalna
różnica czasu między uszami).

| Kontrolka | Co robi |
|---|---|
| **Low ITD On** | Włącza część. |
| **Shift (ms)** | Przesunięcie, −0,7 … +0,7 ms, krok 0,01. W trybie **Phase** okno pokazuje wynikową różnicę faz między kanałami (**IPD**, w stopniach), np. 0,37 ms ≈ 67°. |
| **Crossover (Hz)** | Górna granica przesuwanego basu, 200–1500 Hz. |
| **Mode** | **Time** albo **Phase** (opis niżej). |

- **Phase** — przesunięcie fazy Side, mono **zostaje oryginałem**. Bezpieczny wybór.
- **Time** — prawdziwe opóźnienie niskiego pasma po jednej stronie (jak łańcuch z Time
  Adjustment Delay). Brzmi naturalnie, ale **w mono powstaje filtr grzebieniowy** w basie:

> **Uwaga:** przy 0,7 ms dziura w mono wypada na **714 Hz**, a przy 500 Hz bas jest cichszy
> w mono o **6,9 dB**. Przy 0,5 ms: −3 dB przy 500 Hz. Okno pokazuje to na bieżąco.
> Gdy mono ma znaczenie — używaj trybu Phase.

### Część 4 — Shelf (cień głowy, „powietrze”)

Statyczny filtr półkowy wysokich tonów (ten sam co w RCBitNova: TPT-SVF), tylko w wersji
bezpiecznej dla mono.

| Kontrolka | Co robi |
|---|---|
| **Shelf On** | Włącza część (płynnie, 5 ms). Wyłączona nie liczy się wcale. |
| **Placement** | **Side** — półka na całym Side (np. ciemniejsza albo jaśniejsza szerokość). **Left / Right** — kanał, który dostaje półkę. |
| **Mirror** | Tylko dla Left/Right. **On** (domyślnie): drugi kanał dostaje lustro (2 − wzmocnienie), suma L+R zostaje dokładnie oryginałem. **Off**: drugi kanał zostaje nietknięty — delikatne ścięcie góry po jednej stronie; mono zmienia się nieznacznie, lampka MONO = ORIGINAL gaśnie. |
| **Freq (Hz)** | Częstotliwość półki, 500–16000 Hz (cień głowy: 1,5–4 kHz). |
| **Q** | 0,1–2, domyślnie 0,707 (bez garbu). |
| **Macro / Micro / Bit Ratio** | Wzmocnienie jak w RCBitNova: 2^((Macro + Micro/100) × Ratio) bitów. Ujemne = w dół. |

Przykład: Right, Mirror On, −0,5 bita przy 3 kHz → prawe ucho ciemniejsze o 3 dB, lewe jaśniejsze
o ok. 2,3 dB — obraz przesuwa się w lewo, a mono się nie zmienia. Wzmocnienie +1 bit z Mirror On
oznacza, że dalsze ucho traci górę całkowicie.

---

## 4. Wskaźniki

| Wskaźnik | Znaczenie |
|---|---|
| **BALANCE** | Który kanał jest głośniejszy, ±3 dB (w lewo = L głośniejszy). Pokazuje rzeczywisty przechył obrazu. |
| **CORRELATION** | Korelacja L/R, −1 … +1: 1 = mono, 0 = zupełnie szeroko, poniżej 0 — uwaga na fazę. |
| **S/M** | Poziom Side względem Mid (dB). −15 dB = domyślna szerokość. |
| **Stereo vs mono** | O ile stereo jest głośniejsze niż mono (dB). |
| **MONO = ORIGINAL** | Świeci, gdy suma mono jest dokładnie oryginałem (zawsze, poza Low ITD w trybie Time). |
| **MONO** (przycisk) | Odsłuch sumy (L+R)/2 na obu wyjściach — test zgodności z mono bez wychodzenia z wtyczki. Wskaźniki nadal mierzą stereo. |

---

## 5. Szybki start dla sprężyny mono

1. Width On, Level −2,5 bita, Delay 15 ms — to już działa.
2. Jeśli bas ucieka w bok: Side HP 150 albo 300 Hz.
3. Dla bardziej „otwartego” obrazu: Panorama On, preset **±90 Air** albo **ChatGPT map**,
   poziom −2,5 bita; obie części sumują się.
4. Bas w jedną stronę: Low ITD, tryb **Phase**, np. −0,5 ms (lewo).
5. Jeśli obraz realnie ucieka w bok (BALANCE ≠ 0): zmniejsz **Center** w Panoramie.
6. Cień głowy: Shelf, Left albo Right, ok. 3 kHz, −0,5 bita (Mirror Off = tylko delikatne ścięcie po jednej stronie).
7. Sprawdź mono przyciskiem **MONO** we wtyczce: ma brzmieć jak oryginał.

Do zwężania materiału, który już jest stereo, służy Freqphaser — RCBitSide tylko poszerza.
