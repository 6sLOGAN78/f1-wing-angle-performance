# Runs 2D Fluent cases one after another. Results go to cfd\results_2d.csv
# Each case: name, angle, cells around, cells radial, iterations
param([string]$Work, [string]$Py)
$cfd = Split-Path -Parent $MyInvocation.MyCommand.Path
$fluent = 'C:\Program Files\ANSYS Inc\ANSYS Student\v261\fluent\ntbin\win64\fluent.exe'
Add-Type @'
using System; using System.Runtime.InteropServices;
public class Qos { [StructLayout(LayoutKind.Sequential)] public struct S { public uint Version, ControlMask, StateMask; }
[DllImport("kernel32.dll",SetLastError=true)] public static extern bool SetProcessInformation(IntPtr h,int c,ref S s,int n);
public static bool HighQos(IntPtr h){ var s=new S{Version=1,ControlMask=1,StateMask=0}; return SetProcessInformation(h,4,ref s,12);} }
'@
$cases = @()
foreach ($a in 5, 15) { $cases += ,@("m_coarse_$a", $a, 280, 100, 2000); $cases += ,@("m_fine_$a", $a, 560, 200, 2500) }
foreach ($a in 0, 2.5, 5, 7.5, 10, 12.5, 15, 16, 17, 18, 19, 20, 22, 25, 30) { $cases += ,@("a_$a", $a, 400, 140, 2000) }
$csv = Join-Path $cfd 'results_2d.csv'
'case,angle_deg,cells,iterations,cl_down,cl_spread,cd,cd_spread,yplus_max,seconds,status' | Set-Content $csv -Encoding ascii
$inv = [Globalization.CultureInfo]::InvariantCulture
$qS = 0.5 * 1.225 * [math]::Pow(300 / 3.6, 2) * 0.72
foreach ($c in $cases) {
    $d = Join-Path $Work ("run_" + $c[0])
    if (Test-Path $d) { Get-ChildItem $d | Remove-Item -Force -Confirm:$false } else { New-Item -ItemType Directory $d | Out-Null }
    & $Py (Join-Path $cfd 'make_mesh.py') $c[1].ToString($inv) (Join-Path $d 'w.msh') $c[2] $c[3]
    $src = [IO.File]::ReadAllText((Join-Path $cfd 'run_case.py')).Replace('iter_count=1500', "iter_count=$($c[4])")
    [IO.File]::WriteAllText((Join-Path $d 'run_case.py'), $src)
    Set-Content (Join-Path $d 'j.py') -Encoding ascii -Value 'exec(open("run_case.py").read())'
    $t = Get-Date
    $p = Start-Process $fluent -ArgumentList '2ddp', '-g', '-t4', '-i', 'j.py' -WorkingDirectory $d -PassThru -WindowStyle Hidden
    $status = 'timeout'
    while (((Get-Date) - $t).TotalMinutes -lt 25) {
        Start-Sleep 5
        $mine = @(Get-Process | Where-Object { $_.ProcessName -match '^(cx2610|fl_mpi2610|fl2610)$' -and $_.StartTime -ge $t })
        $mine | ForEach-Object { try { [void][Qos]::HighQos($_.Handle) } catch {} }
        $x = Get-ChildItem "$d\*.trn" -ErrorAction SilentlyContinue | Select-Object -Last 1
        if ($x -and (Select-String -Path $x.FullName -Pattern '^CASE_DONE' -Quiet)) { $status = 'done'; break }
        if ($x -and (Select-String -Path $x.FullName -Pattern '^CASE_FAILED' -Quiet)) { $status = 'failed'; break }
    }
    $sec = [int]((Get-Date) - $t).TotalSeconds
    Start-Sleep 8
    Get-Process | Where-Object { $_.ProcessName -match '^(cx2610|fl_mpi2610|fl2610|fluent|hydra_pmi_proxy|mpiexec)$' -and $_.StartTime -ge $t } | Stop-Process -Force -Confirm:$false -ErrorAction SilentlyContinue
    $h = Get-ChildItem "$d\hist*" -ErrorAction SilentlyContinue | Select-Object -First 1
    $row = ''
    if ($h) {
        $r = @(Get-Content $h.FullName | Where-Object { $_ -match '^\d' })
        $last = $r | Select-Object -Last ([math]::Min(600, $r.Count))
        $fy = $last | ForEach-Object { -[double]::Parse(($_ -split ' ')[1], $inv) / $qS } | Measure-Object -Average -Maximum -Minimum
        $fx = $last | ForEach-Object { [double]::Parse(($_ -split ' ')[2], $inv) / $qS } | Measure-Object -Average -Maximum -Minimum
        $yp = ''; $m = Select-String -Path $x.FullName -Pattern 'YPLUS_MAX\s+([0-9.eE+-]+)' | Select-Object -Last 1
        if ($m) { $yp = $m.Matches[0].Groups[1].Value }
        $row = [string]::Format($inv, '{0},{1},{2},{3},{4:F5},{5:F5},{6:F6},{7:F6},{8},{9},{10}', $c[0], $c[1], ($c[2] * $c[3]), $r.Count, $fy.Average, ($fy.Maximum - $fy.Minimum), $fx.Average, ($fx.Maximum - $fx.Minimum), $yp, $sec, $status)
    } else { $row = "$($c[0]),$($c[1]),,,,,,,,$sec,$status" }
    Add-Content $csv $row -Encoding ascii
    $row
}
'SWEEP_DONE'
