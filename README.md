# custom_components
liveboxplaytv


draft - przeróbka francuskiej wersji Livebox do polskiego Orange (na razie poprawiona lista kanałów i usunięty nie działający EPG)

w host wstawic własny adres IP<br/>

  - platform: orange<br/>
    host: 192.168.1.10<br/>
    port: 8080<br/>
    name: tuner Orange

## Podziękowania

- [@pschmitt](https://github.com/pschmitt), autor biblioteki `python-liveboxplaytv`, na której oparta jest ta integracja.
- Autorzy `pyteleloisirs`, po którym ten projekt zachowuje konwencję nazw w scraperze EPG.
- [@GregKolod](https://github.com/GregKolod), autor adaptacji pod polskie Orange i modernizacji kodu.
