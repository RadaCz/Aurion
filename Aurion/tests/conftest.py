import os
import shutil
import sys
from typing import Callable, Tuple

import pytest

# Ensure project root is importable for tests
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


# --- Round 7 KROK 0 stability fixture: per-harness-test ephemeral server -----
# Shared preview :8099 saturates under full-suite parallel load — each fresh
# guest via /api/game/beta/start compounds server state. This fixture gives
# each harness test its own isolated game_api_server on a random port with
# its own fresh workdir under pytest's tmp_path. Combined with the
# @pytest.mark.xdist_group(name="heavy_io") marker on each test, this
# eliminates the cross-test contention that broke Round-7 stability run #2.
@pytest.fixture
def ui_harness_base_url(tmp_path, monkeypatch):
    """Yields a base URL for an ephemeral Aurion Game API server.

    Usage:
        with UIEvidence(slice="…", base_url=ui_harness_base_url) as ev:
            ev.goto("/play.html")

    Isolation:
      - Fresh tmp_path per test → no shared world state
      - Random OS-assigned port → no port collisions
      - Server torn down on fixture exit
      - AURION_DEV_ALLOW_NO_AUTH + AURION_DEV_MODE set for the fixture's scope
    """
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    monkeypatch.setenv("AURION_DEV_MODE", "1")

    from tests._helpers.game_api_server import run_game_api_server
    from game.mvp.tick_runner import init_workdir

    wd = tmp_path / "gw"
    if wd.exists():
        shutil.rmtree(wd)
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=1000)

    with run_game_api_server(work_root=str(wd)) as srv:
        # Round 11 R11-1 (owner: click-in-UI is the only valid proof for
        # player-facing claims). The default CORS allowlist only covers
        # canonical ports (8080/8088/7070/7777/8098) — a browser hitting
        # the ephemeral test port gets 403 bad_origin on every POST, so
        # no click-driven test could ever exercise a write command. Add
        # the ephemeral origin to AURION_WEB_CORS_ORIGINS for this test
        # only; env is scoped by monkeypatch and read per-request.
        monkeypatch.setenv("AURION_WEB_CORS_ORIGINS", srv.base_url)
        yield srv.base_url


# --- R15 KROK 0b: aged-world fixture -----------------------------------------
# Owner directive (R15 goal): "hráč po 2 dnech: aktivní PRŮZKUM rozkaz,
# hotové budovy, hero s misí. Každý bug od teď reprodukuj na fresh I aged
# světě." The recurring pattern of "green tests, broken for owner" traced
# to tests only exercising Turn-0 fresh-guest state — the owner's playtests
# hit surfaces after some progression, where routing, hero state, and
# building-queue dispatch behave differently.
#
# This fixture yields (base_url, aged_ctx) where aged_ctx is a dict with:
#   base_url        — same ephemeral server URL
#   player_id       — session_id of the aged player
#   session_token   — auth token
#   builds_done     — buildings the fixture ticked to completion
#   active_scout    — {tile: (x,y), eta_tick} if a scout order was placed
#   hero_awakened   — True if the hero has been recruited
#
# The aged state is built by chaining the same API endpoints the UI uses,
# then advancing enough dev ticks that queues resolve. Any bug that only
# repros on aged state is now expressible as a targeted test.
@pytest.fixture
def aged_world(ui_harness_base_url):
    """Yields (base_url, aged_ctx dict) after advancing a fresh guest into
    "played for 2 days" state — barracks + workshop built, militia trained,
    scout order active, hero awakened. See module comment for the full
    contract."""
    import urllib.request
    import json as _json
    import uuid

    base = ui_harness_base_url

    def _post(path: str, body: dict) -> dict:
        req = urllib.request.Request(
            f"{base}{path}",
            data=_json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            return _json.loads(r.read().decode("utf-8") or "{}")

    def _get(path: str) -> dict:
        with urllib.request.urlopen(f"{base}{path}", timeout=15) as r:
            return _json.loads(r.read().decode("utf-8") or "{}")

    boot = _post("/api/game/beta/start", {})
    pid = boot["player_id"]
    tok = boot["session_token"]

    def _tick(n: int = 1) -> None:
        _post(f"/api/game/dev/tick?n={n}", {})

    def _build(building: str) -> None:
        _post(
            f"/api/game/quick/build?building={building}",
            {"player_id": pid, "session_token": tok,
             "client_request_id": f"aged_{building}_{uuid.uuid4().hex}"},
        )

    # 1. Build barracks + workshop + market, wait for each.
    # Note: engine ID is "market" (not "marketplace") — client + backend
    # both use "market". Playtester UI copy calls it "Marketplace" via
    # i18n; the ID stays "market".
    builds_done: list[str] = []
    for b in ("barracks", "workshop", "market"):
        _build(b)
        for _ in range(20):
            _tick(1)
            st = _get(f"/api/game/status?player_id={pid}")
            blds = (st.get("village") or {}).get("buildings") or {}
            if int(blds.get(b) or 0) >= 1:
                builds_done.append(b)
                break

    # 2. Train some militia so the army is non-empty.
    _post(
        "/api/game/quick/train?unit=militia&n=5",
        {"player_id": pid, "session_token": tok,
         "client_request_id": f"aged_train_{uuid.uuid4().hex}"},
    )
    for _ in range(30):
        _tick(1)
        st = _get(f"/api/game/status?player_id={pid}")
        if int((st.get("troops") or {}).get("militia") or 0) >= 3:
            break

    # 3. Awaken hero (if a recruit endpoint exists — best-effort; the
    # UI's doRecruitHero call goes through /api/game/command with type
    # HERO_RECRUIT). We swallow errors so a schema drift doesn't break
    # the fixture; downstream tests can inspect hero_awakened.
    hero_awakened = False
    try:
        r = _post(
            "/api/game/command",
            {"type": "HERO_RECRUIT", "payload": {"player_id": pid}},
        )
        if r.get("ok"):
            hero_awakened = True
            for _ in range(6):
                _tick(1)
    except Exception:
        pass

    # 4. Kick a scout: pick first foreign tile from target_deck, send scout.
    active_scout = None
    try:
        st = _get(f"/api/game/status?player_id={pid}")
        deck = st.get("target_deck") or []
        cand = next(
            (e for e in deck if isinstance(e, dict)
             and str(e.get("action_kind") or "").lower() == "scout"
             and (e.get("tile") or {}).get("x") is not None),
            None,
        )
        if cand:
            act = (cand.get("action") or {})
            api = act.get("api")
            payload = act.get("payload") or {}
            if api:
                r = _post(
                    api,
                    {"player_id": pid, "session_token": tok,
                     "client_request_id": f"aged_scout_{uuid.uuid4().hex}",
                     **payload},
                )
                if r.get("ok") or r.get("scouted") is not None:
                    tx = int(cand["tile"]["x"])
                    ty = int(cand["tile"]["y"])
                    active_scout = {"tile": (tx, ty)}
    except Exception:
        pass

    aged_ctx = {
        "base_url": base,
        "player_id": pid,
        "session_token": tok,
        "builds_done": builds_done,
        "active_scout": active_scout,
        "hero_awakened": hero_awakened,
    }
    yield base, aged_ctx

# --- Test suite v2: filename-based lanes (legacy twin UI, longrun autoplayers, ops meta) ---

LEGACY_BASENAME_PREFIXES = (
    "test_web_ui_",
    "test_ui_stage_shell",
    "test_ui_scene_director",
    "test_ui_scene_polish",
    "test_ui_runtime_flow_v34",
    "test_ui_runtime_flow_p1_repair",
    "test_ui_runtime_console_p1",
    "test_ui_twin_modules",
    "test_ui_village_board",
    "test_ui_village_build_menu",
    "test_ui_village_scene_contract",
    "test_ui_click_surface_contract",
    "test_ui_no_inline_onclick",
    "test_ui_onclick_handlers_global",
    "test_ui_hud_daily_source",
    "test_ui_js_node_check",
    "test_ui_map_layout_contract",
    "test_ui_default_map_surface",
    "test_ui_double_load_guard",
    "test_ui_browser_smoke_flow_contract",
    "test_ui_browser_smoke_tool",
    "test_ui_playwright_smoke_v1",
    "test_ui_play_gate_api_evidence",
    "test_real_web_click_path",
    "test_tile_explain_village_panel",
    "test_village_panel_build_respects_legacy",
    "test_browser_console_p1_hardening",
    "test_ui_first_session_contract_v1",
)

LONGRUN_BASENAME_FRAGMENTS = (
    "autoplayer",
    "60min",
    "30min",
    "15min_playtest",
    "full_dev_green_run",
    "deep_progression_autoplayer",
    "content_arc_autoplayer",
    "second_loop_autoplayer",
    "first_session_autoplayer",
)

OPS_BASENAME_PREFIXES = (
    "test_oracle_",
    "test_scoreboard_",
    "test_roadmap_seeder",
    "test_roadmap_dependencies",
    "test_pytest_status_evidence",
)


def _basename(item: pytest.Item) -> str:
    return os.path.basename(str(item.fspath))


def _is_legacy_item(item: pytest.Item) -> bool:
    base = _basename(item)
    return any(base.startswith(p) for p in LEGACY_BASENAME_PREFIXES)


def _is_longrun_item(item: pytest.Item) -> bool:
    if item.get_closest_marker("longrun") is not None:
        return True
    base = _basename(item)
    return any(frag in base for frag in LONGRUN_BASENAME_FRAGMENTS)


def _is_ops_item(item: pytest.Item) -> bool:
    base = _basename(item)
    return any(base.startswith(p) for p in OPS_BASENAME_PREFIXES)


def pytest_addoption(parser: pytest.Parser) -> None:
    """Add explicit switches for expensive test lanes.

    Default `pytest` deselects legacy twin UI, longrun autoplayers, and ops meta tests.
    """

    parser.addoption(
        "--run-longrun",
        action="store_true",
        default=False,
        help="Run longrun/autoplayer tests (skipped by default).",
    )
    parser.addoption(
        "--skip-slow-io",
        action="store_true",
        default=False,
        help="Skip tests marked as 'slow_io'.",
    )
    parser.addoption(
        "--run-ui",
        action="store_true",
        default=False,
        help="Run UI/browser tests (Playwright); skipped by default.",
    )
    parser.addoption(
        "--run-legacy",
        action="store_true",
        default=False,
        help="Run legacy web_ui / ui_v26+ twin tests (skipped by default).",
    )
    parser.addoption(
        "--run-ops",
        action="store_true",
        default=False,
        help="Run oracle/scoreboard/roadmap meta tests (skipped by default).",
    )


def _is_ui_browser_item(item: pytest.Item) -> bool:
    if item.get_closest_marker("ui") is not None:
        return True
    base = _basename(item)
    return "browser" in base and base.startswith("test_")


# Tests requesting any of these fixtures boot a headless browser / ephemeral game server and must be
# serialised onto one xdist worker (see the serialization block in pytest_collection_modifyitems).
_BROWSER_SERIAL_FIXTURES = frozenset({"ui_harness_base_url", "aged_world"})


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Enforce test-lane defaults: deselect expensive lanes (no skip spam in summary).

    tryfirst: the browser-serialization block below adds xdist_group markers to un-marked browser
    tests; pytest-xdist reads those markers to place tests on workers, so this hook must run BEFORE
    xdist's own collection hook for the added markers to take effect.
    """

    run_longrun = bool(config.getoption("--run-longrun"))
    skip_slow_io = bool(config.getoption("--skip-slow-io"))
    run_ui = bool(config.getoption("--run-ui"))
    run_legacy = bool(config.getoption("--run-legacy"))
    run_ops = bool(config.getoption("--run-ops"))

    kept: list[pytest.Item] = []
    for item in items:
        if not run_longrun and _is_longrun_item(item):
            continue
        if not run_legacy and _is_legacy_item(item):
            continue
        if not run_ops and _is_ops_item(item):
            continue
        if not run_ui and _is_ui_browser_item(item):
            continue
        kept.append(item)
    items[:] = kept

    # --- Owner-requested browser serialization (2026-07-27) -----------------------
    # Under `-n auto` the browser/heavy tests must NEVER run concurrently: headless chromium +
    # ephemeral game_api servers on this Windows box saturate CPU and cause stochastic socket aborts /
    # WinError 10053 / subprocess timeouts (each such test passes in isolation). With `--dist loadgroup`
    # (pytest.ini addopts) all tests sharing one xdist_group run on a SINGLE worker; the whole browser/
    # heavy suite carries the unified `xdist_group(name="heavy_io")` marker (ui_harness was folded into it),
    # so they run strictly serially — never two browsers at once. This safety net catches any browser-
    # fixture test that FORGOT the marker: give it the same group so it can't leak onto another worker and
    # reintroduce concurrency. (Only fires when the item has no xdist_group yet — xdist concatenates
    # multiple group markers into a distinct compound group, which would defeat the serialization.)
    for item in items:
        if item.get_closest_marker("xdist_group") is not None:
            continue
        uses_browser_fixture = bool(
            _BROWSER_SERIAL_FIXTURES & set(getattr(item, "fixturenames", ()) or ())
        )
        if uses_browser_fixture or _module_is_heavy(item):
            item.add_marker(pytest.mark.xdist_group(name="heavy_io"))

    if skip_slow_io:
        skip = pytest.mark.skip(reason="slow_io tests skipped via --skip-slow-io")
        for item in items:
            if item.get_closest_marker("slow_io") is not None:
                item.add_marker(skip)


# Cache: test-module file -> whether it is "heavy" (must serialise onto the one heavy_io worker). Heavy =
# drives a headless browser (playwright / UIEvidence — often imported LAZILY inside the test body, so
# fixture/marker inspection misses them) OR executes a full aggregator gate that boots its own servers /
# subprocesses (run_gate(...) or a subprocess of a heavy gate tool). The reliable signal is the module
# source, read once per file. Over-matching a fast test here is harmless (it just runs serially on the
# heavy worker); UNDER-matching a heavy one leaves a concurrent-load flake, so we err broad.
_HEAVY_MODULE_CACHE: dict = {}
_HEAVY_MODULE_SIGNALS = ("playwright", "UIEvidence", "run_gate(")
_HEAVY_SUBPROC_TOOLS = ("scoreboard_verify", "release_candidate_gate", "beta_readiness_gate", "candidate_gate")


def _module_is_heavy(item: pytest.Item) -> bool:
    path = getattr(getattr(item, "module", None), "__file__", None)
    if not path:
        return False
    cached = _HEAVY_MODULE_CACHE.get(path)
    if cached is None:
        try:
            src = open(path, encoding="utf-8", errors="replace").read()
        except OSError:
            src = ""
        cached = any(s in src for s in _HEAVY_MODULE_SIGNALS) or (
            "subprocess" in src and any(t in src for t in _HEAVY_SUBPROC_TOOLS)
        )
        _HEAVY_MODULE_CACHE[path] = cached
    return cached


@pytest.fixture(scope="session")
def http_host() -> str:
    """Canonical host used by HTTP tests."""
    return "127.0.0.1"


@pytest.fixture(scope="session")
def start_game_api_server(http_host: str) -> Callable[[str], Tuple[object, int]]:
    """Factory that starts the game API test server for a given workdir.

    Returns a callable: start(workdir) -> (httpd, port)

    Callers MUST call httpd.shutdown() in a finally block.
    """
    from clients.game_api.service import _start_test_server

    def _start(workdir: str) -> Tuple[object, int]:
        httpd, port = _start_test_server(str(workdir), web_root=None, host=http_host)
        return httpd, port

    return _start

@pytest.fixture(autouse=True)
def _legacy_build_compat_enabled_for_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    # Many legacy tests still submit VILLAGE_BUILD_START. Runtime default is disabled; tests enable compat explicitly.
    monkeypatch.setenv("AURION_ALLOW_LEGACY_BUILD", "1")


@pytest.fixture(autouse=True)
def _disable_rate_limit_in_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    # HTTP integration tests fire many quick/* calls per tick; production limiter is 5/sec.
    monkeypatch.setenv("AURION_DISABLE_RATE_LIMIT", "1")



@pytest.fixture(autouse=True)
def _subprocess_run_default_timeout_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail closed on hanging subprocess tests.

    Tests may still pass an explicit timeout. When they do not, this guard applies
    a bounded default so smoke/browser/tool tests cannot hang the lane forever.
    This is test-only OPS policy; it does not affect game truth or runtime code.
    """
    import subprocess as _subprocess

    real_run = _subprocess.run
    default_timeout_raw = os.environ.get("AURION_TEST_SUBPROCESS_TIMEOUT_SEC", "120")
    try:
        default_timeout = float(default_timeout_raw)
    except ValueError:
        default_timeout = 120.0

    def _run_with_default_timeout(*args, **kwargs):
        kwargs.setdefault("timeout", default_timeout)
        return real_run(*args, **kwargs)

    monkeypatch.setattr(_subprocess, "run", _run_with_default_timeout)

def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "ui: UI/browser tests (Playwright), skipped unless --run-ui")
