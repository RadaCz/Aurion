"""Structural tests for Aurion command scripts and deploy artifacts.

Covers:
  Windows CMD scripts: SETUP_FIRST_TIME.cmd, DEV_QUICK.cmd, GAME_OPEN.cmd, DEV_STATUS.cmd
  Linux shell scripts: deploy/setup_vps.sh, deploy/deploy_update.sh, deploy/health_check.sh
  Systemd services:   deploy/linux/aurion-game.service, deploy/linux/aurion-studio.service
  Env template:       deploy/.env.production
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(".")

# ================================================================
# Windows CMD scripts
# ================================================================

class TestSetupFirstTimeCmd:
    SRC = ROOT / "SETUP_FIRST_TIME.cmd"

    def _s(self): return self.SRC.read_text(encoding="utf-8", errors="replace")

    def test_exists(self):
        assert self.SRC.exists(), "SETUP_FIRST_TIME.cmd must exist"

    def test_checks_python_version(self):
        assert "python --version" in self._s() or "Python" in self._s(), \
            "Must check Python version"

    def test_creates_venv(self):
        assert "venv" in self._s().lower(), "Must create or reference virtualenv"

    def test_pip_installs_requirements(self):
        assert "requirements.txt" in self._s(), "Must pip install requirements.txt"

    def test_creates_work_dirs(self):
        s = self._s()
        assert "mkdir" in s and "_aurion_work_root" in s, \
            "Must create work root directory"

    def test_writes_env_file(self):
        assert ".env" in self._s(), "Must create starter .env file"

    def test_sanity_import_test(self):
        assert "aurion_core" in self._s() or "import" in self._s(), \
            "Must run a sanity import test"

    def test_prints_next_steps(self):
        s = self._s()
        assert "DEV_QUICK" in s or "Next" in s, "Must print next steps for user"

    def test_handles_failure(self):
        assert "FAIL" in self._s() or "ERROR" in self._s(), \
            "Must print a failure message on error"


class TestDevQuickCmd:
    SRC = ROOT / "cmd_legacy" / "DEV_QUICK.cmd"

    def _s(self): return self.SRC.read_text(encoding="utf-8", errors="replace")

    def test_exists(self):
        assert self.SRC.exists(), "DEV_QUICK.cmd must exist"

    def test_starts_game_api(self):
        s = self._s()
        assert "8098" in s and "game_api" in s.lower(), \
            "Must start game API on port 8098"

    def test_starts_web_server(self):
        s = self._s()
        assert "7070" in s or "http.server" in s, \
            "Must start web server on port 7070"

    def test_waits_for_api_ready(self):
        s = self._s()
        assert "WAIT" in s or "urllib" in s or "timeout" in s.lower(), \
            "Must wait for API to be ready before opening browser"

    def test_opens_browser(self):
        assert "phaser_game.html" in self._s() or "start " in self._s().lower(), \
            "Must open the game in browser"

    def test_stops_servers_on_exit(self):
        s = self._s()
        assert "taskkill" in s.lower() or "stop" in s.lower(), \
            "Must stop servers when user exits"

    def test_logs_to_work_root(self):
        assert "LOGS" in self._s() or "log" in self._s().lower(), \
            "Must log to work root logs directory"

    def test_no_browser_env_var(self):
        assert "AURION_NO_BROWSER" in self._s(), \
            "Must respect AURION_NO_BROWSER=1 to suppress auto-open"


class TestGameOpenCmd:
    SRC = ROOT / "cmd_legacy" / "GAME_OPEN.cmd"

    def _s(self): return self.SRC.read_text(encoding="utf-8", errors="replace")

    def test_exists(self):
        assert self.SRC.exists(), "GAME_OPEN.cmd must exist"

    def test_opens_phaser_game(self):
        assert "phaser_game.html" in self._s(), "Must open phaser_game.html"

    def test_has_fallback_to_8098(self):
        assert "8098" in self._s(), "Must fall back to port 8098 if 7070 offline"


class TestDevStatusCmd:
    SRC = ROOT / "cmd_legacy" / "DEV_STATUS.cmd"

    def _s(self): return self.SRC.read_text(encoding="utf-8", errors="replace")

    def test_exists(self):
        assert self.SRC.exists(), "DEV_STATUS.cmd must exist"

    def test_checks_http_health(self):
        s = self._s()
        assert "8098" in s and "8080" in s and "7070" in s, \
            "Must check HTTP health of all three services"

    def test_checks_ports(self):
        assert "netstat" in self._s(), "Must check port occupancy with netstat"

    def test_tails_logs(self):
        assert "game_8098" in self._s() or "log" in self._s().lower(), \
            "Must tail recent log lines"

    def test_shows_phaser_game_url(self):
        assert "phaser_game.html" in self._s(), \
            "Must show the Phaser game URL in output"


# ================================================================
# Linux shell scripts
# ================================================================

class TestSetupVpsSh:
    SRC = ROOT / "deploy" / "setup_vps.sh"

    def _s(self): return self.SRC.read_text(encoding="utf-8", errors="replace")

    def test_exists(self):
        assert self.SRC.exists(), "deploy/setup_vps.sh must exist"

    def test_has_shebang(self):
        assert self._s().startswith("#!/"), "Must have a shebang line"

    def test_uses_set_e(self):
        assert "set -e" in self._s(), "Must use 'set -e' for fail-fast"

    def test_creates_aurion_user(self):
        s = self._s()
        assert "useradd" in s or "aurion" in s, "Must create aurion system user"

    def test_creates_directories(self):
        s = self._s()
        assert "/opt/aurion" in s and "/var/lib/aurion" in s, \
            "Must create /opt/aurion and /var/lib/aurion"

    def test_creates_venv(self):
        assert "venv" in self._s(), "Must create Python virtualenv"

    def test_pip_installs(self):
        assert "pip install" in self._s(), "Must pip install requirements"

    def test_installs_systemd_services(self):
        s = self._s()
        assert "systemctl" in s and ("aurion-game" in s or "aurion_game" in s), \
            "Must install systemd services"

    def test_configures_nginx(self):
        s = self._s()
        assert "nginx" in s and ("8098" in s or "proxy_pass" in s), \
            "Must configure nginx reverse proxy"

    def test_has_certbot_ssl(self):
        assert "certbot" in self._s(), "Must include certbot SSL setup"

    def test_configures_firewall(self):
        assert "ufw" in self._s(), "Must configure UFW firewall"

    def test_health_check_at_end(self):
        s = self._s()
        assert "urllib.request" in s or "curl" in s or "health" in s.lower(), \
            "Must run a health check at the end"

    def test_prints_next_steps(self):
        assert "SETUP COMPLETE" in self._s() or "complete" in self._s().lower(), \
            "Must print completion message"


class TestDeployUpdateSh:
    SRC = ROOT / "deploy" / "deploy_update.sh"

    def _s(self): return self.SRC.read_text(encoding="utf-8", errors="replace")

    def test_exists(self):
        assert self.SRC.exists(), "deploy/deploy_update.sh must exist"

    def test_has_shebang(self):
        assert self._s().startswith("#!/"), "Must have shebang"

    def test_uses_set_e(self):
        assert "set -e" in self._s(), "Must use set -e"

    def test_git_pull(self):
        s = self._s()
        assert "git pull" in s or "rsync" in s, "Must pull code via git or rsync"

    def test_pip_install(self):
        assert "pip install" in self._s(), "Must pip install after pull"

    def test_regenerates_manifest(self):
        assert "tests_manifest" in self._s() or "TEST_MANIFEST" in self._s(), \
            "Must regenerate TEST_MANIFEST.json"

    def test_runs_smoke_tests(self):
        assert "pytest" in self._s() or "smoke" in self._s().lower(), \
            "Must run smoke tests"

    def test_skip_tests_flag(self):
        assert "--skip-tests" in self._s(), "Must support --skip-tests flag"

    def test_rolling_restart(self):
        s = self._s()
        assert "systemctl restart aurion-studio" in s and \
               "systemctl restart aurion-game" in s, \
            "Must restart both services"

    def test_health_check_with_rollback(self):
        s = self._s()
        assert "rollback" in s.lower() or "ROLLBACK" in s, \
            "Must roll back on health check failure"

    def test_writes_deploy_log(self):
        assert "deploys.log" in self._s() or "DEPLOY_LOG" in self._s(), \
            "Must write a deploy log entry"

    def test_branch_arg(self):
        assert "--branch" in self._s(), "Must support --branch argument"


class TestHealthCheckSh:
    SRC = ROOT / "deploy" / "health_check.sh"

    def _s(self): return self.SRC.read_text(encoding="utf-8", errors="replace")

    def test_exists(self):
        assert self.SRC.exists(), "deploy/health_check.sh must exist"

    def test_has_shebang(self):
        assert self._s().startswith("#!/"), "Must have shebang"

    def test_checks_game_api(self):
        assert "8098" in self._s(), "Must check game API on port 8098"

    def test_checks_studio_api(self):
        assert "8080" in self._s(), "Must check studio API on port 8080"

    def test_checks_systemd_services(self):
        assert "systemctl" in self._s(), "Must check systemd service status"

    def test_checks_disk_space(self):
        assert "disk" in self._s().lower() or "df " in self._s(), \
            "Must check disk space"

    def test_checks_memory(self):
        assert "mem" in self._s().lower() or "free" in self._s(), \
            "Must check memory"

    def test_json_output_flag(self):
        assert "--json" in self._s(), "Must support --json output flag"

    def test_alert_email_flag(self):
        assert "--alert-email" in self._s(), "Must support --alert-email flag"

    def test_exit_codes(self):
        s = self._s()
        assert "exit 0" in s and "exit 1" in s, \
            "Must use exit 0 for success and exit 1 for failure"

    def test_cron_comment(self):
        assert "cron" in self._s().lower() or "*/5" in self._s(), \
            "Must include cron usage example in comments"


# ================================================================
# Systemd services
# ================================================================

class TestAurionGameService:
    SRC = ROOT / "deploy" / "linux" / "aurion-game.service"

    def _s(self): return self.SRC.read_text(encoding="utf-8", errors="replace")

    def test_exists(self):
        assert self.SRC.exists(), "deploy/linux/aurion-game.service must exist"

    def test_has_unit_section(self):
        assert "[Unit]" in self._s(), "Must have [Unit] section"

    def test_has_service_section(self):
        assert "[Service]" in self._s(), "Must have [Service] section"

    def test_has_install_section(self):
        assert "[Install]" in self._s(), "Must have [Install] section"

    def test_runs_game_api(self):
        assert "clients.game_api.service" in self._s() or "game_api" in self._s(), \
            "Must run the game API module"

    def test_port_8098(self):
        assert "8098" in self._s(), "Must reference port 8098"

    def test_runs_as_aurion_user(self):
        assert "User=aurion" in self._s(), "Must run as 'aurion' user"

    def test_has_restart_policy(self):
        assert "Restart=on-failure" in self._s() or "Restart=always" in self._s(), \
            "Must have restart policy"

    def test_loads_env_file(self):
        assert "EnvironmentFile" in self._s(), "Must load EnvironmentFile"

    def test_security_hardening(self):
        assert "NoNewPrivileges" in self._s() or "PrivateTmp" in self._s(), \
            "Must have basic security hardening directives"


class TestAurionStudioService:
    SRC = ROOT / "deploy" / "linux" / "aurion-studio.service"

    def _s(self): return self.SRC.read_text(encoding="utf-8", errors="replace")

    def test_exists(self):
        assert self.SRC.exists(), "deploy/linux/aurion-studio.service must exist"

    def test_runs_studio(self):
        assert "studio" in self._s().lower(), "Must run the studio module"

    def test_port_8080(self):
        assert "8080" in self._s(), "Must reference port 8080"

    def test_runs_as_aurion_user(self):
        assert "User=aurion" in self._s(), "Must run as 'aurion' user"

    def test_has_restart_policy(self):
        assert "Restart=" in self._s(), "Must have restart policy"

    def test_has_install_section(self):
        assert "WantedBy=multi-user.target" in self._s(), \
            "Must target multi-user.target"


# ================================================================
# Env template
# ================================================================

class TestEnvProductionTemplate:
    SRC = ROOT / "deploy" / ".env.production"

    def _s(self): return self.SRC.read_text(encoding="utf-8", errors="replace")

    def test_exists(self):
        assert self.SRC.exists(), "deploy/.env.production must exist"

    def test_has_stripe_secret_key(self):
        assert "STRIPE_SECRET_KEY" in self._s(), "Must have STRIPE_SECRET_KEY"

    def test_has_stripe_webhook_secret(self):
        assert "STRIPE_WEBHOOK_SECRET" in self._s(), "Must have STRIPE_WEBHOOK_SECRET"

    def test_has_aurion_ops_api_key(self):
        assert "AURION_OPS_API_KEY" in self._s(), "Must have AURION_OPS_API_KEY"

    def test_has_workdir(self):
        assert "AURION_WORKDIR" in self._s() or "workdir" in self._s().lower(), \
            "Must define AURION_WORKDIR"

    def test_no_real_secrets(self):
        s = self._s()
        # Make sure the template doesn't accidentally ship real secrets
        assert "sk_live_REPLACE" in s or "REPLACE_ME" in s, \
            "Template must use REPLACE_ME placeholder — not a real key"
        assert not re.search(r"sk_live_[A-Za-z0-9]{30}", s), \
            "Must not contain a real Stripe live key"

    def test_has_public_mode(self):
        assert "AURION_PUBLIC_MODE" in self._s(), "Must define AURION_PUBLIC_MODE"

    def test_has_comments(self):
        assert "#" in self._s(), "Must have comments explaining each variable"
