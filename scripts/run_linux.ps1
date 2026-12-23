# Tests + Part 1/2/3 experiments inside a Linux container (real POSIX SIGKILL) -> results/work/linux-*/
# Needs Docker Desktop. The repo is mounted read-only; only results/work/linux-*/ is writable.
# Usage: .\scripts\run_linux.ps1 [-Parts tests,recovery,events,load,diag]
param([string]$Parts = "tests,recovery,events,load,diag")
$ErrorActionPreference = "Continue"   # docker writes progress to stderr; failures are checked via $LASTEXITCODE
Set-Location (Join-Path $PSScriptRoot "..")
$src = (Get-Location).Path
docker build -q -t agentrt:local . | Out-Null
if ($LASTEXITCODE -ne 0) { throw "docker build failed" }
$out = Join-Path $src ('results\work\linux-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $out | Out-Null
Write-Host "Linux results in $out"
$cmds = @{
    tests    = "python -m pytest -v -p no:cacheprovider > /out/pytest_output.txt 2>&1 && tail -1 /out/pytest_output.txt"
    recovery = "python -m experiments.exp_recovery --reps 10 --out /out"
    events   = "python -m experiments.exp_events --race-reps 300 --out /out"
    load     = "python -m experiments.exp_load --seeds 11,12,13,14,15 --policies fifo,drr,drr_iso --scale 0.1 --out /out"
    diag     = "python -m experiments.diag_e5_polling --out /out"
}
$stages = @($Parts -split "," | ForEach-Object { $_.Trim() })
if (($stages -contains 'recovery') -and ($stages -contains 'events')) {
    $cmds.verifyEvents = 'python -m experiments.ci_check /out --reps 10 --race-reps 300'
    $stages += 'verifyEvents'
}
if ($stages -contains 'load') {
    $cmds.verifyLoad = 'python -m experiments.ci_check /out --load-only'
    $stages += 'verifyLoad'
}
foreach ($p in $stages) {
    if (-not $cmds.ContainsKey($p)) { throw "Unknown stage $p" }
    Write-Host "== linux: $p"
    docker run --rm -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH=/w/src:/w `
        -v "${src}:/w:ro" -v "${out}:/out" --tmpfs /w/results/work -w /w `
        agentrt:local sh -c $cmds[$p]
    if ($LASTEXITCODE -ne 0) { throw "linux run '$p' failed" }
}
