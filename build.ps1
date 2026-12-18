# 构建「免 Python 环境」的独立 Windows exe。
#
#   pwsh -File build.ps1
#
# 产物：dist\QuizPracticeSystem.exe（单文件、无控制台窗口，目标机器无需安装 Python）
# 前置：python -m pip install pyinstaller
#       —— 这只是【构建期】工具，不会进入程序的运行时依赖；
#          程序本身仍然只 import Python 标准库。

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

$name = 'QuizPracticeSystem'
$root = $PSScriptRoot

Write-Host '==> 清理旧产物'
# 注意：不要整个删 dist/ —— 冻结版的错题本默认就写在 dist\wrong_book.json，
# 那是用户真实的练习数据，删掉会让记录静默丢失。只清 exe 和中间目录。
$buildDir = Join-Path $root 'build'
if (Test-Path -LiteralPath $buildDir) {
    Remove-Item -LiteralPath $buildDir -Recurse -Force -ErrorAction SilentlyContinue
}
$oldExe = Join-Path $root "dist\$name.exe"
if (Test-Path -LiteralPath $oldExe) {
    Remove-Item -LiteralPath $oldExe -Force -ErrorAction SilentlyContinue
}

Write-Host '==> 源码模式回归：单元测试'
python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw "单元测试未通过，构建中止（exit=$LASTEXITCODE）" }

Write-Host ''
Write-Host '==> 源码模式回归：自检'
python main.py --selftest
if ($LASTEXITCODE -ne 0) { throw "自检未通过，构建中止（exit=$LASTEXITCODE）" }

Write-Host ''
Write-Host '==> 构建 exe'
python -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name $name `
    --distpath dist `
    --workpath build `
    --specpath . `
    main.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 构建失败（exit=$LASTEXITCODE）" }

$exe = Join-Path $root "dist\$name.exe"
if (-not (Test-Path -LiteralPath $exe)) { throw "构建结束但未找到产物：$exe" }

$item = Get-Item -LiteralPath $exe
Write-Host ''
Write-Host '==> 构建完成'
Write-Host ("    产物：{0}" -f $item.FullName)
Write-Host ("    大小：{0:N1} MB" -f ($item.Length / 1MB))
Write-Host '    分发：把这一个 exe 复制给同学即可，对方无需安装 Python。'
