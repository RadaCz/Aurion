# Aurion Runbook (Windows-first)

This repository contains many historical runners.

## Canonical entrypoint

On Windows, **RUN.cmd** is the single supported entrypoint.

Quickstart:

```bat
RUN.cmd vs1
RUN.cmd smoke_vs1
RUN.cmd smoke_all
```

All other `RUN_*.cmd` scripts remain available as wrappers, but new workflows
should call `RUN.cmd`.

The recommended *current* entrypoints are:

## Vertical Slice (VS1)

### Run (ticker + bot + miniapp)

```bat
RUN.cmd vs1
```

Optional:

```bat
RUN.cmd vs1 <workdir> <every_sec>
```

### Smoke (deterministic demo loop)

```bat
RUN.cmd smoke_vs1
```

Optional:

```bat
RUN.cmd smoke_vs1 <workdir>
```

### Smoke all (VS1 + VERIFY_GAME + VERIFY_STUDIO)

```bat
RUN.cmd smoke_all
```

## Core entrypoints

### Game stack (ticker + bot + miniapp)

```bat
RUN.cmd game_stack [workdir] [every_sec]
```

### Game API only

```bat
RUN.cmd game_api [workdir]
```

### Studio

```bat
RUN.cmd studio [workdir]
RUN.cmd verify_studio [workdir]
```

### Verify game

```bat
RUN.cmd verify_game [workdir]
```

## Notes

- Workdirs live outside the repo by design. If you do not pass one, scripts
  default to a safe folder under `AURION_DATA_DIR` or `%LOCALAPPDATA%`.
- Vertical Slice gating is an ops-layer feature. It changes UI/API exposure
  without changing truth semantics.
