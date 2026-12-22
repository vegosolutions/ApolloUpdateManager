param([string]$Versao = '1.1.3')
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if ($Versao -notmatch '^\d+(\.\d+)+$') { throw 'Versão inválida.' }
$python = Join-Path $root '.venv-build\Scripts\python.exe'
if ($env:AUM_BUILD_PYTHON) { $python = $env:AUM_BUILD_PYTHON }
Push-Location $root
try {
    & $python -m empacotamento.release_aum zip --version $Versao `
        --dist "$root\dist\releases\$Versao\ApolloUpdateManager" `
        --output "$root\dist\releases\$Versao\ApolloUpdateManager-$Versao.zip"
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao gerar ZIP.' }
} finally { Pop-Location }
