param(
  [string]$Workdir = ".\studio_work",
  [int]$Port = 8099
)

python -m studio.http_api_cli $Workdir --host 127.0.0.1 --port $Port
