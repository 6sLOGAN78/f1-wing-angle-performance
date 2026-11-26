# After queue 2: reruns the two 15-degree cases whose flow started fully separated
# (NACA 0012 validation at 15 deg, and the coarse-mesh F1 section at 15 deg).
# Angle ramp: the inflow is first tilted so the wing sees 10 deg, then 12.5 deg, then 15 deg,
# so the final solve starts from attached flow. Replaces the rows in the result CSVs.
param([string]$Work, [string]$Py, [switch]$Fine)   # -Fine: only NACA 0012 at 15 deg on the fine 560x200 mesh
$cfd = Split-Path -Parent $MyInvocation.MyCommand.Path
$fluent = 'C:\Program Files\ANSYS Inc\ANSYS Student\v261\fluent\ntbin\win64\fluent.exe'
Add-Type @'
using System; using System.Runtime.InteropServices;
public class QosT { [StructLayout(LayoutKind.Sequential)] public struct S { public uint Version, ControlMask, StateMask; }
[DllImport("kernel32.dll",SetLastError=true)] public static extern bool SetProcessInformation(IntPtr h,int c,ref S s,int n);
public static bool HighQos(IntPtr h){ var s=new S{Version=1,ControlMask=1,StateMask=0}; return SetProcessInformation(h,4,ref s,12);} }
'@
$inv = [Globalization.CultureInfo]::InvariantCulture
$log = Join-Path $cfd 'queue_log.txt'
function Write-Log($m) { $line = "[{0:HH:mm:ss}] {1}" -f (Get-Date), $m; Add-Content $log $line -Encoding ascii; $line }
function Stop-Fluent { Get-Process | Where-Object { $_.ProcessName -match '^(cx2610|fl_mpi2610|fl2610|fluent|hydra_pmi_proxy|mpiexec)$' } | Stop-Process -Force -Confirm:$false -ErrorAction SilentlyContinue }

$w = [Diagnostics.Stopwatch]::StartNew()
while ($w.Elapsed.TotalHours -lt 30 -and -not ((Test-Path $log) -and (Select-String -Path $log -Pattern 'QUEUE2_DONE' -SimpleMatch -Quiet))) { Start-Sleep 60 }
Start-Sleep 30; Stop-Fluent
Write-Log 'retry_15 starting (angle ramp)'

# Python that replaces "hybrid init + iterate" in run_case.py. Inflow angle b (deg, +y up).
$ramp = @'
    import math
    def set_dir(b):
        vx, vy = V * math.cos(math.radians(b)), V * math.sin(math.radians(b))
        try:
            inl.velocity_components = [vx, vy]
        except Exception:
            inl.velocity_components[0].value = vx
            inl.velocity_components[1].value = vy
    set_dir(RAMP_FIRST)
    s.solution.initialization.hybrid_initialize()
    for b in RAMP_LIST:
        set_dir(b)
        s.solution.run_calculation.iterate(iter_count=500)
        print("RAMP_STEP", b)
    set_dir(0.0)
    s.solution.run_calculation.iterate(iter_count=2000)
'@
$old = "    s.solution.initialization.hybrid_initialize()`n    s.solution.run_calculation.iterate(iter_count=1500)`n"

function Run-Ramped($name, $angle, $na, $nr, $envs, $repl, $rampList) {
    $d = Join-Path $Work $name
    if (Test-Path $d) { Get-ChildItem $d | Remove-Item -Force -Confirm:$false } else { New-Item -ItemType Directory $d | Out-Null }
    foreach ($k in $envs.Keys) { Set-Item "Env:$k" $envs[$k] }
    & $Py (Join-Path $cfd 'make_mesh.py') "$angle" (Join-Path $d 'w.msh') $na $nr | Out-Null
    foreach ($k in $envs.Keys) { Remove-Item "Env:$k" }
    $src = [IO.File]::ReadAllText((Join-Path $cfd 'run_case.py')).Replace("`r`n", "`n")
    if (-not $src.Contains($old)) { Write-Log "${name}: could not patch run_case.py"; return $null }
    $py = ($ramp.Replace("`r`n", "`n") + "`n").Replace('RAMP_FIRST', $rampList[0]).Replace('RAMP_LIST', "[$($rampList -join ', ')]")
    $src = $src.Replace($old, $py)
    foreach ($k in $repl.Keys) { $src = $src.Replace($k, $repl[$k]) }
    [IO.File]::WriteAllText((Join-Path $d 'run_case.py'), $src)
    Set-Content (Join-Path $d 'j.py') -Encoding ascii -Value 'exec(open("run_case.py").read())'
    $sw = [Diagnostics.Stopwatch]::StartNew()
    Start-Process $fluent -ArgumentList '2ddp', '-g', '-t4', '-i', 'j.py' -WorkingDirectory $d -WindowStyle Hidden | Out-Null
    $status = 'timeout'
    while ($sw.Elapsed.TotalMinutes -lt 45) {
        Start-Sleep 5
        Get-Process | Where-Object { $_.ProcessName -match '^(cx2610|fl_mpi2610|fl2610)$' } | ForEach-Object { try { [void][QosT]::HighQos($_.Handle) } catch {} }
        $x = Get-ChildItem "$d\*.trn" -ErrorAction SilentlyContinue | Select-Object -Last 1
        if ($x -and (Select-String -Path $x.FullName -Pattern '^CASE_DONE' -Quiet)) { $status = 'done'; break }
        if ($x -and (Select-String -Path $x.FullName -Pattern '^CASE_FAILED' -Quiet)) { $status = 'failed'; break }
    }
    Start-Sleep 8; Stop-Fluent
    $h = Get-ChildItem "$d\hist*" -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $h) { return @{ status = $status; minutes = [int]$sw.Elapsed.TotalMinutes } }
    $r = @(Get-Content $h.FullName | Where-Object { $_ -match '^\d' })
    $last = $r | Select-Object -Last ([math]::Min(600, $r.Count))
    $yp = ''; $m = Select-String -Path $x.FullName -Pattern 'YPLUS_MAX\s+([0-9.eE+-]+)' | Select-Object -Last 1
    if ($m) { $yp = $m.Matches[0].Groups[1].Value }
    return @{ status = $status; minutes = [int]$sw.Elapsed.TotalMinutes; seconds = [int]$sw.Elapsed.TotalSeconds; n = $r.Count; last = $last; yp = $yp }
}
function Stats($last, $col, $q, $sign) { $last | ForEach-Object { $sign * [double]::Parse(($_ -split ' ')[$col], $inv) / $q } | Measure-Object -Average -Maximum -Minimum }
function Set-Row($csv, $prefix, $row) { $lines = Get-Content $csv | ForEach-Object { if ($_ -like "$prefix*") { $row } else { $_ } }; Set-Content $csv $lines -Encoding ascii }

# ---- NACA 0012, upright: lower AoA = inflow tilted down (negative b)
$Vv = 6e6 * 1.7894e-5 / 1.225
$qv = 0.5 * 1.225 * $Vv * $Vv * 1.0
if ($Fine) {
    $res = Run-Ramped 'val_15_fine' 15 560 200 @{ MESH_NACA = '0012'; MESH_UPRIGHT = '1'; MESH_CHORD = '1.0' } @{ 'V = 300.0 / 3.6' = ('V = ' + $Vv.ToString('R', $inv)); 'ref.area = 0.72' = 'ref.area = 1.0'; 'ref.length = 0.72' = 'ref.length = 1.0' } @('-5.0', '-2.5')
    if ($res -and $res.last) {
        $fy = Stats $res.last 1 $qv 1; $fx = Stats $res.last 2 $qv 1
        $row = [string]::Format($inv, '{0},{1:F5},{2:F5},{3:F6},{4:F6},{5},{6},{7}', '15_fine', $fy.Average, ($fy.Maximum - $fy.Minimum), $fx.Average, ($fx.Maximum - $fx.Minimum), $res.n, $res.minutes, $res.status)
        Add-Content (Join-Path $cfd 'results_validation_fine.csv') $row -Encoding ascii; Write-Log "validation fine $row"
    } else { Write-Log "validation fine failed: $($res.status)" }
    Write-Log 'RETRY_FINE_DONE'; return
}
$res = Run-Ramped 'val_15' 15 400 140 @{ MESH_NACA = '0012'; MESH_UPRIGHT = '1'; MESH_CHORD = '1.0' } @{ 'V = 300.0 / 3.6' = ('V = ' + $Vv.ToString('R', $inv)); 'ref.area = 0.72' = 'ref.area = 1.0'; 'ref.length = 0.72' = 'ref.length = 1.0' } @('-5.0', '-2.5')
if ($res -and $res.last) {
    $fy = Stats $res.last 1 $qv 1; $fx = Stats $res.last 2 $qv 1
    $row = [string]::Format($inv, '{0},{1:F5},{2:F5},{3:F6},{4:F6},{5},{6},{7}', 15, $fy.Average, ($fy.Maximum - $fy.Minimum), $fx.Average, ($fx.Maximum - $fx.Minimum), $res.n, $res.minutes, $res.status)
    Set-Row (Join-Path $cfd 'results_validation.csv') '15,' $row; Write-Log "validation retry $row"
} else { Write-Log "validation retry failed: $($res.status)" }

# ---- F1 section (inverted, downforce): lower AoA = inflow tilted up (positive b)
$q2 = 0.5 * 1.225 * [math]::Pow(300 / 3.6, 2) * 0.72
$res = Run-Ramped 'run_m_coarse_15' 15 280 100 @{} @{} @('5.0', '2.5')
if ($res -and $res.last) {
    $fy = Stats $res.last 1 $q2 (-1); $fx = Stats $res.last 2 $q2 1
    $row = [string]::Format($inv, '{0},{1},{2},{3},{4:F5},{5:F5},{6:F6},{7:F6},{8},{9},{10}', 'm_coarse_15', 15, 28000, $res.n, $fy.Average, ($fy.Maximum - $fy.Minimum), $fx.Average, ($fx.Maximum - $fx.Minimum), $res.yp, $res.seconds, $res.status)
    Set-Row (Join-Path $cfd 'results_2d.csv') 'm_coarse_15,' $row; Write-Log "mesh retry $row"
} else { Write-Log "mesh retry failed: $($res.status)" }
Write-Log 'RETRY_DONE'
