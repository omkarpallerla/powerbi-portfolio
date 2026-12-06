# Runs bronze -> silver -> gold. Then click Refresh in Power BI Desktop.
Set-Location $PSScriptRoot
.\.venv\Scripts\python.exe pipeline\ingest.py
if ($LASTEXITCODE -ne 0) { throw "Ingest failed" }
.\.venv\Scripts\python.exe pipeline\transform.py
if ($LASTEXITCODE -ne 0) { throw "A data quality check failed" }
