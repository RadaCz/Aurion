@echo off
setlocal
cd /d "%~dp0"
python -m tools.report_journal_ui_contract_v1 --report-dir reports\report_journal_ui_contract
endlocal
