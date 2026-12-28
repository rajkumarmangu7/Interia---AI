# Starts Interia FastAPI backend, Prometheus, and Grafana locally (no Docker required).
# Prerequisites: Prometheus extracted to C:\tools\prometheus, Grafana extracted to C:\tools\grafana.

Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location C:\Interia\backend; .\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location C:\tools\prometheus; .\prometheus.exe --config.file='C:\Interia\monitoring\prometheus.local.yml' --storage.tsdb.path='C:\tools\prometheus\data'"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location C:\tools\grafana; .\bin\grafana.exe server --homepath 'C:\tools\grafana'"

Write-Host "Started!"
Write-Host "  Backend Metrics: http://localhost:8000/metrics"
Write-Host "  Prometheus:      http://localhost:9090/targets"
Write-Host "  Grafana:         http://localhost:3000/d/interia-ai-monitoring  (admin / admin)"
