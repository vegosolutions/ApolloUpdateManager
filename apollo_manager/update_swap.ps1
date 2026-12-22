param([Parameter(Mandatory=$true)][string]$Work, [switch]$Recover)
$ErrorActionPreference = 'Stop'
$request = $null
$lock = $null
$moved = $false
$installed = $false
$success = $false
$restoreTray = $false
$restoreGui = $false
function Write-Log([string]$Message) {
    Add-Content -LiteralPath (Join-Path $Work 'swap.log') -Value "$(Get-Date -Format o) $Message" -Encoding UTF8
}
function Get-AppProcesses([string]$Exe) {
    $matches = @()
    foreach ($process in @(Get-Process -Name 'ApolloUpdateManager' -ErrorAction SilentlyContinue)) {
        if (!$process.Path) { throw 'Não foi possível identificar uma instância do AUM' }
        if ($process.Path -ieq $Exe) { $matches += $process }
    }
    $matches
}
try {
    # O Windows impede renomear uma pasta usada como diretório de trabalho.
    Set-Location -LiteralPath $Work
    [Environment]::CurrentDirectory = [IO.Path]::GetFullPath($Work)
    if ($Recover) {
        $state = Get-Content -LiteralPath (Join-Path $Work 'swap-state.json') -Raw -Encoding UTF8 | ConvertFrom-Json
        $target = [IO.Path]::GetFullPath($state.target)
        $backup = [IO.Path]::GetFullPath($state.backup)
        $id = Split-Path -Leaf $Work
        $expected = Join-Path (Split-Path -Parent $target) ('.aum-backup-' + $id)
        if ($id -notmatch '^[a-f0-9]{32}$' -or $backup -ine $expected) { throw 'Estado de recuperação inválido' }
        if (!(Test-Path -LiteralPath $target) -and (Test-Path -LiteralPath (Join-Path $backup 'ApolloUpdateManager.exe'))) {
            Move-Item -LiteralPath $backup -Destination $target
            Write-Log 'Instalação anterior recuperada'
        } else { Write-Log 'Recuperação não necessária ou exige revisão manual' }
        if ($state.data) {
            $marker = Join-Path $state.data 'aum_swap.request'
            if ((Test-Path -LiteralPath $marker) -and (Get-Content -LiteralPath $marker -Raw) -eq $id) {
                Remove-Item -LiteralPath $marker
            }
        }
        exit 0
    }
    $cfg = Get-Content -LiteralPath (Join-Path $Work 'swap.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $target = [IO.Path]::GetFullPath($cfg.target)
    $exe = Join-Path $target 'ApolloUpdateManager.exe'
    $parent = Split-Path -Parent $target
    $id = Split-Path -Leaf $Work
    if ($id -notmatch '^[a-f0-9]{32}$' -or !(Test-Path -LiteralPath $exe -PathType Leaf)) {
        throw 'Instalação inválida'
    }
    $stage = Join-Path $parent ('.aum-stage-' + $id)
    $backup = Join-Path $parent ('.aum-backup-' + $id)
    if ((Test-Path -LiteralPath $stage) -or (Test-Path -LiteralPath $backup)) { throw 'Área de troca já existe' }
    # A cópia no mesmo volume permite renomear a distribuição completa.
    Copy-Item -LiteralPath $cfg.stage -Destination $stage -Recurse
    $requestPath = Join-Path $cfg.data 'aum_swap.request'
    $request = [IO.File]::Open($requestPath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
    $bytes = [Text.Encoding]::UTF8.GetBytes($id)
    $request.Write($bytes, 0, $bytes.Length)
    # O arquivo sinaliza encerramento cooperativo. A existência impede outro auxiliar.
    $request.Dispose()
    $request = $null
    $ownsRequest = $true
    $trayFlag = Join-Path $cfg.data 'aum_swap.tray'
    $guiFlag = Join-Path $cfg.data 'aum_swap.gui'
    $deadline = (Get-Date).AddMinutes(3)
    while (@(Get-AppProcesses $exe).Count -gt 0) {
        if ((Get-Date) -gt $deadline) { throw 'Tempo esgotado aguardando encerramento do AUM' }
        Start-Sleep -Milliseconds 500
    }
    $restoreTray = Test-Path -LiteralPath $trayFlag
    $restoreGui = Test-Path -LiteralPath $guiFlag
    $lock = [IO.File]::Open((Join-Path $cfg.data 'execucao.lock'), [IO.FileMode]::OpenOrCreate,
                            [IO.FileAccess]::ReadWrite, [IO.FileShare]::ReadWrite)
    $lock.Lock(0, 1)
    Write-Log 'Iniciando troca'
    @{target=$target; backup=$backup; stage=$stage; data=$cfg.data; fase='antes_da_troca'} |
        ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Work 'swap-state.json') -Encoding UTF8
    Move-Item -LiteralPath $target -Destination $backup
    $moved = $true
    Move-Item -LiteralPath $stage -Destination $target
    $installed = $true
    $token = [Guid]::NewGuid().ToString('N')
    $ready = Join-Path $Work ('ready-' + $token)
    $probe = Start-Process -FilePath $exe -ArgumentList @('--confirmar-atualizacao', ('"{0}"' -f $Work), $token) -PassThru
    if (!$probe.WaitForExit(60000) -or $probe.ExitCode -ne 0 -or !(Test-Path -LiteralPath $ready)) {
        throw 'A nova versão não confirmou a inicialização'
    }
    if ((Get-Content -LiteralPath $ready -Raw -Encoding UTF8).Trim() -ne $cfg.versao) {
        throw 'A versão iniciada diverge da versão esperada'
    }
    $success = $true
    Write-Log 'Atualização confirmada'
    @{target=$target; backup=$backup; fase='confirmado'} | ConvertTo-Json |
        Set-Content -LiteralPath (Join-Path $Work 'swap-state.json') -Encoding UTF8
} catch {
    Write-Log ("Falha: " + $_.Exception.Message)
    if ($moved -and !$success) {
        try {
            if ($installed -and (Test-Path -LiteralPath $target)) {
                Move-Item -LiteralPath $target -Destination ($target + '.failed-' + $id)
            }
            if (!(Test-Path -LiteralPath $target)) { Move-Item -LiteralPath $backup -Destination $target }
            Write-Log 'Versão anterior restaurada'
        } catch { Write-Log ("Falha na restauração: " + $_.Exception.Message) }
    }
} finally {
    if ($lock) { $lock.Dispose() }
    if ($request) { $request.Dispose() }
    if ($ownsRequest -and $trayFlag) { $restoreTray = Test-Path -LiteralPath $trayFlag }
    if ($ownsRequest -and $guiFlag) { $restoreGui = Test-Path -LiteralPath $guiFlag }
    if ($ownsRequest) { Remove-Item -LiteralPath $requestPath -ErrorAction SilentlyContinue }
    if ($ownsRequest -and $trayFlag) { Remove-Item -LiteralPath $trayFlag -ErrorAction SilentlyContinue }
    if ($ownsRequest -and $guiFlag) { Remove-Item -LiteralPath $guiFlag -ErrorAction SilentlyContinue }
}
if ($success) {
    if ($restoreTray) { Start-Process -FilePath $exe -ArgumentList @('--tray', '--config', ('"{0}"' -f $cfg.config)) }
    if ($restoreGui) { Start-Process -FilePath $exe -ArgumentList @('--gui', '--config', ('"{0}"' -f $cfg.config)) }
    exit 0
}
if ($ownsRequest -and (Test-Path -LiteralPath $exe)) {
    if ($restoreTray) { Start-Process -FilePath $exe -ArgumentList @('--tray', '--config', ('"{0}"' -f $cfg.config)) }
    if ($restoreGui) { Start-Process -FilePath $exe -ArgumentList @('--gui', '--config', ('"{0}"' -f $cfg.config)) }
}
exit 1
