$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root
if (-not (Test-Path "$root\assets\pd2q.ico")) {
    python "$root\tools\make_icon.py"
}
$sp = (& python -c "import os,rapidocr_onnxruntime;print(os.path.dirname(os.path.dirname(os.path.abspath(rapidocr_onnxruntime.__file__))))").Trim()

python -m PyInstaller --noconfirm --clean --onefile --windowed --name Pd2QShot --icon "$root\assets\pd2q.ico" --add-data "$root\assets;assets" --collect-all rapidocr_onnxruntime --collect-all ctranslate2 --collect-all sentencepiece --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets --exclude-module PySide6.QtWebEngineQuick --exclude-module PySide6.QtQuick --exclude-module PySide6.QtQml --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtCharts --exclude-module PySide6.QtDataVisualization --exclude-module PySide6.QtMultimedia --exclude-module PySide6.QtMultimediaWidgets --exclude-module PySide6.QtPdf --exclude-module PySide6.QtPdfWidgets --exclude-module PySide6.QtDesigner --exclude-module PySide6.QtOpenGLWidgets --exclude-module matplotlib --exclude-module tkinter --distpath "$root\dist" --workpath "$root\build" --specpath "$root" main.py
Write-Output ("EXIT=" + $LASTEXITCODE)
