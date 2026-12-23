# Preserve the checked-in evidence. The report generator reads the versioned data separately.
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
$py = if (Test-Path .venv\Scripts\python.exe) { '.venv\Scripts\python.exe' } else { 'python' }
$env:PYTHONPATH = 'src'
$env:PYTHONUTF8 = '1'
$out = Join-Path (Get-Location) ('results\work\full-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $out | Out-Null
Write-Host "New measurements in $out"
& $py -m pytest -v | Tee-Object -FilePath (Join-Path $out 'pytest_output.txt')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -m experiments.exp_recovery --reps 10 --out $out
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -m experiments.exp_events --race-reps 300 --seed 7 --out $out
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -m experiments.exp_load --seeds '11,12,13,14,15' --policies 'fifo,drr,drr_iso' --scale 0.1 --out $out
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -m experiments.exp_load --seeds '11,12,13,14,15' --policies drr --approval-share 0.5 --approval-delay 20 --prefix loadappr_ --scale 0.1 --out $out
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -m experiments.ci_check $out --with-load --approval --reps 10 --race-reps 300
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -m experiments.diag_e5_polling --out $out
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -m experiments.sample_log --out $out
exit $LASTEXITCODE
