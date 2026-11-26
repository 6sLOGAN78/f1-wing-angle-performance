# Overnight queue for studies 3, 4, 5 and the remaining 3D angles (study 1).
# Waits for the running 3D job (results_3d.csv gets its 18-degree row), then runs everything in order.
# Uses a stopwatch, not the wall clock, for all time limits.
param([string]$Work, [string]$Py)
$cfd = Split-Path -Parent $MyInvocation.MyCommand.Path
$fluent = 'C:\Program Files\ANSYS Inc\ANSYS Student\v261\fluent\ntbin\win64\fluent.exe'
Add-Type @'
using System; using System.Runtime.InteropServices;
public class QosQ { [StructLayout(LayoutKind.Sequential)] public struct S { public uint Version, ControlMask, StateMask; }
[DllImport("kernel32.dll",SetLastError=true)] public static extern bool SetProcessInformation(IntPtr h,int c,ref S s,int n);
public static bool HighQos(IntPtr h){ var s=new S{Version=1,ControlMask=1,StateMask=0}; return SetProcessInformation(h,4,ref s,12);} }
'@
$inv = [Globalization.CultureInfo]::InvariantCulture
$log = Join-Path $cfd 'queue_log.txt'
function Write-Log($m) { $line = "[{0:HH:mm:ss}] {1}" -f (Get-Date), $m; Add-Content $log $line -Encoding ascii; $line }
function Stop-Fluent { Get-Process | Where-Object { $_.ProcessName -match '^(cx2610|fl_mpi2610|fl2610|fluent|hydra_pmi_proxy|mpiexec)$' } | Stop-Process -Force -Confirm:$false -ErrorAction SilentlyContinue }

function Invoke-Fluent($d, $dim, $limitMin) {
    Start-Process $fluent -ArgumentList $dim, '-g', '-t4', '-i', 'j.py' -WorkingDirectory $d -WindowStyle Hidden
    $s = [Diagnostics.Stopwatch]::StartNew(); $status = 'timeout'
    while ($s.Elapsed.TotalMinutes -lt $limitMin) {
        Start-Sleep 8
        Get-Process | Where-Object { $_.ProcessName -match '^(cx2610|fl_mpi2610|fl2610)$' } | ForEach-Object { try { [void][QosQ]::HighQos($_.Handle) } catch {} }
        $x = Get-ChildItem "$d\*.trn" -ErrorAction SilentlyContinue | Select-Object -Last 1
        if ($x -and (Select-String -Path $x.FullName -Pattern '^CASE_DONE' -Quiet)) { $status = 'done'; break }
        if ($x -and (Select-String -Path $x.FullName -Pattern '^CASE_FAILED' -Quiet)) { $status = 'failed'; break }
    }
    Start-Sleep 15; Stop-Fluent
    $x = Get-ChildItem "$d\*.trn" -ErrorAction SilentlyContinue | Select-Object -Last 1
    if ($x -and (Select-String -Path $x.FullName -Pattern 'non-positive volume' -Quiet)) { $status += '+BADMESH' }
    return @{ status = $status; minutes = [int]$s.Elapsed.TotalMinutes }
}

function New-Case($name, $angle, $env, $script, $repl) {
    $d = Join-Path $Work $name
    if (Test-Path $d) { Get-ChildItem $d | Remove-Item -Force -Confirm:$false } else { New-Item -ItemType Directory $d | Out-Null }
    foreach ($k in $env.Keys) { Set-Item "Env:$k" $env[$k] }
    & $Py (Join-Path $cfd 'make_mesh.py') $angle.ToString($inv) (Join-Path $d 'w.msh') | Out-Null
    foreach ($k in $env.Keys) { Remove-Item "Env:$k" }
    $src = [IO.File]::ReadAllText((Join-Path $cfd $script))
    foreach ($k in $repl.Keys) { $src = $src.Replace($k, $repl[$k]) }
    [IO.File]::WriteAllText((Join-Path $d 'run_case.py'), $src)
    Set-Content (Join-Path $d 'j.py') -Encoding ascii -Value 'exec(open("run_case.py").read())'
    return $d
}

function Get-Coeffs($d, $q, $window) {
    $h = Get-ChildItem "$d\hist*" -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $h) { return $null }
    $r = @(Get-Content $h.FullName | Where-Object { $_ -match '^\d' })
    if ($r.Count -eq 0) { return $null }
    $last = $r | Select-Object -Last ([math]::Min($window, $r.Count))
    $fy = $last | ForEach-Object { [double]::Parse(($_ -split ' ')[1], $inv) / $q } | Measure-Object -Average -Maximum -Minimum
    $fx = $last | ForEach-Object { [double]::Parse(($_ -split ' ')[2], $inv) / $q } | Measure-Object -Average -Maximum -Minimum
    return @{ n = $r.Count; fy = $fy; fx = $fx }
}

# ---- wait for the running 3D job to finish (max 6 h)
$csv3 = Join-Path $cfd 'results_3d.csv'
$w = [Diagnostics.Stopwatch]::StartNew()
Write-Log 'waiting for 3D 5/15/18 to finish'
while ($w.Elapsed.TotalHours -lt 6 -and -not ((Test-Path $csv3) -and (Select-String -Path $csv3 -Pattern '^w3d_18,' -Quiet))) { Start-Sleep 30 }
Start-Sleep 30; Stop-Fluent
Write-Log 'starting queue'

# ---- study 3: NACA 0012 validation, Re 6e6 (chord 1 m, 87.65 m/s with default air)
$out = Join-Path $cfd 'results_validation.csv'
'alpha_deg,cl,cl_spread,cd,cd_spread,iterations,minutes,status' | Set-Content $out -Encoding ascii
$Vv = 6e6 * 1.7894e-5 / 1.225
$qv = 0.5 * 1.225 * $Vv * $Vv * 1.0
foreach ($a in 0, 5, 10, 15) {
    $d = New-Case "val_$a" $a @{ MESH_NACA = '0012'; MESH_UPRIGHT = '1'; MESH_CHORD = '1.0' } 'run_case.py' @{ 'V = 300.0 / 3.6' = ('V = ' + $Vv.ToString('R', $inv)); 'ref.area = 0.72' = 'ref.area = 1.0'; 'ref.length = 0.72' = 'ref.length = 1.0'; 'iter_count=1500' = 'iter_count=2000' }
    $res = Invoke-Fluent $d '2ddp' 25
    $c = Get-Coeffs $d $qv 600
    if ($c) { $row = [string]::Format($inv, '{0},{1:F5},{2:F5},{3:F6},{4:F6},{5},{6},{7}', $a, $c.fy.Average, ($c.fy.Maximum - $c.fy.Minimum), $c.fx.Average, ($c.fx.Maximum - $c.fx.Minimum), $c.n, $res.minutes, $res.status) } else { $row = "$a,,,,,,$($res.minutes),$($res.status)" }
    Add-Content $out $row -Encoding ascii; Write-Log "validation $row"
}

# ---- study 4: speed sweep on the F1 wing section
$out = Join-Path $cfd 'results_speed.csv'
'speed_kmh,angle_deg,cl_down,cl_spread,cd,cd_spread,iterations,minutes,status' | Set-Content $out -Encoding ascii
foreach ($a in 5, 15) {
    foreach ($kmh in 150, 200, 250, 350) {
        $V = $kmh / 3.6
        $d = New-Case "spd_${kmh}_$a" $a @{} 'run_case.py' @{ 'V = 300.0 / 3.6' = "V = $kmh / 3.6"; 'iter_count=1500' = 'iter_count=2000' }
        $res = Invoke-Fluent $d '2ddp' 25
        $c = Get-Coeffs $d (0.5 * 1.225 * $V * $V * 0.72) 600
        if ($c) { $row = [string]::Format($inv, '{0},{1},{2:F5},{3:F5},{4:F6},{5:F6},{6},{7},{8}', $kmh, $a, -$c.fy.Average, ($c.fy.Maximum - $c.fy.Minimum), $c.fx.Average, ($c.fx.Maximum - $c.fx.Minimum), $c.n, $res.minutes, $res.status) } else { $row = "$kmh,$a,,,,,,$($res.minutes),$($res.status)" }
        Add-Content $out $row -Encoding ascii; Write-Log "speed $row"
    }
}

# ---- study 5: unsteady stall
$out = Join-Path $cfd 'results_transient.csv'
'angle_deg,cl_down_mean,cl_down_min,cl_down_max,cd_mean,cd_min,cd_max,time_steps,minutes,status' | Set-Content $out -Encoding ascii
$qS = 0.5 * 1.225 * [math]::Pow(300 / 3.6, 2) * 0.72
foreach ($a in 19, 22) {
    $d = New-Case "tr_$a" $a @{} 'run_transient.py' @{}
    $res = Invoke-Fluent $d '2ddp' 240
    $c = Get-Coeffs $d $qS 600
    if ($c) { $row = [string]::Format($inv, '{0},{1:F5},{2:F5},{3:F5},{4:F6},{5:F6},{6:F6},{7},{8},{9}', $a, -$c.fy.Average, -$c.fy.Maximum, -$c.fy.Minimum, $c.fx.Average, $c.fx.Minimum, $c.fx.Maximum, $c.n, $res.minutes, $res.status) } else { $row = "$a,,,,,,,,$($res.minutes),$($res.status)" }
    Add-Content $out $row -Encoding ascii; Write-Log "transient $row"
}

# ---- study 1: remaining 3D angles
Write-Log 'starting 3D extra angles'
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $cfd 'run_3d.ps1') -Work $Work -Py $Py -Angles '0,10,17,20,25,30' -NoWait5 | ForEach-Object { Write-Log "3D $_" }
Write-Log 'QUEUE_DONE'
