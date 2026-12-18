# One-time recovery for leftover 0.1-0.5 game processes; run after closing the game/editor.
# Restrict by this project's absolute directory AND game command line.
$ErrorActionPreference = 'Stop'
$project = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..')).TrimEnd('\')
try {
    $matches = @(Get-CimInstance -ClassName Win32_Process | Where-Object {
        $line = [string]$_.CommandLine
        if (-not $line -or $line.IndexOf($project, [System.StringComparison]::OrdinalIgnoreCase) -lt 0) {
            return $false
        }
        $name = [string]$_.Name
        if ($name -ieq 'BehzadColorTerritory.exe') { return $true }
        if ($name -in @('BehzadColorStudio.exe', 'python.exe', 'pythonw.exe')) {
            return $line -match '(?i)(?:^|\s)--game(?:\s|$)'
        }
        return $false
    })
    if ($matches.Count -eq 0) {
        Write-Host 'No orphaned game processes found for this project.'
        exit 0
    }
    foreach ($proc in $matches) {
        Write-Host ('Stopping game PID ' + $proc.ProcessId + ' (' + $proc.Name + ')')
        Stop-Process -Id $proc.ProcessId -Force -ErrorAction Stop
    }
    Write-Host 'Game processes stopped. Editor and unrelated Python processes untouched.'
    exit 0
} catch {
    Write-Error $_
    exit 1
}
