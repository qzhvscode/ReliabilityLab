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
$algorithmNames = [ordered]@{
    'algorithm-design' = '00-总体算法设计文档'
    '01-JM' = '01-JM模型算法设计文档'
    '02-GO' = '02-GO模型算法设计文档'
    '03-MO' = '03-MO模型算法设计文档'
    '04-ISS' = '04-ISS模型算法设计文档'
    '05-GM11' = '05-GM(1,1)模型算法设计文档'
    '06-ARIMA' = '06-ARIMA模型算法设计文档'
    '07-BP' = '07-BP神经网络算法设计文档'
    '08-SVR' = '08-SVR模型算法设计文档'
    '09-组合模型' = '09-组合模型算法设计文档'
}
$algorithmFiles = @($algorithmNames.Keys)
$figureNames = [ordered]@{
    '01_cumulative' = '01-累计失效数'
    '02_observations' = '02-失效间隔'
    '03_laplace' = '03-Laplace趋势检验'
    '04_running_mean' = '04-失效间隔算术平均'
    'cumulative' = '05-累计失效拟合曲线'
    'intervals' = '06-留出预测对比'
    'rolling_forecasts' = '07-滚动预测对比（全部模型）'
    'key_forecasts' = '08-滚动预测对比（代表模型）'
    'accuracy_bars_print' = '09-五项精度指标对比'
    'rolling_absolute_errors' = '10-滚动预测绝对误差'
    'residuals_print' = '11-预测残差分布'
    'uplot_jm' = '12-u-plot检验-JM'
    'uplot_go' = '13-u-plot检验-GO'
    'uplot_mo' = '14-u-plot检验-MO'
    'uplot_iss' = '15-u-plot检验-ISS'
    'uplot_arima' = '16-u-plot检验-ARIMA'
    'yplot_jm' = '17-y-plot检验-JM'
    'yplot_go' = '18-y-plot检验-GO'
    'yplot_mo' = '19-y-plot检验-MO'
    'yplot_iss' = '20-y-plot检验-ISS'
    'yplot_arima' = '21-y-plot检验-ARIMA'
    'plr' = '22-序列似然比'
    'go_surface' = '23-GO模型似然曲面'
    'profile_go_a' = '24-GO模型参数a剖面似然'
    'profile_go_b' = '25-GO模型参数b剖面似然'
    'profile_jm_n0' = '26-JM模型参数N0剖面似然'
}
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
        Copy-Item -LiteralPath (Join-Path $documents ($stem + $ext)) -Destination (Join-Path $alg ($algorithmNames[$stem] + $ext))
    }
}
foreach ($ext in '.docx','.pdf') {
    Copy-Item -LiteralPath (Join-Path $documents ('report' + $ext)) -Destination (Join-Path $soft ('课程设计报告' + $ext))
}
Copy-Item -LiteralPath (Join-Path $documents 'operation-guide.pdf') -Destination (Join-Path $soft '软件运行说明.pdf')
$zip = Join-Path $artifacts ("source-$sha.zip")
& git -C $root archive --format=zip "--output=$zip" $sha
if ($LASTEXITCODE -ne 0) { throw 'git archive 失败。' }
Expand-Archive -LiteralPath $zip -DestinationPath $source
Remove-Item -LiteralPath $zip
if ($Video) { Copy-Item -LiteralPath $Video -Destination (Join-Path $recording '软件演示视频.mp4') }
Copy-Item -LiteralPath (Join-Path $evidence 'report.html') -Destination (Join-Path $results 'sys1数据集实验报告.html')
Copy-Item -LiteralPath (Join-Path $evidence 'metrics_rolling_strict.csv') -Destination (Join-Path $results 'sys1滚动预测精度指标.csv')
Copy-Item -LiteralPath (Join-Path $evidence 'model_error_details.csv') -Destination (Join-Path $results 'sys1各模型误差分析.csv')
$charts = Join-Path $results '图表'
New-Item -ItemType Directory -Path $charts | Out-Null
foreach ($stem in $figureNames.Keys) {
    Copy-Item -LiteralPath (Join-Path $evidence "figures/$stem.png") -Destination (Join-Path $charts ($figureNames[$stem] + '.png'))
}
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
    '《软件可靠性分析》课程设计提交说明',
    '',
    "学号：$StudentId",
    "姓名：$StudentName",
    '',
    '1_算法设计文档：总体设计一份，九个算法各一份，Word 和 PDF 内容相同。',
    '2_软件系统：课程设计报告（原理、流程图、伪代码、结果分析）、软件运行说明和源码。',
    '3_软件录屏：软件系统演示视频。',
    '4_运行结果：sys1 数据集的完整实验报告、精度指标和图表。',
    '5_开发过程记录：开发流程说明，以及提交、合并请求和分支记录。',
    '',
    '扩展功能见课程设计报告第 8 节，其中的表格注明了各功能在视频中的位置。',
    "源码版本：$sha"
)
if (-not $Video) { Write-Host '验证目录尚无录屏文件。' -ForegroundColor Yellow }
$notes | Set-Content -LiteralPath (Join-Path $target '提交说明.txt') -Encoding utf8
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

