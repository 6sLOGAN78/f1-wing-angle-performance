# Second queue: study 8 (DRS, 2D two-element) then study 6 (3D endplates).
# Starts when queue_log.txt contains QUEUE_DONE (first queue finished). Stopwatch-based limits.
param([string]$Work, [string]$Py)
$cfd = Split-Path -Parent $MyInvocation.MyCommand.Path
$fluent = 'C:\Program Files\ANSYS Inc\ANSYS Student\v261\fluent\ntbin\win64\fluent.exe'
Add-Type @'
using System; using System.Runtime.InteropServices;
public class QosR { [StructLayout(LayoutKind.Sequential)] public struct S { public uint Version, ControlMask, StateMask; }
[DllImport("kernel32.dll",SetLastError=true)] public static extern bool SetProcessInformation(IntPtr h,int c,ref S s,int n);
public static bool HighQos(IntPtr h){ var s=new S{Version=1,ControlMask=1,StateMask=0}; return SetProcessInformation(h,4,ref s,12);} }
'@
$inv = [Globalization.CultureInfo]::InvariantCulture
$log = Join-Path $cfd 'queue_log.txt'
function Write-Log($m) { $line = "[{0:HH:mm:ss}] {1}" -f (Get-Date), $m; Add-Content $log $line -Encoding ascii; $line }
function Stop-Fluent { Get-Process | Where-Object { $_.ProcessName -match '^(cx2610|fl_mpi2610|fl2610|fluent|hydra_pmi_proxy|mpiexec)$' } | Stop-Process -Force -Confirm:$false -ErrorAction SilentlyContinue }

$w = [Diagnostics.Stopwatch]::StartNew()
while ($w.Elapsed.TotalHours -lt 30 -and -not ((Test-Path $log) -and (Select-String -Path $log -Pattern 'QUEUE_DONE' -SimpleMatch -Quiet))) { Start-Sleep 60 }
Start-Sleep 30; Stop-Fluent
Write-Log 'queue2 starting (DRS, endplates)'

# ---- study 8: DRS / slot gap, main plane at 5 deg
$out = Join-Path $cfd 'results_drs.csv'
'case,alpha_deg,flap_deg,gap_mm,cl_down,cl_spread,cd,cd_spread,iterations,minutes,status' | Set-Content $out -Encoding ascii
$qS = 0.5 * 1.225 * [math]::Pow(300 / 3.6, 2) * 0.72
$cases = @(@('closed_g10', 5, 30, 10), @('closed_g15', 5, 30, 15), @('closed_g25', 5, 30, 25), @('open_g85', 5, 10, 85))
foreach ($c in $cases) {
    $d = Join-Path $Work ("drs_" + $c[0])
    if (Test-Path $d) { Get-ChildItem $d | Remove-Item -Force -Confirm:$false } else { New-Item -ItemType Directory $d | Out-Null }
    & $Py (Join-Path $cfd 'make_mesh_drs.py') $c[1] $c[2] $c[3] (Join-Path $d 'w.msh') | ForEach-Object { Write-Log "drs mesh $($c[0]): $_" }
    $src = [IO.File]::ReadAllText((Join-Path $cfd 'run_case.py')).Replace('"zones": ["wing"]', '"zones": ["main", "flap"]').Replace('"surface_names": ["wing"]', '"surface_names": ["main", "flap"]').Replace('iter_count=1500', 'iter_count=2500')
    [IO.File]::WriteAllText((Join-Path $d 'run_case.py'), $src)
    Set-Content (Join-Path $d 'j.py') -Encoding ascii -Value 'exec(open("run_case.py").read())'
    Start-Process $fluent -ArgumentList '2ddp', '-g', '-t4', '-i', 'j.py' -WorkingDirectory $d -WindowStyle Hidden
    $s = [Diagnostics.Stopwatch]::StartNew(); $status = 'timeout'
    while ($s.Elapsed.TotalMinutes -lt 40) {
        Start-Sleep 8
        Get-Process | Where-Object { $_.ProcessName -match '^(cx2610|fl_mpi2610|fl2610)$' } | ForEach-Object { try { [void][QosR]::HighQos($_.Handle) } catch {} }
        $x = Get-ChildItem "$d\*.trn" -ErrorAction SilentlyContinue | Select-Object -Last 1
        if ($x -and (Select-String -Path $x.FullName -Pattern '^CASE_DONE' -Quiet)) { $status = 'done'; break }
        if ($x -and (Select-String -Path $x.FullName -Pattern '^CASE_FAILED' -Quiet)) { $status = 'failed'; break }
    }
    Start-Sleep 15; Stop-Fluent
    if ($x -and (Select-String -Path $x.FullName -Pattern 'non-positive volume' -Quiet)) { $status += '+BADMESH' }
    $h = Get-ChildItem "$d\hist*" -ErrorAction SilentlyContinue | Select-Object -First 1
    $row = "$($c[0]),$($c[1]),$($c[2]),$($c[3]),,,,,,$([int]$s.Elapsed.TotalMinutes),$status"
    if ($h) {
        $r = @(Get-Content $h.FullName | Where-Object { $_ -match '^\d' })
        if ($r.Count) {
            $last = $r | Select-Object -Last 600
            $fy = $last | ForEach-Object { -[double]::Parse(($_ -split ' ')[1], $inv) / $qS } | Measure-Object -Average -Maximum -Minimum
            $fx = $last | ForEach-Object { [double]::Parse(($_ -split ' ')[2], $inv) / $qS } | Measure-Object -Average -Maximum -Minimum
            $row = [string]::Format($inv, '{0},{1},{2},{3},{4:F5},{5:F5},{6:F6},{7:F6},{8},{9},{10}', $c[0], $c[1], $c[2], $c[3], $fy.Average, ($fy.Maximum - $fy.Minimum), $fx.Average, ($fx.Maximum - $fx.Minimum), $r.Count, [int]$s.Elapsed.TotalMinutes, $status)
        }
    }
    Add-Content $out $row -Encoding ascii; Write-Log "drs $row"
}

# ---- study 6: endplates, 3D at 5 and 15 deg (compare with plain-tip w3d_5 / w3d_15)
Write-Log 'starting 3D endplate cases'
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $cfd 'run_3d.ps1') -Work $Work -Py $Py -Angles '5,15' -NoWait5 -Tag 'ep_' -Endplate | ForEach-Object { Write-Log "3D-endplate $_" }
Write-Log 'QUEUE2_DONE'
