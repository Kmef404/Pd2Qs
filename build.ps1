$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root
if (-not (Test-Path "$root\assets\pd2q.ico")) {
    python "$root\tools\make_icon.py"
}
$viPath = "$root\app\version_info.py"
$viOrig = Get-Content -LiteralPath $viPath -Raw
$sha = "$env:Pd2QSHA".Trim()
if (-not $sha) {
    try { $sha = ((& git -C $root rev-parse --short HEAD) | Select-Object -First 1) } catch { $sha = "" }
    $sha = "$sha".Trim()
}
if (-not $sha) { $sha = "dev" }
$viNew = [regex]::Replace($viOrig, 'BUILD_SHA\s*=\s*"[^"]*"', ('BUILD_SHA = "' + $sha + '"'))
Set-Content -LiteralPath $viPath -Value $viNew -Encoding utf8 -NoNewline
Write-Output ("BUILD_SHA=" + $sha)
$sp = (& python -c "import os,rapidocr_onnxruntime;print(os.path.dirname(os.path.dirname(os.path.abspath(rapidocr_onnxruntime.__file__))))").Trim()

try {
python -m PyInstaller --noconfirm --clean --onefile --windowed --name Pd2QShot --icon "$root\assets\pd2q.ico" --add-data "$root\assets;assets" --collect-all rapidocr_onnxruntime --collect-all ctranslate2 --collect-all sentencepiece --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets --exclude-module PySide6.QtWebEngineQuick --exclude-module PySide6.QtQuick --exclude-module PySide6.QtQml --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtCharts --exclude-module PySide6.QtDataVisualization --exclude-module PySide6.QtMultimedia --exclude-module PySide6.QtMultimediaWidgets --exclude-module PySide6.QtPdf --exclude-module PySide6.QtPdfWidgets --exclude-module PySide6.QtDesigner --exclude-module PySide6.QtOpenGLWidgets --exclude-module matplotlib --exclude-module tkinter --distpath "$root\dist" --workpath "$root\build" --specpath "$root" main.py
Write-Output ("EXIT=" + $LASTEXITCODE)
} finally {
    Set-Content -LiteralPath $viPath -Value $viOrig -Encoding utf8 -NoNewline
}
