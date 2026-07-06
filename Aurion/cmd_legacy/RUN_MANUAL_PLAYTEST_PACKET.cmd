@echo off
setlocal
cd /d "%~dp0"
python -m tools.manual_playtest_packet_v1 --report-dir reports\manual_playtest_packet
endlocal
