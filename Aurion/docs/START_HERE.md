# Start here

## Čtyři příkazy — to stačí

```powershell
AURION play      # hra (99 % času) → http://127.0.0.1:8080/play.html
AURION stop      # když visí 502 — uvolní porty
AURION verify    # rychlá kontrola (~4 min)
AURION rc        # před merge (~5 min)
```

První spuštění: **`SETUP_FIRST_TIME.cmd`**

Double-click **`AURION.cmd`** → menu, volba **1 = PLAY**.

## Stub = dočasná náhrada

**Stub** režim znamená, že hra zobrazí zjednodušenou verzi UI (uloženou v session `localStorage`), dokud neběží plný stack. Po `AURION play` a načtení `[PLAY] Stack ready` jdeš na plnou verzi.

## Kam dál

| Dokument | Proč |
|----------|------|
| [operations/WINDOWS.md](operations/WINDOWS.md) | Windows příkazy + troubleshooting 502 |
| [README.md](../README.md) | Index dokumentace |
| [STATUS.md](STATUS.md) | Co funguje dnes |
| [product/CURRENT_SCOPE.md](product/CURRENT_SCOPE.md) | MVP vs odložené |
