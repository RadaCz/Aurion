# 10 lidí playtest protokol (v1)

## Cíl

- Rozdat **Aurion_PUBLIC_DEMO.zip** 10 lidem.
- Každý odehraje **Start (guest)** nebo **Auto 60s**.
- Každý pošle zpět **SUPPORT BUNDLE** zip.

## Co poslat testerům

1) Aurion_PUBLIC_DEMO.zip
2) README_QUICKSTART.txt

## Co musí tester udělat

1) Rozbalit zip.
2) Spustit RUN_BETA.cmd.
3) Kliknout **Auto 60s** (nebo **Start (guest)** a udělat 1 fight).
4) Kliknout **SUPPORT BUNDLE** a poslat vzniklý zip.

## Co ty děláš s výsledky

- Z každého support bundle vytáhnout:
  - `ops/postmortem.json`
  - `ops/funnel_metrics.json`
- Sepsat top 3 problémy podle:
  - kde se funnel zastaví
  - battle winrate/loot extrémy
  - reject histogram
