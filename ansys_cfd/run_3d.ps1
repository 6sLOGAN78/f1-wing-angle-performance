# Waits for the running 3D 5-degree case, then runs the 15 and 18 degree 3D cases.
# Results: cfd\results_3d.csv (forces averaged over the last 200 iterations).
param([string]$Work, [string]$Py, [string]$Angles = "15,18", [switch]$NoWait5, [string]$Tag = "", [switch]$Endplate)
$cfd = Split-Path -Parent $MyInvocation.MyCommand.Path
$fluent = 'C:\Program Files\ANSYS Inc\ANSYS Student\v261\fluent\ntbin\win64\fluent.exe'
Add-Type @'
using System; using System.Runtime.InteropServices;
public class Qos { [StructLayout(LayoutKind.Sequential)] public struct S { public uint Version, ControlMask, StateMask; }
[DllImport("kernel32.dll",SetLastError=true)] public static extern bool SetProcessInformation(IntPtr h,int c,ref S s,int n);
public static bool HighQos(IntPtr h){ var s=new S{Version=1,ControlMask=1,StateMask=0}; return SetProcessInformation(h,4,ref s,12);} }
'@
$inv = [Globalization.CultureInfo]::InvariantCulture
$qS = 0.5 * 1.225 * [math]::Pow(300 / 3.6, 2) * 0.36
$csv = Join-Path $cfd 'results_3d.csv'
if (-not (Test-Path $csv)) { 'case,angle_deg,iterations,cl_down,cl_spread,cd,cd_spread,yplus_max,status' | Set-Content $csv -Encoding ascii }
$sw = [Diagnostics.Stopwatch]::StartNew()      # immune to clock changes

function Wait-Case($d, $limitMin) {
    $s = [Diagnostics.Stopwatch]::StartNew()
    while ($s.Elapsed.TotalMinutes -lt $limitMin) {
        Start-Sleep 10
        Get-Process | Where-Object { $_.ProcessName -match '^(cx2610|fl_mpi2610|fl2610)$' } | ForEach-Object { try { [void][Qos]::HighQos($_.Handle) } catch {} }
        $x = Get-ChildItem "$d\*.trn" -ErrorAction SilentlyContinue | Select-Object -Last 1
        if ($x -and (Select-String -Path $x.FullName -Pattern '^CASE_DONE' -Quiet)) { return 'done' }
        if ($x -and (Select-String -Path $x.FullName -Pattern '^CASE_FAILED' -Quiet)) { return 'failed' }
    }
    return 'timeout'
}

function Save-Row($name, $angle, $d, $status) {
    Start-Sleep 15
    Get-Process | Where-Object { $_.ProcessName -match '^(cx2610|fl_mpi2610|fl2610|fluent|hydra_pmi_proxy|mpiexec)$' } | Stop-Process -Force -Confirm:$false -ErrorAction SilentlyContinue
    $h = Get-ChildItem "$d\hist*" -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $h) { Add-Content $csv "$name,$angle,,,,,,,$status" -Encoding ascii; return }
    $r = @(Get-Content $h.FullName | Where-Object { $_ -match '^\d' })
    $last = $r | Select-Object -Last 200
    $fy = $last | ForEach-Object { -[double]::Parse(($_ -split ' ')[1], $inv) / $qS } | Measure-Object -Average -Maximum -Minimum
    $fx = $last | ForEach-Object { [double]::Parse(($_ -split ' ')[2], $inv) / $qS } | Measure-Object -Average -Maximum -Minimum
    $x = Get-ChildItem "$d\*.trn" | Select-Object -Last 1
    $yp = ''; $m = Select-String -Path $x.FullName -Pattern 'YPLUS_MAX\s+([0-9.eE+-]+)' | Select-Object -Last 1
    if ($m) { $yp = $m.Matches[0].Groups[1].Value }
    $row = [string]::Format($inv, '{0},{1},{2},{3:F5},{4:F5},{5:F6},{6:F6},{7},{8}', $name, $angle, $r.Count, $fy.Average, ($fy.Maximum - $fy.Minimum), $fx.Average, ($fx.Maximum - $fx.Minimum), $yp, $status)
    Add-Content $csv $row -Encoding ascii
    $row
}

if (-not $NoWait5) { Save-Row 'w3d_5' 5 (Join-Path $Work 'd3') (Wait-Case (Join-Path $Work 'd3') 240) }
foreach ($a in ($Angles -split ',' | ForEach-Object { [double]$_ })) {
    $d = Join-Path $Work "d3_$Tag$a"
    New-Item -ItemType Directory -Force $d | Out-Null
    Get-ChildItem $d | Remove-Item -Force -Confirm:$false
    if ($Endplate) { $env:MESH_ENDPLATE = '1' }
    Push-Location $cfd; & $Py (Join-Path $cfd 'make_mesh_3d.py') $a (Join-Path $d 'w.msh'); Pop-Location
    Remove-Item Env:MESH_ENDPLATE -ErrorAction SilentlyContinue
    [IO.File]::WriteAllText((Join-Path $d 'run_case.py'), [IO.File]::ReadAllText((Join-Path $cfd 'run_case_3d.py')).Replace('iter_count=1500', 'iter_count=600'))
    Set-Content (Join-Path $d 'j.py') -Encoding ascii -Value 'exec(open("run_case.py").read())'
    Start-Process $fluent -ArgumentList '3ddp', '-g', '-t4', '-i', 'j.py' -WorkingDirectory $d -WindowStyle Hidden
    Save-Row "w3d_$Tag$a" $a $d (Wait-Case $d 240)
}
"3D_DONE after $([int]$sw.Elapsed.TotalMinutes) min"
