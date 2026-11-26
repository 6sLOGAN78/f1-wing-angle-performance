# Prevents idle SLEEP (screen may still turn off) while the CFD queue runs.
# Same mechanism video players use; changes no settings. Ends when queue_log.txt says
# QUEUE_DONE, after 20 hours, or when this process is closed.
param([string]$Until = 'QUEUE_DONE', [double]$MaxHours = 20)
Add-Type @'
using System; using System.Runtime.InteropServices;
public class Awake { [DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f); }
'@
$log = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'queue_log.txt'
$sw = [Diagnostics.Stopwatch]::StartNew()
[void][Awake]::SetThreadExecutionState(0x80000001)   # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
while ($sw.Elapsed.TotalHours -lt $MaxHours) {
    if ((Test-Path $log) -and (Select-String -Path $log -Pattern $Until -SimpleMatch -Quiet)) { break }
    Start-Sleep 60
}
[void][Awake]::SetThreadExecutionState(0x80000000)
"keep-awake released after $([int]$sw.Elapsed.TotalMinutes) min"
