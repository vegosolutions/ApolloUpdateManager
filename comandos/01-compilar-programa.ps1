param([string]$Versao = '1.1.3')
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv-build\Scripts\python.exe'
if ($env:AUM_BUILD_PYTHON) { $python = $env:AUM_BUILD_PYTHON }
Push-Location $root
try {
    & $python -c "from apollo_manager import __version__; from apollo_manager.self_update import public_key; import sys; sys.exit(3 if __version__ != sys.argv[1] else 2 if len(public_key()) != 32 else 0)" $Versao
    if ($LASTEXITCODE -eq 2) { throw 'Chave pública ausente. Execute 04-gerar-dados-json.bat e escolha gerar chaves antes de compilar.' }
    if ($LASTEXITCODE -eq 3) { throw 'A versão informada difere da versão do código.' }
    if ($LASTEXITCODE -ne 0) { throw 'Não foi possível verificar a versão e a chave. Confira o ambiente Python.' }
    $out = Join-Path $root "dist\releases\$Versao"
    $work = Join-Path $root "build\releases\$Versao"
    if (Test-Path -LiteralPath $out) { throw "Saída já existe: $out" }
    & $python -m unittest discover -s tests
    if ($LASTEXITCODE -ne 0) { throw 'Testes falharam.' }
    & $python -m PyInstaller --onedir --windowed --name ApolloUpdateManager --paths $root `
        --icon "$root\assets\icons\apollo_update_manager_icon.ico" `
        --add-data "$root\assets\icons;assets/icons" `
        --add-data "$root\apollo_manager\update_swap.ps1;apollo_manager" `
        --collect-submodules pystray --distpath $out --workpath "$work\work" --specpath $work `
        "$root\empacotamento\entrada_exe.py"
    if ($LASTEXITCODE -ne 0) { throw 'Compilação falhou.' }
    Write-Host "Distribuição: $out\ApolloUpdateManager"
} finally { Pop-Location }
