param([string]$Versao = '1.1.3', [string]$Iscc = '')
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if ($Versao -notmatch '^\d+(\.\d+)+$') { throw 'Versão inválida.' }
$dist = Join-Path $root "dist\releases\$Versao\ApolloUpdateManager"
if (!(Test-Path -LiteralPath "$dist\ApolloUpdateManager.exe")) { throw 'Compile primeiro com o comando 01.' }
if (!$Iscc) {
    $found = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($found) { $Iscc = $found.Source }
    else { $Iscc = Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe' }
}
if (!(Test-Path -LiteralPath $Iscc)) { throw 'Inno Setup 6 não encontrado. Informe -Iscc.' }
$out = Join-Path $root "dist\releases\$Versao\instalador"
& $Iscc "/DAppVersion=$Versao" "/DReleaseDir=$dist" "/O$out" "$root\empacotamento\ApolloUpdateManager.iss"
if ($LASTEXITCODE -ne 0) { throw 'Falha ao gerar instalador.' }
Write-Host "Instalador: $out"
