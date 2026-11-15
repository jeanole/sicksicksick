# Starts the agent at logon of the station's Windows account (spec section 9).
# Not a Windows service: EzCad DLLs can open message boxes, which hang a service.
# Run once, as the station account, from the repository folder:
#   powershell -ExecutionPolicy Bypass -File scripts\install_agent_task.ps1 -Python "C:\Python38-32\pythonw.exe" -Config "D:\sickshitserver\agent.json"
param(
    [Parameter(Mandatory=$true)][string]$Python,   # 32-bit pythonw.exe
    [Parameter(Mandatory=$true)][string]$Config,
    [string]$TaskName = "SickShitServer Agent"
)
$repo = Split-Path -Parent $PSScriptRoot
$action = New-ScheduledTaskAction -Execute $Python -Argument "-m laserportal.agent --config `"$Config`"" -WorkingDirectory $repo
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Days 0)
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -RunLevel Limited -Force
Write-Host "Registered '$TaskName'. It starts at the next logon of $env:USERNAME."
