param([string]$Versao = '1.1.3', [string]$Url = '', [string]$ChavePrivada = '', [switch]$GerarChaves, [switch]$Interativo)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv-build\Scripts\python.exe'
if ($env:AUM_BUILD_PYTHON) { $python = $env:AUM_BUILD_PYTHON }
$defaultKey = Join-Path (Split-Path -Parent $root) 'AUP Chave\Privada.pem'
if ($Interativo) {
    Write-Host '1 - Gerar chaves de assinatura pela primeira vez'
    Write-Host '2 - Gerar dados JSON de um ZIP existente'
    $choice = Read-Host 'Escolha 1 ou 2'
    if ($choice -notin @('1','2')) { throw 'Opção inválida.' }
    $ChavePrivada = Read-Host "Caminho da chave privada (Enter para $defaultKey)"
    if (!$ChavePrivada) { $ChavePrivada = $defaultKey }
    if ($choice -eq '1') {
        $GerarChaves = $true
    } else {
        $inputVersion = Read-Host "Versão (Enter para $Versao)"
        if ($inputVersion) { $Versao = $inputVersion }
        $defaultUrl = "https://gwpneus.com.br/AUM/ApolloUpdateManager-$Versao.zip"
        $Url = Read-Host "URL pública do ZIP (Enter para $defaultUrl)"
        if (!$Url) { $Url = $defaultUrl }
    }
}
if ($Versao -notmatch '^\d+(\.\d+)+$') { throw 'Versão inválida.' }
if (!$ChavePrivada) { $ChavePrivada = $defaultKey }
if (!$Url) { $Url = "https://gwpneus.com.br/AUM/ApolloUpdateManager-$Versao.zip" }
$ChavePrivada = $ChavePrivada.Trim().Trim('"').Trim("'")
try { $ChavePrivada = [IO.Path]::GetFullPath($ChavePrivada) }
catch { throw 'Caminho da chave inválido. Use um caminho de arquivo do Windows.' }
$rootFull = [IO.Path]::GetFullPath($root).TrimEnd([char[]]'\/')
if ($ChavePrivada -ieq $rootFull -or $ChavePrivada.StartsWith($rootFull + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'A chave privada deve ficar fora do projeto. Na opção 1, pressione Enter para usar o caminho seguro sugerido.'
}
if ($GerarChaves) {
    $keyDir = Split-Path -Parent $ChavePrivada
    [IO.Directory]::CreateDirectory($keyDir) | Out-Null
}
Push-Location $root
try {
    if ($GerarChaves) {
        & $python -m empacotamento.release_aum init-key --private $ChavePrivada
    } else {
        if (!$Url) { throw 'Informe -Url com o endereço público final do ZIP.' }
        & $python -m empacotamento.release_aum metadata --version $Versao --url $Url `
            --private $ChavePrivada --zip "$root\dist\releases\$Versao\ApolloUpdateManager-$Versao.zip" `
            --output "$root\dist\releases\$Versao\aum-json.json"
    }
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao gerar dados de release.' }
} finally { Pop-Location }
