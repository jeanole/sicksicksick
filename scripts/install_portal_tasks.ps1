# Registers two scheduled tasks on the laser PC (spec section 9):
#   "SickShitServer Portal"  starts the back-end at system start (it never touches the DLL,
#                          so unlike the agent it may run without a signed-in user)
#   "SickShitServer Backup"  nightly copy of the SQLite file and the template folder
# Run once in an elevated PowerShell from the repository folder:
#   powershell -ExecutionPolicy Bypass -File scripts\install_portal_tasks.ps1 -Python "C:\Python312\pythonw.exe" -Config "D:\sickshitserver\portal.json" -User "LASERPC\station"
param(
    [Parameter(Mandatory=$true)][string]$Python,   # 64-bit pythonw.exe
    [Parameter(Mandatory=$true)][string]$Config,
    [Parameter(Mandatory=$true)][string]$User,     # account that runs both tasks
    [string]$BackupTime = "02:30"
)
$repo = Split-Path -Parent $PSScriptRoot
$cred = Get-Credential -UserName $User -Message "Password of $User (needed to run without sign-in)"
$pw = $cred.GetNetworkCredential().Password

$serve = New-ScheduledTaskAction -Execute $Python -Argument "-m laserportal.backend --config `"$Config`" serve" -WorkingDirectory $repo
$atBoot = New-ScheduledTaskTrigger -AtStartup
$keep = New-ScheduledTaskSettingsSet -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Days 0)
Register-ScheduledTask -TaskName "SickShitServer Portal" -Action $serve -Trigger $atBoot -Settings $keep -User $User -Password $pw -Force

$backup = New-ScheduledTaskAction -Execute $Python -Argument "-m laserportal.backend --config `"$Config`" backup" -WorkingDirectory $repo
$nightly = New-ScheduledTaskTrigger -Daily -At $BackupTime
Register-ScheduledTask -TaskName "SickShitServer Backup" -Action $backup -Trigger $nightly -User $User -Password $pw -Force

Write-Host "Registered 'SickShitServer Portal' (at startup) and 'SickShitServer Backup' (daily $BackupTime)."
Write-Host "Test the backup now:  Start-ScheduledTask -TaskName 'SickShitServer Backup'"
