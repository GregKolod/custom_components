# custom_components

Niestandardowe integracje Home Assistant.

## orange – Orange Livebox Play TV (Polska)

Integracja `media_player` do sterowania dekoderem Orange TV w Polsce przez lokalne API (port 8080). Powstała jako przeróbka francuskiej wersji Livebox Play TV.

### Funkcje

- Włączanie i wyłączanie dekodera, głośność (+/-), wyciszenie, play/pauza.
- Zmiana kanału z listy źródeł oraz kanał następny/poprzedni.
- Logo bieżącego kanału z serwisu Orange.
- Program telewizyjny (EPG) pobierany z programtv.onet.pl: tytuł audycji, czas trwania, krótki i pełny opis oraz obraz programu.

### Wymagania

- Home Assistant z Pythonem 3.11 lub nowszym.
- Dekoder Orange TV dostępny w sieci lokalnej (domyślnie port 8080).
- Zależności `fuzzywuzzy` i `beautifulsoup4` instalują się automatycznie z `manifest.json`.

### Instalacja

1. Skopiuj katalog `orange` do `config/custom_components/orange` w swojej instalacji Home Assistant.
2. Dodaj konfigurację do `configuration.yaml`.
3. Zrestartuj Home Assistant.

### Konfiguracja

```yaml
media_player:
  - platform: orange
    host: 192.168.1.10
    port: 8080
    name: tuner Orange
```

- `host` (wymagane) – adres IP dekodera.
- `port` (opcjonalne, domyślnie `8080`).
- `name` (opcjonalne, domyślnie `Orange TV`).

### Znane ograniczenia

- EPG korzysta ze scrapingu programtv.onet.pl, więc zmiana układu tej strony może go zepsuć.
- Zmiany z wersji 0.1.0 nie były jeszcze testowane na działającej instancji Home Assistant z dekoderem.

## Podziękowania

- [@pschmitt](https://github.com/pschmitt), autor biblioteki `python-liveboxplaytv`, na której oparta jest ta integracja.
- Autorzy `pyteleloisirs`, po którym ten projekt zachowuje konwencję nazw w scraperze EPG.
- [@GregKolod](https://github.com/GregKolod), autor adaptacji pod polskie Orange i modernizacji kodu.
