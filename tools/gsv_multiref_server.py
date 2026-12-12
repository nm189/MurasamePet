#!/usr/bin/env python3
"""GPT-SoVITS 多参考音缓存服务（在 GPT-SoVITS 的 Python 环境里运行）。

为什么需要它：官方 `api_v2.py` 只有一个 `prompt_cache`，每换一次参考音就要
重新算 HuBERT 语义 + SV 嵌入，情绪切换会变慢。这个服务按参考音路径缓存
prompt 特征，切换几乎零成本。

用法（在 GPT-SoVITS 目录、用它自己的 python）：

    python tools/gsv_multiref_server.py \
        --gsv-root D:/GPT-SoVITS-v2pro-20250604/GPT-SoVITS-v2pro-20250604 \
        --config GPT_SoVITS/configs/tts_infer_v4_murasame.yaml \
        --port 9880

接口与 api_v2 兼容：
    POST /tts      JSON，返回 wav
    GET  /health   {"ok": true, "cached_refs": n}
    POST /warmup   {"ref_audio_paths": [...], "text": "テスト"}

注意：本文件未在本机验证（本机没有 torch / v4 权重），首次运行请先 /health
和一条短句，确认能出声再接入桌宠。
"""

from __future__ import annotations

import argparse
import copy
import io
import json
import os
import sys
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DEFAULTS = {
    "text_lang": "ja",
    "prompt_lang": "ja",
    "text_split_method": "cut5",
    "batch_size": 1,
    "parallel_infer": True,
    "repetition_penalty": 1.35,
    "sample_steps": 32,
}


def import_tts(gsv_root: Path):
    sys.path.insert(0, str(gsv_root))
    sys.path.insert(0, str(gsv_root / "GPT_SoVITS"))
    from GPT_SoVITS.TTS_infer_pack.TTS import TTS, TTS_Config  # noqa: WPS433

    return TTS, TTS_Config


class Cache:
    def __init__(self, pipeline) -> None:
        self.pipeline = pipeline
        self.entries: dict[str, dict] = {}
        self.lock = threading.Lock()

    def use(self, ref_audio_path: str) -> None:
        key = str(Path(ref_audio_path).resolve())
        cached = self.entries.get(key)
        if cached is None:
            self.pipeline.set_ref_audio(str(ref_audio_path))
            # 直接保存同一个 dict 对象：run() 会就地补上 prompt_text 特征
            self.entries[key] = self.pipeline.prompt_cache
        else:
            self.pipeline.prompt_cache = copy.copy(cached)

    def prewarm(self, ref_audio_path: str) -> None:
        """只算参考音特征（HuBERT + SV），不合成。"""

        with self.lock:
            self.use(str(ref_audio_path))

    def synthesize(self, payload: dict) -> bytes:
        with self.lock:
            self.use(str(payload["ref_audio_path"]))
            inputs = {**DEFAULTS, **payload}
            rate = 32000
            chunks = []
            for sample_rate, audio in self.pipeline.run(inputs):
                rate = sample_rate
                chunks.append(audio)
            if not chunks:
                raise RuntimeError("没有生成音频")
            import numpy as np

            audio = np.concatenate(chunks)
            buffer = io.BytesIO()
            with wave.open(buffer, "wb") as handle:
                handle.setnchannels(1)
                handle.setsampwidth(2)
                handle.setframerate(rate)
                handle.writeframes(audio.astype("int16").tobytes())
            return buffer.getvalue()


def build_handler(cache: Cache):
    class Handler(BaseHTTPRequestHandler):
        server_version = "GSVMultiRef/0.1"

        def _json(self, status: int, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/health":
                self._json(200, {"ok": True, "cached_refs": len(cache.entries)})
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            try:
                payload = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError:
                self._json(400, {"error": "invalid json"})
                return

            if self.path == "/health":
                self._json(200, {"ok": True, "cached_refs": len(cache.entries)})
                return

            if self.path == "/warmup":
                paths = payload.get("ref_audio_paths") or []
                ok = failed = 0
                for path in paths:
                    try:
                        cache.prewarm(path)
                        ok += 1
                    except Exception:
                        failed += 1
                self._json(200, {"ok": failed == 0, "warmed": ok, "failed": failed, "cached_refs": len(cache.entries)})
                return

            if self.path == "/tts":
                try:
                    data = cache.synthesize(payload)
                except Exception as exc:  # 返回明确错误，避免客户端一直等
                    self._json(500, {"error": f"{type(exc).__name__}: {exc}"})
                    return
                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

            self._json(404, {"error": "not found"})

        def log_message(self, fmt: str, *args) -> None:
            sys.stderr.write("[gsv] " + (fmt % args) + "\n")

    return Handler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GPT-SoVITS 多参考音缓存服务")
    parser.add_argument("--gsv-root", default=os.environ.get("GSV_ROOT", ""), help="GPT-SoVITS 仓库根目录")
    parser.add_argument("--config", default="GPT_SoVITS/configs/tts_infer.yaml", help="tts_infer yaml（v4）")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9880)
    args = parser.parse_args(argv)

    if not args.gsv_root:
        print("需要 --gsv-root 或环境变量 GSV_ROOT", file=sys.stderr)
        return 2
    root = Path(args.gsv_root).resolve()
    TTS, TTS_Config = import_tts(root)

    config = TTS_Config(str(root / args.config))
    print(f"[gsv] 版本={config.version} | 设备={config.device}")
    pipeline = TTS(config)
    cache = Cache(pipeline)

    server = ThreadingHTTPServer((args.host, args.port), build_handler(cache))
    print(f"[gsv] 监听 http://{args.host}:{args.port} （多参考音缓存已启用）")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
