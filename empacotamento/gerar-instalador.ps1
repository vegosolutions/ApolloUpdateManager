# Execute no Windows, usando Python 3.11+ 64-bit e, opcionalmente, Inno Setup 6.
# Gera: dist\ApolloUpdateManager\ApolloUpdateManager.exe (pasta executável)
# E, se ISCC.exe estiver instalado: dist\instalador\ApolloUpdateManager_Setup_v1.0.0.exe
[CmdletBinding()]
param(
    [switch]$SomenteExecutavel,
    [string]$Python = 'py'
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if ($env:OS -ne 'Windows_NT') { throw 'O build deve ser realizado no Windows.' }
Push-Location $Root
try {
    Write-Host '1/4 - Preparando ambiente isolado de build...' -ForegroundColor Cyan
    $Venv = Join-Path $Root '.venv-build'
    $BuildPython = Join-Path $Venv 'Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $BuildPython)) {
        & $Python -m venv $Venv
        if ($LASTEXITCODE -ne 0) { throw 'Falha ao criar ambiente virtual do build.' }
    }
    & $BuildPython -m pip install -r (Join-Path $Root 'requirements.txt') -r (Join-Path $PSScriptRoot 'requirements-build.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao instalar dependencias.' }

    Write-Host '2/4 - Executando testes...' -ForegroundColor Cyan
    & $BuildPython -m unittest discover -s (Join-Path $Root 'tests') -v
    if ($LASTEXITCODE -ne 0) { throw 'Testes falharam; empacotamento cancelado.' }

    Write-Host '3/4 - Gerando aplicativo Windows...' -ForegroundColor Cyan
    & $BuildPython -m PyInstaller --noconfirm --clean --onedir --windowed `
        --name ApolloUpdateManager `
        --paths $Root `
        --icon (Join-Path $Root 'assets\icons\apollo_update_manager_icon.ico') `
        --add-data "$(Join-Path $Root 'assets\icons');assets/icons" `
        --add-data "$(Join-Path $Root 'apollo_manager\update_swap.ps1');apollo_manager" `
        --collect-submodules pystray `
        --distpath (Join-Path $Root 'dist') `
        --workpath (Join-Path $Root 'build\pyinstaller') `
        --specpath (Join-Path $Root 'build') `
        (Join-Path $PSScriptRoot 'entrada_exe.py')
    if ($LASTEXITCODE -ne 0) { throw 'Build PyInstaller falhou.' }

    $Exe = Join-Path $Root 'dist\ApolloUpdateManager\ApolloUpdateManager.exe'
    if (-not (Test-Path -LiteralPath $Exe)) { throw "Executavel nao encontrado: $Exe" }
    Write-Host "Executavel criado: $Exe" -ForegroundColor Green
    if ($SomenteExecutavel) { return }

    Write-Host '4/4 - Procurando Inno Setup 6...' -ForegroundColor Cyan
    $IsccCommand = Get-Command 'ISCC.exe' -ErrorAction SilentlyContinue
    $Iscc = if ($IsccCommand) { $IsccCommand.Source } else { '' }
    if (-not $Iscc) {
        $Locations = @()
        if (${env:ProgramFiles(x86)}) { $Locations += (Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe') }
        if ($env:ProgramFiles) { $Locations += (Join-Path $env:ProgramFiles 'Inno Setup 6\ISCC.exe') }
        foreach ($candidate in $Locations) {
            if ($candidate -and (Test-Path -LiteralPath $candidate)) { $Iscc = $candidate; break }
        }
    }
    if (-not $Iscc) {
        Write-Warning 'Inno Setup 6 nao localizado. Executavel portatil gerado; instalador nao compilado.'
        return
    }
    & $Iscc (Join-Path $PSScriptRoot 'ApolloUpdateManager.iss')
    if ($LASTEXITCODE -ne 0) { throw 'Compilacao do instalador Inno Setup falhou.' }
    $Setup = Join-Path $Root 'dist\instalador\ApolloUpdateManager_Setup_v1.1.3.exe'
    if (-not (Test-Path -LiteralPath $Setup)) { throw "Instalador nao localizado: $Setup" }
    Write-Host "Instalador criado: $Setup" -ForegroundColor Green
} finally {
    Pop-Location
}
