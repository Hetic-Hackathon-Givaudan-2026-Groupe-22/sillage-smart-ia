param([switch]$Install)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$python = (& py -3.12 -c "import sys; print(sys.executable)" | Select-Object -First 1).Trim()
if (-not (Test-Path $python)) { throw "Python 3.12 introuvable" }
if (-not $Install) {
    Write-Host "Dry run. Use -Install only after reviewing authorization and testing."
    exit 0
}
if ([Environment]::GetEnvironmentVariable("SILLAGE_BROWSER_EXPORT_AUTHORIZED","User") -ne "1") {
    throw "Browser export authorization not configured at user level."
}
# Separate task; do not overwrite or remove any existing task or configuration.
$name = "SILLAGE-IA-Automation-V2"
if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) {
    throw "Task already exists; no changes made."
}
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$action = New-ScheduledTaskAction -Execute $python -Argument ('-X utf8 "{0}" --provider none' -f (Join-Path $root "sillage_auto.py")) -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Daily -At "09:00"
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2)
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal -Settings $settings | Out-Null
Get-ScheduledTaskInfo -TaskName $name | Select-Object NextRunTime, LastRunTime, LastTaskResult
