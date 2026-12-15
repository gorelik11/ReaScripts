# RCBitSide V1.0 — instrukcja obsługi

RCBitSide to wtyczka JSFX do REAPER-a, która robi stereo z **jednej ścieżki mono** — np. ze
sprężynowego pogłosu nagranego jednym kablem. Zasada jest jedna: **Mid zostaje oryginałem**.
Wtyczka niczego nie zmienia w tym, co słychać w mono — dodaje tylko sygnał **Side** (różnicę
między lewym a prawym kanałem). Dzięki temu po zsumowaniu do mono (telefon, radio,
nagłośnienie) dostajesz dokładnie to, co nagrałeś, bez filtra grzebieniowego i bez zmiany
barwy.

Dwa wyjątki są wyraźnie opisane niżej: **Low ITD w trybie Time** i **jednostronny Shelf**
(Mirror Off). Oba nieznacznie zmieniają sumę mono, a wtyczka to sygnalizuje.

Autor: Dima Gorelik, 2026. Licencja GPL v3.

---

## 1. Instalacja

1. Skopiuj pliki `RCBitSide V1.0` i `RCBitSide V1.0.rpl` (presety) do folderu efektów
   REAPER-a: `Options → Show REAPER resource path…` → folder `Effects` (dowolny podfolder).
2. W przeglądarce FX kliknij prawym przyciskiem i wybierz **Rescan**.
3. Dodaj efekt **JS: RCBitSide V1.0** na ścieżkę z nagraniem mono.

Wtyczka ma 2 wejścia i 2 wyjścia. Na ścieżce mono REAPER podaje ten sam sygnał na oba
wejścia — tak ma być.

Cały interfejs to okno wtyczki. Standardowy panel suwaków REAPER-a jest ukryty; wszystkie
parametry są jednak dostępne do automatyki (obwiednie) i na liście parametrów FX.

---

## 2. Jak to działa

### Poziomy w bitach

Jak w całej rodzinie RCBit (np. RCBitRangeGain), poziomy ustawia się w **bitach**:
wzmocnienie = 2^bity, krok 0,05 bita.

- −1 bit = połowa amplitudy (−6 dB),
- −2,5 bita ≈ −15 dB (wartość domyślna),
- **0 bitów = Side tak głośny jak oryginał.** To skrajność: korelacja między lewym a prawym
  kanałem spada do 0 (szerzej się nie da).

**Width Level** i **Panorama Level** to kontrolki tego samego rodzaju: każda mówi, ile Side
dodaje jej część. Gdy włączonych jest kilka części, ich Side się **sumują**.

### Wzór

Wyjście jest liczone tak:

- **L** = wejście L + S
- **R** = wejście R − S

więc (L + R) / 2 to zawsze oryginał. Cała praca dzieje się w S. Jeśli na wejściu jest już
stereo, jego własny Side przechodzi bez zmian, a S jest do niego dodawane.

Stereo jest trochę głośniejsze od mono o 10·log10(1 + S²/M²). Przy domyślnych −2,5 bita to
tylko **+0,13 dB** — dlatego szerokość jest „skuteczna, a nie głośna”.

### Opóźnienie

Wtyczka ma stałe opóźnienie (około 107 ms przy 48 kHz i 96 kHz — 2,5 bloku FFT; około 116 ms
przy 44,1 kHz), które REAPER kompensuje sam (PDC). Opóźnienie nie zmienia się przy włączaniu
i wyłączaniu części. Wtyczka jest przeznaczona do produkcji i miksu, nie do grania na żywo
przez monitor.

### Procesor

Obciążenie jest bardzo małe: ok. 0,2 % na instancję w Performance Meter REAPER-a, gdy części
są wyłączone lub neutralne. Każda część zużywa procesor tylko wtedy, gdy jest włączona.

---

## 3. Cztery części

Każda część ma własny przełącznik (checkbox w nagłówku sekcji). Wyłączona część nie zużywa
procesora. Wszystkie przełączenia są płynne (5 ms), bez trzasków.

### Część 1 — Width (szerokość)

S = dokładna, opóźniona kopia oryginału. To klasyczna pseudostereofonia (efekt Haasa
z odwróconą polaryzacją po jednej stronie) — ale tylko w Side, więc mono się nie zmienia.

| Kontrolka | Co robi |
|---|---|
| **Width On** | Włącza część. |
| **Level (bit)** | Poziom Side, od −12 do 0 bitów, krok 0,05. Domyślnie −2,5. |
| **Delay (ms)** | Opóźnienie kopii, 1–40 ms, krok 0,5. Domyślnie **15 ms** (wybrane na odsłuchu). Powyżej 192 kHz maksimum to ok. 32 ms. |
| **Polarity** | + albo −: zamienia strony obrazu. |
| **Taps** | **1** — jedna opóźniona kopia (w każdym kanale regularny filtr grzebieniowy). **2** — druga kopia na Delay × 1,58 (np. 15 → 23,8 ms), mieszane 0,6 / 0,4 przy tej samej głośności: grzebień staje się nieregularny i mniej „tonalny”, poszerzenie gładsze (pomysł z NULL Spread). Mono zostaje dokładne. |
| **Side HP** | Filtr górnoprzepustowy (wycina dół) tylko na Side: Off, 150, 300, 500 Hz. Zabiera bas z Side, czyli „przywraca środek” — bas zostaje w mono, a szerokość jest od środka pasma w górę. |
| **HP Type** | **Causal** — klasyczny filtr Linkwitz-Riley 24 dB/okt; **Linear** — filtr liniowofazowy (bez przesunięcia fazy), bardzo stromy. |

Na sprężynie opóźniona kopia może lekko przechylić bas w jedną stronę (sprężyna rezonuje).
Jeśli bas „ucieka” w bok, włącz Side HP 150 albo 300 Hz.

### Część 2 — Panorama (psychoakustyczna mapa fazowa)

S = Mid przesunięty w fazie, z innym kątem w każdym zakresie częstotliwości. Kąt decyduje,
gdzie słychać dany zakres.

**Dwa składniki.** W każdej częstotliwości kąt na łuku miesza dwie rzeczy:

- **„przestrzeń”** — w pobliżu **±90°**: Side dociera do obu uszu jednakowo. Słychać
  szerokość, powietrze, dźwięk „nad głową”, ale bez przechyłu w żadną stronę;
- **„panoramę”** — w pobliżu **0° (w lewo)** albo **180° (w prawo)**: jedno ucho robi się
  głośniejsze, drugie cichsze. To prawdziwy, mierzalny przechył — jak gałka panoramy, osobno
  dla każdej częstotliwości.

Kąty pośrednie mieszają oba składniki (np. 45° = trochę przestrzeni i trochę przechyłu
w lewo).

Pięć punktów P1–P5 (częstotliwość + kąt). W trybie **Zones** każdy punkt trzyma swój kąt od
swojej częstotliwości do następnego punktu (przejścia są gładkie). W trybie **Smooth** kąt
płynnie przechodzi przez punkty.

| Kontrolka | Co robi |
|---|---|
| **Panorama On** | Włącza część. |
| **Level (bit)** | Poziom Side tej części, od −12 do 0 bitów, krok 0,05. Domyślnie −2,5. Skaluje oba składniki (całą szerokość). |
| **Curve** | Zones albo Smooth. |
| **Center (%)** | Zmniejsza tylko składnik **„panorama”**, równo we wszystkich częstotliwościach (0–100 %, domyślnie 100). **100 %** = tak, jak mówi mapa; **0 %** = żadnego przechyłu, tylko przestrzeń (wskaźnik BALANCE pokazuje 0). Uwaga: punkty w pobliżu 0°/180° to prawie czysta „panorama”, więc przy 0 % zostaje tam mało szerokości. Mono i procesor się nie zmieniają. |
| **Max tilt (dB)** | **Ogranicznik składnika „panorama”** w każdej częstotliwości, 0–12 dB (0 = Off). Działa tylko tam, gdzie różnica głośności L/R przekroczyłaby X dB, i sprowadza ją dokładnie do X. Tam, gdzie przechył i tak jest mniejszy, nic nie zmienia — szerokość zostaje maksymalna. |
| **Low cut** | Off / 150 / 300 / 500 Hz. Usuwa Side Panoramy poniżej tej częstotliwości (łagodne 24 dB/okt, −6 dB na częstotliwości, bez przesunięć fazy) — bas zostaje w mono, bez przechyłu i bez fazowego „rozmycia”. Nie zużywa procesora. Width ma własny Side HP. |
| **Compensation** | Jeden checkbox, który wyłącza razem Center i Max tilt — do porównania A/B. Off = jakby Center 100 % i Max tilt Off, ale ustawione wartości zostają. Przełączenie jest płynne. Domyślnie On. |
| **P1…P5 Freq / Angle** | Punkty mapy (częstotliwość 20–20000 Hz, kąt −180…+180°). |

**Po co Center i Max tilt.** Przy skrajnym Level (0 bitów) i Center 100 % w 0° albo 180°
jeden kanał dostaje **+6 dB**, a drugi **znika całkowicie** — po jednej stronie może to
wyglądać jak półka w górze pasma albo wręcz filtr dolnoprzepustowy. To nie błąd, tylko
fizyka: Side jest tak głośny jak oryginał i z jednej strony się dodaje, a z drugiej odejmuje.
Center i Max tilt to naprawiają. Przy ±90° i 0 bitów oba kanały dostają po prostu po +3 dB,
bez przechyłu. Przy −2,5 bita przechył to najwyżej **+1,4 / −1,7 dB**.

(Dla dociekliwych: w każdym paśmie L = 1 + g·(c·cos φ + j·sin φ), R = 1 − g·(…), gdzie
g = 2^Level, c = Center. Składnik sin φ to „przestrzeń”, c·cos φ to „panorama”.)

**W oknie:**

- przeciągnij punkt po łuku nad głową — zmienia się jego **kąt**;
- kółko myszy nad punktem — zmienia się jego **częstotliwość** (Shift + kółko: kąt co 1°);
- na liście **Points** każdą wartość można przeciągać myszą albo zmieniać kółkiem;
- przyciski **φ(f) | L/R** przełączają wykres: **φ(f)** pokazuje kąt w funkcji
  częstotliwości; **L/R** — poziom każdego kanału w funkcji częstotliwości względem
  oryginału, czyli gdzie obraz naprawdę się przechyla. Gdy Max tilt jest włączony, dozwolone
  pasmo (|L − R| ≤ X dB) jest zaznaczone cieniowaną wstęgą.

Presety (menu **Presets ▾** u góry okna; zmieniają tylko mapę Panoramy — punkty i krzywą).
Częstotliwości zawsze 20/400/2000/6000/11000 Hz. Kąty na łuku (0° = lewo, 90° = środek/przestrzeń,
180° = prawo). W pozycjach bocznych bas zostaje blisko 90° (bez przechyłu), a przechył rośnie ku
górze — tak działa cień głowy: głowa zasłania wysokie częstotliwości, nie niskie.

| Preset | Krzywa | Kąty | Gdzie słychać |
|---|---|---|---|
| **Front** | Smooth | 90/80/100/85/95 | szeroki środek fantomowy, z przodu |
| **Overhead (±90 Air)** | Zones | +90/−90/+90/−90/+90 | w środku, „nad głową”, powietrze |
| **Left 45°** | Smooth | 90/75/55/40/35 | z przodu po lewej |
| **Right 45°** | Smooth | 90/105/125/140/145 | z przodu po prawej |
| **Left ear** | Smooth | 80/55/25/10/5 | mocno w lewo, przy samym uchu |
| **Right ear** | Smooth | 100/125/155/170/175 | mocno w prawo, przy samym uchu |
| **Stage spread** | Zones | 90/60/120/40/140 | pasma rozłożone na scenie |
| **ChatGPT map** | Zones | 25/60/120/160/180 | dół w lewo, góra w prawo (domyślna) |

Przy domyślnym Level (−2,5 bita) rzeczywista różnica L/R w pozycjach bocznych jest niewielka — od
+0,3 dB przy 100 Hz do +2,5 dB (45°) albo +3 dB (przy uchu) przy 12 kHz; resztę robi faza.

Ruch punktów **słychać od razu** i można go automatyzować. Wtyczka zmienia fazę w każdym
paśmie najwyżej o 20° na blok przetwarzania (ok. 43 ms), więc każdy ruch — kąt, częstotliwość
(także przez sąsiedni punkt), Zones↔Smooth, Center — jest płynny: chwilowy spadek poziomu
wynosi najwyżej 0,13 dB. Duża zmiana (np. zmiana presetu) trwa do ok. 0,4 s.

### Część 3 — Low ITD (przesunięcie basu)

ITD to międzyuszna różnica czasu — maleńkie opóźnienie między uszami, po którym mózg poznaje,
skąd dochodzi niski dźwięk. Ta część przesuwa niski zakres (poniżej zwrotnicy, domyślnie
1000 Hz) w czasie albo w fazie między kanałami. Wartości ujemne — obraz w lewo, dodatnie —
w prawo. Zakres ±0,7 ms (naturalna różnica czasu między uszami).

| Kontrolka | Co robi |
|---|---|
| **Low ITD On** | Włącza część. |
| **Shift (ms)** | Przesunięcie, −0,7 … +0,7 ms, krok 0,01. W trybie **Phase** okno pokazuje wynikową różnicę faz między kanałami (**IPD**, w stopniach, przy 500 Hz), np. 0,37 ms ≈ 67°. |
| **Crossover (Hz)** | Górna granica przesuwanego basu, 200–1500 Hz. |
| **Mode** | **Time** albo **Phase** (opis niżej). |

- **Phase** — przesunięcie fazy w Side, mono **zostaje oryginałem**. Bezpieczny wybór.
- **Time** — prawdziwe opóźnienie niskiego pasma po jednej stronie (jak łańcuch z Time
  Adjustment Delay). Brzmi naturalnie, ale **w mono powstaje filtr grzebieniowy** w basie:

> **Uwaga:** przy 0,7 ms dziura w mono wypada na **714 Hz**, a przy 500 Hz bas jest cichszy
> w mono o **6,9 dB**. Przy 0,5 ms: −3 dB przy 500 Hz. Okno pokazuje to na bieżąco.
> Gdy mono ma znaczenie — używaj trybu Phase.

### Część 4 — Shelf (cień głowy, „powietrze”)

Statyczny filtr półkowy wysokich tonów (ten sam co w RCBitNova: TPT-SVF), w wersji
bezpiecznej dla mono. „Cień głowy”: ucho dalsze od źródła słyszy mniej góry, bo zasłania je
głowa — to dla słuchu silna wskazówka kierunku.

| Kontrolka | Co robi |
|---|---|
| **Shelf On** | Włącza część (płynnie, 5 ms). Wyłączona nie liczy się wcale. |
| **Placement** | **Side** — półka na całym Side (ciemniejsza albo jaśniejsza szerokość). **Left / Right** — kanał, który dostaje półkę. |
| **Mirror** | Tylko dla Left/Right. **On** (domyślnie): drugie ucho dostaje lustro (2 − wzmocnienie), suma L + R zostaje dokładnie oryginałem. **Off**: drugi kanał zostaje nietknięty — delikatne ścięcie góry tylko po jednej stronie; mono zmienia się nieznacznie, lampka MONO = ORIGINAL gaśnie. |
| **Freq (Hz)** | Częstotliwość półki, 500–16000 Hz, domyślnie 3000 (cień głowy: 1,5–4 kHz). |
| **Q** | 0,1–2, domyślnie 0,707 (bez garbu). |
| **Macro / Micro / Bit Ratio** | Wzmocnienie jak w RCBitNova: wzmocnienie = 2^((Macro + Micro/100) × Ratio). Macro −4…+4 bity, Micro −100…+100 % bita, Bit Ratio 0–3. Ujemne = w dół. |

Przykład: Right, Mirror On, −0,5 bita przy 3 kHz → prawe ucho ciemniejsze o 3 dB, lewe
jaśniejsze o ok. 2,3 dB — obraz przesuwa się w lewo, a mono się nie zmienia. Wzmocnienie
+1 bit z Mirror On oznacza, że dalsze ucho traci górę całkowicie.

Wskazówka dla cienia głowy: Left albo Right, 1,5–4 kHz, −0,5 bita.

---

## 4. Wskaźniki

| Wskaźnik | Znaczenie |
|---|---|
| **BALANCE** | Który kanał jest głośniejszy, ±3 dB (w lewo = L głośniejszy). Pokazuje rzeczywisty przechył obrazu. |
| **CORRELATION** | Korelacja L/R, −1 … +1: 1 = mono, 0 = zupełnie szeroko, poniżej 0 — uwaga na fazę. |
| **Side / Mid** | Poziom Side względem Mid (dB). −15 dB = domyślna szerokość. |
| **Stereo vs mono** | O ile stereo jest głośniejsze niż mono (dB). |
| **MONO = ORIGINAL** | Świeci, gdy suma mono jest dokładnie oryginałem (zawsze, poza Low ITD w trybie Time i jednostronnym Shelfem z Mirror Off). |
| **MONO** (przycisk) | Odsłuch sumy (L+R)/2 na obu wyjściach — test zgodności z mono bez wychodzenia z wtyczki. Wskaźniki nadal mierzą stereo. |

---

## 5. Szybki start dla sprężyny mono

1. Width On, Level −2,5 bita, Delay 15 ms — to już działa.
2. Jeśli bas ucieka w bok: Side HP 150 albo 300 Hz (Width) i Low cut (Panorama).
3. Dla bardziej „otwartego” obrazu: Panorama On, preset z **Presets ▾** (np. **Front** albo **Overhead**),
   poziom −2,5 bita; obie części się sumują.
4. Bas w jedną stronę: Low ITD, tryb **Phase**, np. −0,5 ms (lewo).
5. Jeśli obraz realnie ucieka w bok (BALANCE ≠ 0): zmniejsz **Center** albo ustaw
   **Max tilt** w Panoramie.
6. Cień głowy: Shelf, Left albo Right, ok. 3 kHz, −0,5 bita (Mirror Off = tylko delikatne
   ścięcie po jednej stronie).
7. Sprawdź mono przyciskiem **MONO** we wtyczce: ma brzmieć jak oryginał.

---

## 6. Gdy coś jest nie tak

| Objaw | Co zrobić |
|---|---|
| **Korelacja bliska 0**, dźwięk „pusty” albo „poza głową” | Za wysoki Level. Wróć do −2,5 bita (albo niżej); pamiętaj, że Width i Panorama się sumują. |
| **Obraz przechyla się** w bok (BALANCE ≠ 0) | Panorama: zmniejsz **Center** albo ustaw **Max tilt** (np. 1–2 dB). Porównaj z Compensation On/Off. |
| **Jeden kanał wygląda jak półka / filtr dolnoprzepustowy** na wykresie L/R | Skrajny Level z punktami w pobliżu 0°/180°. Użyj Center albo Max tilt, albo zmniejsz Level. |
| **Bas się przechyla** | Width: Side HP 150 albo 300 Hz. Panorama: **Low cut** 150 albo 300 Hz. Low ITD: mniejszy Shift. |
| **Czy w mono wszystko gra?** | Naciśnij **MONO**. Jeśli lampka MONO = ORIGINAL nie świeci, przyczyną jest Low ITD w trybie Time albo Shelf z Mirror Off — okno pisze, która. |

RCBitSide tylko poszerza. Do zwężania materiału, który już jest stereo, służy Freqphaser.
