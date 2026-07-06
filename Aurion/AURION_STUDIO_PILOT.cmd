@echo off
REM Aurion Studio safe public pilot launcher.
REM Set credentials in the environment BEFORE running (never committed):
REM   set AURION_PILOT_CUSTOMER=novum
REM   set AURION_PILOT_CUSTOMER_PW=your-strong-password
REM   set AURION_PILOT_ADMIN=operator
REM   set AURION_PILOT_ADMIN_PW=your-strong-password
REM Optional automation connector:
REM   set AURION_STUDIO_WEBHOOK_URL=http://127.0.0.1:5678/webhook
REM   set AURION_STUDIO_WEBHOOK_SECRET=your-shared-secret
python -m tools.studio_pilot_launcher_v1 serve %*
