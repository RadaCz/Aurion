\
    # How to run and verify Aurion Studio (Windows)

    This is a **locked infrastructure** build. Use it as a tool.

    ## Verify (tests)
    ```powershell
    pytest
    ```

    ## Run Studio (CLI way)
    ```powershell
    $wd = ".\examples\studio_workdir"
    mkdir $wd -Force | Out-Null

    @'
    {"service_name":"myapi","port":"8000"}
    '@ | Set-Content -Encoding utf8 .\opts_fastapi.json

    python -m studio.intake_cli $wd --order-id api1 --template fastapi_service --options-file .\opts_fastapi.json
    python -m studio.production_cli $wd --once
    python -m studio.http_api_cli $wd --port 8099
    ```

    ## Pay + export + verify
    ```powershell
    $r = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8099/pay" `
      -ContentType "application/json" `
      -Body '{"order_id":"api1","run_e2e":true}'

    python -m studio.bundle_verify_cli $r.e2e.bundle_zip
    ```

    ## Where things live (workdir)
    - `orders/` — immutable orders (input)
    - `runs/` — run metadata + proofs
    - `outputs/<order_id>/project/` — generated project
    - `exports/` — exported bundles (zip)
