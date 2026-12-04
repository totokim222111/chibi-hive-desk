$deskScript = Join-Path $PSScriptRoot 'ui\app.py'
$deskPython = $null
$cmd = Get-Command pythonw.exe -ErrorAction SilentlyContinue
if ($cmd) {
    $deskPython = $cmd.Source
}
if (-not $deskPython) {
    $candidates = Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python3*\pythonw.exe') -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending
    if ($candidates) {
        $deskPython = $candidates[0].FullName
    }
}
if (-not $deskPython) {
    $pyw = Get-Command pyw.exe -ErrorAction SilentlyContinue
    if ($pyw) { $deskPython = $pyw.Source }
}
if (-not $deskPython) {
    Write-Error 'pythonw.exe를 찾을 수 없습니다. Python 3.11+를 설치한 뒤 다시 실행해 주세요.'
    exit 1
}
Start-Process -FilePath $deskPython -ArgumentList @('-B', ('"{0}"' -f $deskScript)) -WorkingDirectory $PSScriptRoot -WindowStyle Hidden
