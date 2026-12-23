$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
$py = if (Test-Path .venv\Scripts\python.exe) { '.venv\Scripts\python.exe' } else { 'python' }
$env:PYTHONPATH = 'src'
$env:PYTHONUTF8 = '1'
# With arguments run just the requested custom experiment.
if ($args.Count -gt 0) {
    & $py -m experiments.exp_load @args
    exit $LASTEXITCODE
}
$out = Join-Path (Get-Location) ('results\work\load-' + [guid]::NewGuid().ToString('N'))
& $py -m experiments.exp_load --out $out
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -m experiments.exp_load --policies drr --approval-share 0.5 --approval-delay 20 --prefix loadappr_ --out $out
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -m experiments.ci_check $out --load-only --approval
exit $LASTEXITCODE
