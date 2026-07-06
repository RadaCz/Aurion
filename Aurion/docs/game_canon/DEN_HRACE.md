# NOTE: This file is legacy. The authoritative MVP scope is in `docs/MVP.md`.

# Den hráče (MVP)

## Ráno
- Přijdu do hry (Telegram / mini-app)
- Vidím:
  - aktuální tick (den)
  - stav vesnice (zdroje, fronty)
  - upozornění (dokončené stavby / trénink / reporty)

## Během dne
- Můžu udělat omezený počet rozhodnutí:
  - zadat stavbu (pokud nemám plnou frontu)
  - zadat trénink jednotek
  - poslat útok (pokud mám jednotky)
- Každé rozhodnutí je příkaz (command), ne okamžitá akce

## Večer / Tick
- Proběhne tick světa
- Stane se:
  - přičtení zdrojů
  - posun front
  - vyhodnocení eventů (boj, dokončení)
- Vzniknou reporty

## Návrat
- Vyplatí se přijít znovu po ticku
- Hra je rytmická, ne realtime