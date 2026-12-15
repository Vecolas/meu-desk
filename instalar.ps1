# Instala o Meu Desk: cria a senha, publica na sua rede Tailscale e inicia junto com o Windows.
# Roda como administrador para que o controle funcione tambem em janelas de administrador.
$ErrorActionPreference = 'Stop'
$raiz = $PSScriptRoot
$eu = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $eu.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Start-Process powershell -Verb RunAs -ArgumentList "-NoExit -NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""
    return
}
Set-Location $raiz
uv sync
if ($LASTEXITCODE) { throw 'uv sync falhou.' }

$dados = Join-Path $env:LOCALAPPDATA 'MeuDesk\segredo.json'
if (-not (Test-Path $dados)) {
    & "$raiz\.venv\Scripts\python.exe" -m meudesk senha
    if ($LASTEXITCODE -or -not (Test-Path $dados)) { throw 'A senha não foi criada.' }
}

$toml = Get-Content "$raiz\config.toml" -Raw
$porta = [regex]::Match($toml, '(?m)^porta\s*=\s*(\d+)').Groups[1].Value
$https = [regex]::Match($toml, '(?m)^porta_https\s*=\s*(\d+)').Groups[1].Value
if (-not $porta -or -not $https) { throw 'porta ou porta_https não encontrada em config.toml.' }

$acao = New-ScheduledTaskAction -Execute "$raiz\.venv\Scripts\pythonw.exe" -Argument '-m meudesk' -WorkingDirectory $raiz
$quando = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$quem = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Highest
$como = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -Priority 4
Stop-ScheduledTask -TaskName 'Meu Desk' -ErrorAction SilentlyContinue
# Um host iniciado a mao ocuparia a porta e o da tarefa morreria em silencio.
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" |
    Where-Object { $_.CommandLine -match '-m meudesk\s*$' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Register-ScheduledTask -TaskName 'Meu Desk' -Action $acao -Trigger $quando -Principal $quem -Settings $como -Force | Out-Null
Start-ScheduledTask -TaskName 'Meu Desk'

$no_ar = $false
foreach ($i in 1..20) {
    Start-Sleep -Milliseconds 500
    # 127.0.0.1 e nao localhost: este tenta IPv6 antes, e so essa tentativa ja gasta os 2 s.
    try { Invoke-WebRequest "http://127.0.0.1:$porta/" -UseBasicParsing -TimeoutSec 2 | Out-Null; $no_ar = $true; break } catch { }
}
if (-not $no_ar) { throw "O host não respondeu. Veja $env:LOCALAPPDATA\MeuDesk\meudesk.log" }

# Porta propria: nao mexe no que voce ja publica em outras portas do Tailscale.
tailscale serve --bg --https=$https "http://127.0.0.1:$porta"
if ($LASTEXITCODE) { throw 'O Tailscale não publicou o endereço. Confira se ele está conectado.' }
$nome = (tailscale status --json | ConvertFrom-Json).Self.DNSName.TrimEnd('.')
# Ajudante da tela de bloqueio. Roda como SYSTEM, entao fica em Arquivos de Programas com Python
# proprio: na pasta do projeto, qualquer programa seu poderia troca-lo e ganhar o PC inteiro.
$destino = Join-Path $env:ProgramFiles 'MeuDesk'
$tarefa = 'Meu Desk Bloqueio'
Stop-ScheduledTask -TaskName $tarefa -ErrorAction SilentlyContinue
Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$destino\*" } | Stop-Process -Force
Start-Sleep -Seconds 1
if (Test-Path $destino) { Remove-Item $destino -Recurse -Force }
function Copy-Pasta($de, $para) {
    robocopy $de $para /E /XD __pycache__ include libs tcl Scripts /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "Não consegui copiar $de" }
}
$python = & "$raiz\.venv\Scripts\python.exe" -c "import sys; print(sys.base_prefix)"
Copy-Pasta $python $destino
Copy-Pasta "$raiz\.venv\Lib\site-packages" "$destino\Lib\site-packages"
Copy-Pasta "$raiz\meudesk" "$destino\Lib\site-packages\meudesk"
$acao = New-ScheduledTaskAction -Execute "$destino\pythonw.exe" -Argument '-I -m meudesk.ajudante lancar' -WorkingDirectory $destino
$quem = New-ScheduledTaskPrincipal -UserId 'S-1-5-18' -LogonType ServiceAccount -RunLevel Highest
Register-ScheduledTask -TaskName $tarefa -Action $acao -Trigger (New-ScheduledTaskTrigger -AtStartup) -Principal $quem -Settings $como -Force | Out-Null
Start-ScheduledTask -TaskName $tarefa
$pronto = $false
foreach ($i in 1..40) {
    Start-Sleep -Milliseconds 500
    if ([IO.Directory]::GetFiles('\\.\pipe\') -contains '\\.\pipe\MeuDesk-bloqueio') { $pronto = $true; break }
}
if (-not $pronto) {
    Get-Content "$destino\lancador.log", "$destino\ajudante.log" -Tail 25 -ErrorAction SilentlyContinue
    throw 'O Meu Desk está no ar, mas o ajudante da tela de bloqueio não abriu. Copie o texto acima.'
}
Write-Host "`nTela de bloqueio: ajudante no ar."
Write-Host "`nPronto. Abra nos seus aparelhos: https://${nome}:$https" -ForegroundColor Green
