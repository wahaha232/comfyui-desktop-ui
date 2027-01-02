# 打包 ComfyUI 桌面版（PyInstaller onedir，資料夾版）
# 執行：powershell -ExecutionPolicy Bypass -File G:\ComfyUI\desktop_ui\build_exe.ps1
# 產出：G:\ComfyUI\desktop_ui\dist\ComfyUI_DesktopUI\ComfyUI_DesktopUI.exe
# 所有暫存與快取都指到 G:\ComfyUI，不會解壓到 C:\Users\...\AppData\Local\Temp。

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Python)) {
    $FallbackVenv = "G:\ComfyUI\desktop_ui\.venv\Scripts\python.exe"
    if (Test-Path -LiteralPath $FallbackVenv) {
        $Python = $FallbackVenv
    } else {
        $Python = "python"  # GitHub Actions 沒有 .venv
    }
}

if (Test-Path -LiteralPath "G:\ComfyUI") {
    $env:PIP_CACHE_DIR = "G:\ComfyUI\_cache\pip"
    $env:TEMP = "G:\ComfyUI\_temp"
    $env:TMP = "G:\ComfyUI\_temp"
    $env:HF_HOME = "G:\ComfyUI\_cache\huggingface"
    $env:PYINSTALLER_CONFIG_DIR = "G:\ComfyUI\_cache\pyinstaller"
    foreach ($dir in @($env:PIP_CACHE_DIR, $env:TEMP, $env:HF_HOME, $env:PYINSTALLER_CONFIG_DIR)) {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
    }
}

$DistPath = Join-Path $Root "dist"
$WorkPath = Join-Path $Root "build"
$SpecPath = $Root

Set-Location -LiteralPath $Root

$PyInstallerArgs = @(
    "--noconfirm",
    "--clean",
    "--onedir",
    "--windowed",
    "--name", "ComfyUI_DesktopUI",
    "--icon", "assets\app_icon.ico",
    "--distpath", $DistPath,
    "--workpath", $WorkPath,
    "--specpath", $SpecPath,
    "--add-data", "assets:assets",
    "--add-data", "workflows:workflows",
    "--add-data", "config.json:.",
    "--add-data", "docs:docs",
    "app.py"
)

Write-Host "打包輸出：$DistPath\ComfyUI_DesktopUI"
& $Python -m PyInstaller @PyInstallerArgs
if ($LASTEXITCODE -ne 0) {
    Write-Error "PyInstaller 失敗，結束代碼 $LASTEXITCODE"
    exit $LASTEXITCODE
}

$Exe = Join-Path $DistPath "ComfyUI_DesktopUI\ComfyUI_DesktopUI.exe"
if (-not (Test-Path -LiteralPath $Exe)) {
    Write-Error "找不到產出的 EXE：$Exe"
    exit 1
}
Write-Host "完成：$Exe"
