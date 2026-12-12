@echo off
chcp 65001 >nul
setlocal
rem ===========================================================================
rem  内网互传 / LinkFish —— Windows 便携包一键构建
rem  产物：dist\内网互传\内网互传.exe（整个 dist\内网互传 文件夹即为发布包）
rem  需要：Python 3.10+，且已 pip install -r requirements.txt
rem ===========================================================================

cd /d "%~dp0\.."

echo [1/3] 检查依赖...
python -c "import PySide6, fitz, docx, openpyxl, pptx, PIL" 2>nul
if errorlevel 1 (
  echo   缺少依赖，正在安装...
  python -m pip install -r requirements.txt
  if errorlevel 1 goto :fail
)

echo [2/3] 准备 ffmpeg...
if not exist "tools\ffmpeg\bin\ffmpeg.exe" (
  echo   警告：tools\ffmpeg\bin\ffmpeg.exe 不存在。
  echo   视频转码功能将不可用，需要自行下载 ffmpeg full build 放到该目录。
  echo   下载地址：https://www.gyan.dev/ffmpeg/builds/  (选 full)
) else (
  echo   ffmpeg 已在 tools\ffmpeg\bin\ 下。
)

echo [3/3] PyInstaller 打包...
python -m PyInstaller --noconfirm --clean --windowed --onedir ^
  --name 内网互传 ^
  --icon linkfish.ico ^
  --add-data "tools;tools" ^
  --exclude-module imageio_ffmpeg ^
  --exclude-module numpy ^
  --exclude-module tkinter ^
  --exclude-module matplotlib ^
  --exclude-module scipy ^
  LinkFish.py
if errorlevel 1 goto :fail

echo.
echo 构建完成：dist\内网互传\内网互传.exe
echo 把 dist\内网互传 整个文件夹打包成 ZIP 即可发布。
exit /b 0

:fail
echo.
echo 构建失败，请检查上面的报错。
exit /b 1
