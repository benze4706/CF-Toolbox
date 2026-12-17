# Compatibility entry point. No installation on launch.
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $code = "import os,threading,settings,core_setup; print(core_setup.install(os.getenv('CF_CORE_PROXY') or settings.load(settings.PREFS,settings.DEFAULT)['proxy'],threading.Event()))"
    if (Test-Path -LiteralPath '.\runtime\python.exe') {
        & '.\runtime\python.exe' -E -s -B -c $code
    } elseif (Get-Command py -ErrorAction SilentlyContinue) {
        & py -3 -B -c $code
    } else {
        & python -B -c $code
    }
    if ($LASTEXITCODE -ne 0) { throw 'Xray install failed' }
} finally { Pop-Location }
