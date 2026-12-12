param(
    [switch]$Mock
)

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$gsv = "D:\GPT-SoVITS-v2pro-20250604\GPT-SoVITS-v2pro-20250604"
$port = 9880

$listening = (Test-NetConnection -ComputerName 127.0.0.1 -Port $port -WarningAction SilentlyContinue).TcpTestSucceeded
if (-not $listening) {
    $exe = Join-Path $gsv "runtime\python.exe"
    if (-not (Test-Path $exe)) {
        Write-Host "找不到 GPT-SoVITS runtime：$exe"
        Write-Host "可以先用 start_all_mock.bat 启动（没有语音）。"
        Read-Host "按回车退出"
        exit 1
    }
    Write-Host "启动 GPT-SoVITS（9880）..."
    Start-Process -FilePath $exe -ArgumentList @(
        "api_v2.py", "-a", "127.0.0.1", "-p", "$port",
        "-c", "GPT_SoVITS/configs/tts_infer_v4_murasame.yaml"
    ) -WorkingDirectory $gsv

    Write-Host "等待 TTS 加载（最多 120 秒）..."
    for ($i = 0; $i -lt 120; $i++) {
        if ((Test-NetConnection -ComputerName 127.0.0.1 -Port $port -WarningAction SilentlyContinue).TcpTestSucceeded) { break }
        Start-Sleep -Seconds 1
    }
}

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host "找不到 .venv，请先创建虚拟环境。"
    Read-Host "按回车退出"
    exit 1
}

$arguments = @("-m", "murasame", "--gui")
if ($Mock -or -not $env:DEEPSEEK_API_KEY) {
    $arguments += "--mock"
    Write-Host "未检测到 DEEPSEEK_API_KEY，先以 Mock 模式启动；可在设置里填 Key。"
}

$env:Path = "$root\tools;$env:Path"
Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $root
