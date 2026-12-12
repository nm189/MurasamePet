# 启动 GPT-SoVITS v4 的 TTS 服务（桌宠要说话时先跑这个）。
#
# 用法：
#   powershell -ExecutionPolicy Bypass -File tools/start_tts.ps1
#   powershell -ExecutionPolicy Bypass -File tools/start_tts.ps1 -Port 9880

param(
    [string]$GsvRoot = "D:\GPT-SoVITS-v2pro-20250604\GPT-SoVITS-v2pro-20250604",
    [string]$Config = "GPT_SoVITS/configs/tts_infer_v4_murasame.yaml",
    [int]$Port = 9880
)

$python = Join-Path $GsvRoot "runtime\python.exe"
if (-not (Test-Path $python)) {
    Write-Error "找不到 GPT-SoVITS 的 runtime：$python"
    exit 1
}
if (-not (Test-Path (Join-Path $GsvRoot $Config))) {
    Write-Error "找不到配置：$Config"
    exit 1
}

Set-Location $GsvRoot
Write-Host "启动 GPT-SoVITS v4：http://127.0.0.1:$Port"
& $python api_v2.py -a 127.0.0.1 -p $Port -c $Config
