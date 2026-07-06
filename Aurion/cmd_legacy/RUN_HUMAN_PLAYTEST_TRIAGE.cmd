@echo off
setlocal
set ANSWERS=%~1
if "%ANSWERS%"=="" set ANSWERS=reports\manual_playtest_packet\manual_playtest_answers_template.json
python -m tools.human_playtest_triage_v1 --answers "%ANSWERS%" --report-dir reports\human_playtest_triage
exit /b %ERRORLEVEL%
