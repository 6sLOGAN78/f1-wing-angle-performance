# Study 7: wing bending in MAPDL under the CFD wall pressure, for the 3D cases at 5, 15 and 18 deg.
# Half wing (centreline to tip), 3 mm quasi-isotropic CFRP shell (E 70 GPa), clamped at the centreline.
# Results: cfd\results_struct.csv
param([string]$Work, [double]$ThicknessMm = 3)
$cfd = Split-Path -Parent $MyInvocation.MyCommand.Path
$v = 'C:\Program Files\ANSYS Inc\ANSYS Student\v261\commonfiles\CPython\3_10\winx64\Release'
$exe = 'C:\Program Files\ANSYS Inc\ANSYS Student\v261\ansys\bin\winx64\ANSYS261.exe'
$inv = [Globalization.CultureInfo]::InvariantCulture
$csv = Join-Path $cfd 'results_struct.csv'
'angle_deg,thickness_mm,downforce_half_N,drag_half_N,tip_deflection_mm,max_deflection_mm,max_von_mises_MPa,safety_factor_600MPa,status' | Set-Content $csv -Encoding ascii
foreach ($c in @(@(5, 'd3'), @(15, 'd3_15'), @(18, 'd3_18'))) {
    $a = $c[0]; $case = Join-Path $Work $c[1]; $d = Join-Path $Work "st_$a"
    $env:PYTHONPATH = "$v\Ansys\PyFluentCore"
    $info = & "$v\python\python.exe" (Join-Path $cfd 'struct_wing.py') $case $d $ThicknessMm.ToString($inv)
    $env:PYTHONPATH = ''
    $info
    $pf = ($info | Where-Object { $_ -like 'PRESSURE_FORCE*' }) -split ' '
    $res = Join-Path $d 'res.txt'
    if (Test-Path $res) { Remove-Item $res -Force -Confirm:$false }
    $p = Start-Process $exe -ArgumentList '-b', '-np', '2', '-dir', "`"$d`"", '-j', 'wing', '-i', "`"$d\wing.inp`"", '-o', "`"$d\wing.out`"" -WorkingDirectory $d -PassThru -WindowStyle Hidden
    $null = $p.WaitForExit(900000)
    if (Test-Path $res) {
        $r = (Get-Content $res | Select-Object -First 1).Trim() -split '\s+' | ForEach-Object { [double]::Parse($_, $inv) }
        $tip = [math]::Max([math]::Abs($r[3]), [math]::Abs($r[4])) * 1000
        $umax = $r[2] * 1000
        $s = [math]::Max($r[5], $r[6]) / 1e6
        $row = [string]::Format($inv, '{0},{1},{2:F1},{3:F1},{4:F4},{5:F4},{6:F2},{7:F0},done', $a, $ThicknessMm, -[double]::Parse($pf[2], $inv), [double]::Parse($pf[1], $inv), $tip, $umax, $s, (600 / $s))
    } else { $row = "$a,$ThicknessMm,,,,,,,failed" }
    Add-Content $csv $row -Encoding ascii
    $row
}
'STRUCT_DONE'
