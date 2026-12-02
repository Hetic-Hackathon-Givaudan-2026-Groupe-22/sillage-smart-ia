$ErrorActionPreference = "Stop"

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$job = Join-Path $root "sillage_collection_job.py"

$python = (& py -3.12 -c "import sys; print(sys.executable)" |
    Select-Object -First 1).Trim()

if (-not (Test-Path $python)) {
    throw "Python 3.12 introuvable"
}
if (-not (Test-Path $job)) {
    throw "Job SILLAGE introuvable"
}

$taskName = "SILLAGE-IA-Collecte-Quotidienne"
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name

$action = New-ScheduledTaskAction `
    -Execute $python `
    -Argument ('"{0}" --run' -f $job) `
    -WorkingDirectory $root

$trigger = New-ScheduledTaskTrigger `
    -Daily -At "09:00"

$principal = New-ScheduledTaskPrincipal `
    -UserId $user `
    -LogonType Interactive `
    -RunLevel Limited

$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2 -Minutes 10)

Register-ScheduledTask `
    -TaskName $taskName `
    -Action $action `
    -Trigger $trigger `
    -Principal $principal `
    -Settings $settings `
    -Force | Out-Null

Write-Host "TACHE INSTALLEE :" $taskName
Write-Host "FREQUENCE : chaque jour a 09:00"
Write-Host "UTILISATEUR :" $user
Write-Host "PYTHON :" $python
Write-Host "SCRIPT :" $job

Get-ScheduledTask -TaskName $taskName |
    Select-Object TaskName, State

Get-ScheduledTaskInfo -TaskName $taskName |
    Select-Object NextRunTime, LastRunTime, LastTaskResult
