"""GPT-SoVITS HTTP 客户端（v4 用同一套 /tts 接口）。

只负责"把一句日文换成 wav 字节"：
* 情绪 → 参考音（refs/manifest.json），同情绪多条轮流用；
* 参考音的 prompt_text 必须逐字一致，否则音质会崩；
* 返回的必须是 RIFF/WAV，否则视为失败。
"""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
from pathlib import Path

from ..protocol import Sentence
from .manifest import RefAudio, RefTable


class TTSError(RuntimeError):
    pass


class GPTSoVITSClient:
    def __init__(
        self,
        base_url: str,
        refs: RefTable,
        timeout: float = 90.0,
        text_lang: str = "ja",
        sample_steps: int = 16,
        text_split: str = "cut5",
        cache_dir: Path | None = None,
        rotate_refs: bool = False,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.refs = refs
        self.timeout = timeout
        self.text_lang = text_lang
        self.sample_steps = sample_steps
        self.text_split = text_split
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        self.rotate_refs = rotate_refs
        if self.cache_dir is not None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._url = self.base_url + "/tts"

    def synthesize(self, sentence: Sentence) -> bytes:
        ref = self.refs.pick(sentence.emotion, rotate=self.rotate_refs)
        return self.synthesize_with_ref(sentence.ja, ref)

    def _cache_path(self, text: str, ref: RefAudio) -> Path | None:
        if self.cache_dir is None:
            return None
        # 按情绪而不是具体参考音做 key：同情绪轮换参考音时也能命中
        raw = f"{ref.emotion}|{text}|{self.sample_steps}|{self.text_split}"
        digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.wav"

    def synthesize_with_ref(self, text: str, ref: RefAudio) -> bytes:
        cache_path = self._cache_path(text, ref)
        if cache_path is not None and cache_path.exists():
            try:
                return cache_path.read_bytes()
            except OSError:
                pass
        payload = {
            "text": text,
            "text_lang": self.text_lang,
            "ref_audio_path": str(ref.path),
            "prompt_text": ref.text,
            "prompt_lang": ref.lang or self.text_lang,
            "text_split_method": self.text_split,
            "batch_size": 1,
            "media_type": "wav",
            "streaming_mode": False,
            "parallel_infer": True,
            "repetition_penalty": 1.35,
            "sample_steps": self.sample_steps,
        }
        data = self._post(payload)
        if not data.startswith(b"RIFF"):
            raise TTSError("TTS 返回的不是 WAV（检查 media_type 是否为 wav）")
        if cache_path is not None:
            try:
                cache_path.write_bytes(data)
            except OSError:
                pass
        return data

    def _post(self, payload: dict) -> bytes:
        request = urllib.request.Request(
            self._url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise TTSError(f"TTS HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise TTSError(f"TTS 连接失败：{exc.reason}") from exc

    def warmup(self, text: str = "テスト") -> tuple[int, int]:
        """把每条参考音都过一遍，填充服务端缓存。返回 (成功, 失败)。"""

        ok = failed = 0
        for ref in self.refs.all_refs():
            try:
                self.synthesize_with_ref(text, ref)
                ok += 1
            except TTSError:
                failed += 1
        return ok, failed
