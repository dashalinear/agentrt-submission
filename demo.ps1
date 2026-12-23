# Windows PowerShell 5.1 / PowerShell 7. No Bash, Docker or API credentials needed.
param(
    [switch]$Auto,
    [ValidateSet('all','create','restart','approval','logs','late','ack','fairness','admission')]
    [string]$Stage = 'all'
)
$ErrorActionPreference = 'Stop'
$runner = Join-Path $PSScriptRoot 'demo/run.py'
$pythonExe = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
$pythonArgs = @()
if (-not (Test-Path -LiteralPath $pythonExe)) {
    if ($env:pythonLocation -and (Test-Path -LiteralPath (Join-Path $env:pythonLocation 'python.exe'))) {
        $pythonExe = Join-Path $env:pythonLocation 'python.exe'
    } elseif (Get-Command py -CommandType Application -ErrorAction SilentlyContinue) {
        $pythonExe = 'py'
        $pythonArgs = @('-3')
    } else {
        $pythonExe = 'python'
    }
}
$pythonArgs += @('-B', '-u', $runner, '--stage', $Stage)
if ($Auto) { $pythonArgs += '--auto' }
& $pythonExe @pythonArgs
exit $LASTEXITCODE
