# Aurion on Windows PowerShell (Quickstart)

## 1) Run .cmd from current directory

PowerShell does not run scripts from the current directory unless you prefix `.\`.

Use:

```powershell
.\VERIFY.cmd nightly
.\RUN_OPEN_BETA.cmd
```

## 2) Do NOT run .cmd via python

This is wrong (Python will try to parse a batch file):

```powershell
python .\VERIFY.cmd nightly
```

Use one of these instead:

```powershell
.\VERIFY.cmd nightly
python .\verify.py nightly
```

## 3) Sharded tests

```powershell
.\VERIFY.cmd tests --shard-size 16 --shard-from 1 --shard-to 3

# Equivalent (direct python):
python .\verify.py tests --shard-size 16 --shard-from 1 --shard-to 3
```
