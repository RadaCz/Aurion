import pytest

pytestmark = [pytest.mark.studio]

import json
import os
import zipfile

from studio.e2e import run_e2e

def _write_order(workdir: str, order_id: str, template_id: str):
    os.makedirs(os.path.join(workdir, "orders"), exist_ok=True)
    os.makedirs(os.path.join(workdir, "payments"), exist_ok=True)
    os.makedirs(os.path.join(workdir, "outputs"), exist_ok=True)
    o = {
        "order_id": order_id,
        "status": "NEW",
        "customer_id": "cust_test",
        "order_data": {
            "demo_spec": {"template_id": template_id, "options": {}},
            "full_spec": {"template_id": template_id, "options": {}},
        },
        "created_at": "",
        "updated_at": "",
    }
    with open(os.path.join(workdir, "orders", f"{order_id}.json"), "w", encoding="utf-8") as f:
        json.dump(o, f, ensure_ascii=False, indent=2)

def _zip_names(zip_path: str):
    with zipfile.ZipFile(zip_path, "r") as z:
        return set(z.namelist())

def test_templates_generate_project_files(tmp_path):
    workdir = str(tmp_path)
    cases = {
        "python_cli": [
            "workdir/outputs/t1/project/README.md",
            "workdir/outputs/t1/project/pyproject.toml",
            "workdir/outputs/t1/project/aurion_cli_tool/__main__.py",
        ],
        "static_website": [
            "workdir/outputs/t2/project/README.md",
            "workdir/outputs/t2/project/index.html",
            "workdir/outputs/t2/project/style.css",
            "workdir/outputs/t2/project/script.js",
        ],
        "game_server_skeleton": [
            "workdir/outputs/t3/project/README.md",
            "workdir/outputs/t3/project/server.py",
        ],
        "automation_bot": [
            "workdir/outputs/t4/project/README.md",
            "workdir/outputs/t4/project/bot.py",
            "workdir/outputs/t4/project/tasks.json",
        ],

        # Extended catalog templates
        "python_library": [
            "workdir/outputs/t5/project/README.md",
            "workdir/outputs/t5/project/pyproject.toml",
            "workdir/outputs/t5/project/version.txt",
            "workdir/outputs/t5/project/src/mylib/__init__.py",
        ],
        "fastapi_service": [
            "workdir/outputs/t6/project/README.md",
            "workdir/outputs/t6/project/pyproject.toml",
            "workdir/outputs/t6/project/app/__init__.py",
            "workdir/outputs/t6/project/app/main.py",
        ],
        "static_docs": [
            "workdir/outputs/t7/project/README.md",
            "workdir/outputs/t7/project/index.html",
            "workdir/outputs/t7/project/style.css",
        ],
        "worker_service": [
            "workdir/outputs/t8/project/README.md",
            "workdir/outputs/t8/project/worker.py",
            "workdir/outputs/t8/project/schedule.json",
        ],
    }

    for template_id, expected in cases.items():
        order_id = {
            "python_cli": "t1",
            "static_website": "t2",
            "game_server_skeleton": "t3",
            "automation_bot": "t4",
            "python_library": "t5",
            "fastapi_service": "t6",
            "static_docs": "t7",
            "worker_service": "t8",
        }[template_id]
        _write_order(workdir, order_id, template_id)
        res = run_e2e(workdir, order_id=order_id, auto_payment=True)
        assert res["bundle_verify"]["status"] == "ok"
        z = res["bundle_zip"]
        names = _zip_names(z)
        for p in expected:
            assert p in names
