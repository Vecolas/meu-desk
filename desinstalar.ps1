# Para o Meu Desk, tira da inicializacao e deixa de publicar no Tailscale. Nao apaga a senha nem os arquivos.
$eu = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $eu.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Start-Process powershell -Verb RunAs -ArgumentList "-NoExit -NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""
    return
}
$https = [regex]::Match((Get-Content "$PSScriptRoot\config.toml" -Raw), '(?m)^porta_https\s*=\s*(\d+)').Groups[1].Value
Stop-ScheduledTask -TaskName 'Meu Desk' -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName 'Meu Desk' -Confirm:$false
Stop-ScheduledTask -TaskName 'Meu Desk Bloqueio' -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName 'Meu Desk Bloqueio' -Confirm:$false -ErrorAction SilentlyContinue
$destino = Join-Path $env:ProgramFiles 'MeuDesk'
Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$destino\*" } | Stop-Process -Force
Start-Sleep -Seconds 1
if (Test-Path $destino) { Remove-Item $destino -Recurse -Force }
tailscale serve --https=$https off
Write-Host 'Meu Desk removido da inicialização.'
