$deskScript = Join-Path $PSScriptRoot 'ui\app.py'
$deskPython = $null

function Test-HasPySide6([string]$pythonwPath) {
    if (-not $pythonwPath -or -not (Test-Path $pythonwPath)) { return $false }
    $dir = Split-Path -Parent $pythonwPath
    return (Test-Path (Join-Path $dir 'Lib\site-packages\PySide6'))
}

# 1. Prefer pythonw.exe on PATH that has PySide6
foreach ($cmd in (Get-Command pythonw.exe -All -ErrorAction SilentlyContinue)) {
    if (Test-HasPySide6 $cmd.Source) {
        $deskPython = $cmd.Source
        break
    }
}

# 2. Fallback: scan %LOCALAPPDATA%\Programs\Python\* for PySide6
if (-not $deskPython) {
    foreach ($cand in (Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python*\pythonw.exe') -ErrorAction SilentlyContinue)) {
        if (Test-HasPySide6 $cand.FullName) {
            $deskPython = $cand.FullName
            break
        }
    }
}

# 3. Final fallback: first pythonw.exe or pyw.exe on PATH
if (-not $deskPython) {
    $cmd = Get-Command pythonw.exe -ErrorAction SilentlyContinue
    if ($cmd) { $deskPython = $cmd.Source }
}
if (-not $deskPython) {
    $pyw = Get-Command pyw.exe -ErrorAction SilentlyContinue
    if ($pyw) { $deskPython = $pyw.Source }
}
if (-not $deskPython) {
    Write-Error 'pythonw.exe를 찾을 수 없습니다. Python 3.11+와 PySide6를 설치한 뒤 다시 실행해 주세요.'
    exit 1
}

Start-Process -FilePath $deskPython -ArgumentList @('-B', ('"{0}"' -f $deskScript)) -WorkingDirectory $PSScriptRoot -WindowStyle Hidden
