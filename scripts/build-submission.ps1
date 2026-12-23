[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[0-9]+$')][string]$StudentId,
    [Parameter(Mandatory=$true)][string]$StudentName,
    [string]$Video,
    [string]$Commit = 'HEAD',
    [switch]$AllowMissingVideo
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
if ([string]::IsNullOrWhiteSpace($StudentName) -or $StudentName.IndexOfAny([IO.Path]::GetInvalidFileNameChars()) -ge 0 -or $StudentName -in '.', '..' -or $StudentName -ne $StudentName.Trim()) { throw '姓名必须是有效的文件夹名称。' }
if (-not $Video -and -not $AllowMissingVideo) { throw '请提供本人录制的视频路径 -Video。' }
if ($Video -and (-not (Test-Path -LiteralPath $Video -PathType Leaf) -or [IO.Path]::GetExtension($Video) -ne '.mp4')) { throw '演示视频必须是存在的 MP4 文件。' }
$artifacts = Join-Path $root 'artifacts/submission'
$documents = Join-Path $artifacts 'documents'
$evidence = Join-Path $artifacts 'evidence/sys1'
$target = Join-Path $artifacts ($StudentId + $StudentName)
if (Test-Path -LiteralPath $target) { throw "目标已存在，请先另存或移走：$target" }
$sha = (& git -C $root rev-parse --verify "$Commit^{commit}").Trim()
if ($LASTEXITCODE -ne 0) { throw '提交不存在。' }
$algorithmFiles = @('algorithm-design','01-JM','02-GO','03-MO','04-ISS','05-GM11','06-ARIMA','07-BP','08-SVR','09-组合模型')
foreach ($stem in ($algorithmFiles + 'report')) {
    foreach ($ext in '.docx','.pdf') {
        if (-not (Test-Path -LiteralPath (Join-Path $documents ($stem + $ext)) -PathType Leaf)) { throw "缺少 $stem$ext，先执行导出脚本。" }
    }
}
$records = Join-Path $artifacts 'records'
$recordFiles = @('提交记录.csv','合并请求.csv','分支与合并图.txt')
foreach ($name in $recordFiles) {
    if (-not (Test-Path -LiteralPath (Join-Path $records $name) -PathType Leaf)) { throw "缺少开发记录 $name，先执行 export-development-record.py。" }
}
foreach ($item in (Join-Path $documents 'development-record.docx'), (Join-Path $documents 'development-record.pdf'), (Join-Path $documents 'operation-guide.pdf'), (Join-Path $evidence 'report.html'), (Join-Path $evidence 'figures')) {
    if (-not (Test-Path -LiteralPath $item)) { throw "缺少运行材料：$item" }
}
$alg = Join-Path $target '1_算法设计文档'
$soft = Join-Path $target '2_软件系统'
$source = Join-Path $soft '源码'
$recording = Join-Path $target '3_软件录屏'
$results = Join-Path $target '4_运行结果'
$process = Join-Path $target '5_开发过程记录'
New-Item -ItemType Directory -Path $alg,$source,$recording,$results,$process -Force | Out-Null
foreach ($stem in $algorithmFiles) {
    foreach ($ext in '.docx','.pdf') {
        $name = if ($stem -eq 'algorithm-design') {'00-总体算法设计'} else {$stem}
        Copy-Item -LiteralPath (Join-Path $documents ($stem + $ext)) -Destination (Join-Path $alg ($name + $ext))
    }
}
foreach ($ext in '.docx','.pdf') {
    Copy-Item -LiteralPath (Join-Path $documents ('report' + $ext)) -Destination (Join-Path $soft ('课程设计报告' + $ext))
}
Copy-Item -LiteralPath (Join-Path $documents 'operation-guide.pdf') -Destination (Join-Path $soft '运行说明.pdf')
$zip = Join-Path $artifacts ("source-$sha.zip")
& git -C $root archive --format=zip "--output=$zip" $sha
if ($LASTEXITCODE -ne 0) { throw 'git archive 失败。' }
Expand-Archive -LiteralPath $zip -DestinationPath $source
Remove-Item -LiteralPath $zip
if ($Video) { Copy-Item -LiteralPath $Video -Destination (Join-Path $recording '演示视频.mp4') }
Copy-Item -LiteralPath (Join-Path $evidence 'report.html') -Destination $results
Copy-Item -LiteralPath (Join-Path $evidence 'figures') -Destination $results -Recurse
Copy-Item -LiteralPath (Join-Path $evidence 'metrics_rolling_strict.csv') -Destination $results
Copy-Item -LiteralPath (Join-Path $evidence 'model_error_details.csv') -Destination $results
foreach ($ext in '.docx','.pdf') {
    Copy-Item -LiteralPath (Join-Path $documents ('development-record' + $ext)) -Destination (Join-Path $process ('开发过程记录' + $ext))
}
foreach ($name in $recordFiles) { Copy-Item -LiteralPath (Join-Path $records $name) -Destination $process }
$forbidden = Get-ChildItem -LiteralPath $target -Recurse -Force | Where-Object {
    $_.Name -in '.git','.venv','venv','node_modules','.env' -or
    ($_.Name -like '.env.*' -and $_.Name -notin '.env.example','.env.mock') -or
    (!$_.PSIsContainer -and $_.Extension -in '.db','.sqlite','.sqlite3','.pem','.key','.pfx','.p12')
}
if ($forbidden) { throw '提交包含禁止的文件或目录，请检查。' }
$secrets = Get-ChildItem -LiteralPath $source -Recurse -File -Force | Where-Object {
    $_.Length -lt 2MB -and ($_.Extension -in '.py','.ts','.tsx','.js','.json','.yaml','.yml','.toml','.md','.ps1','.txt','.ini' -or $_.Name -in '.env.example','.env.mock')
} | Select-String -Pattern ('-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),('\bsk-[A-Za-z0-9_-]{32,}\b'),('\bAKIA[A-Z0-9]{16}\b') -List
if ($secrets) { throw '源文件中发现疑似密钥，请检查后重试。' }
$notes = @(
    '课程设计提交目录',
    "源码提交：$sha",
    '1_算法设计文档：总体设计和九份模型文档。',
    '2_软件系统：固定提交的源码、课程报告及运行说明。',
    '3_软件录屏：软件系统演示视频。',
    '4_运行结果：sys1 实验报告及主要图表。',
    '5_开发过程记录：开发流程说明，以及 Git 和 GitHub 导出的提交、合并请求和分支图。'
)
if (-not $Video) { Write-Host '验证目录尚无录屏文件。' -ForegroundColor Yellow }
$notes | Set-Content -LiteralPath (Join-Path $target '说明.txt') -Encoding utf8
Write-Host "组装成功：$target"
$winrar = Join-Path $env:ProgramFiles 'WinRAR\Rar.exe'
if ($Video -and (Test-Path -LiteralPath $winrar)) {
    $rar = "$target.rar"
    if (Test-Path -LiteralPath $rar) { throw "压缩包已存在，请先另存或移走：$rar" }
    & $winrar a -r -ep1 -idq $rar $target
    if ($LASTEXITCODE -ne 0) { throw 'RAR 打包失败。' }
    & $winrar t -idq $rar
    if ($LASTEXITCODE -ne 0) { throw 'RAR 校验失败。' }
    Write-Host "压缩包：$rar"
}

