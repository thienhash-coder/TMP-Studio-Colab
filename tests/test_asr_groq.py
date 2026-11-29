"""Kiểm thử backend Groq (tmp_studio/asr_groq.py) với HTTP giả lập.

Không cần Groq API key thật, không gọi mạng thật. Chạy từ gốc repo:

    python -m unittest discover -s tests -v

Kiểm thử ffmpeg thật khi cắt audio dài (bỏ qua nếu máy chưa cài ffmpeg).
"""

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.error
import wave
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tmp_studio import asr_groq

# verbose_json mẫu như Groq trả về (words + segments, giờ tính theo giây).
FIXTURE = {
    "text": "你好世界 Hello world",
    "segments": [
        {"id": 0, "start": 1.0, "end": 3.0, "text": "你好世界", "temperature": 0.0,
         "avg_logprob": -0.1, "compression_ratio": 1.2, "no_speech_prob": 0.01},
        {"id": 1, "start": 5.0, "end": 7.0, "text": "Hello world", "temperature": 0.0,
         "avg_logprob": -0.1, "compression_ratio": 1.2, "no_speech_prob": 0.01},
    ],
    "words": [
        {"word": "你", "start": 1.0, "end": 1.4},
        {"word": "好", "start": 1.4, "end": 1.8},
        {"word": "世", "start": 1.8, "end": 2.2},
        {"word": "界", "start": 2.2, "end": 3.0},
        {"word": "Hello", "start": 5.0, "end": 5.6},
        {"word": " world", "start": 5.6, "end": 7.0},
    ],
}

EXPECTED_WORDS = [
    (1.0, 1.4, "你", 0),
    (1.4, 1.8, "好", 0),
    (1.8, 2.2, "世", 0),
    (2.2, 3.0, "界", 2),
    (5.0, 5.6, "Hello", 1),
    (5.6, 7.0, " world", 2),
]


class _FakeResp:
    def __init__(self, payload):
        self._data = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _make_wav(path, seconds):
    import numpy as np
    sr = 16000
    n = int(seconds * sr)
    t = np.arange(n) / sr
    data = (np.sin(2 * np.pi * 440 * t) * 12000).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(data.tobytes())


def _http_error(url, code):
    return urllib.error.HTTPError(
        url, code, "error", None, io.BytesIO(b'{"error": {"message": "test"}}'))


class GroqTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.acfg = {"model": "whisper-large-v3-turbo", "language": "zh",
                     "groq_api_key": "gsk_test_key"}
        env = dict(os.environ)
        env.pop("GROQ_API_KEY", None)
        self._env = mock.patch.dict(os.environ, env, clear=True)
        self._env.start()
        self.addCleanup(self._env.stop)

    def _wav(self, seconds):
        p = self.dir / f"asr_{int(seconds)}s.wav"
        _make_wav(p, seconds)
        return p

    def _mock_urlopen(self, payloads):
        """payloads: 1 dict (trả mọi lần) hoặc list (mỗi lần 1 phần tử / 1 exception)."""
        calls = []

        def fake(req, timeout=None):
            calls.append(req)
            if isinstance(payloads, list):
                item = payloads[len(calls) - 1]
            else:
                item = payloads
            if isinstance(item, Exception):
                raise item
            return _FakeResp(item)

        patcher = mock.patch.object(asr_groq.urllib.request, "urlopen", fake)
        patcher.start()
        self.addCleanup(patcher.stop)
        return calls

    def test_words_and_brk(self):
        calls = self._mock_urlopen(FIXTURE)
        words = asr_groq.transcribe_words_groq(self._wav(30), self.acfg)
        self.assertEqual(words, EXPECTED_WORDS)
        self.assertEqual(len(calls), 1)
        req = calls[0]
        self.assertEqual(req.full_url, asr_groq.GROQ_URL)
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(req.get_header("Authorization"), "Bearer gsk_test_key")
        self.assertIn(b"whisper-large-v3-turbo", req.data)
        self.assertIn(b"timestamp_granularities[]", req.data)
        self.assertIn(b"verbose_json", req.data)
        # Cloudflare truoc API Groq chan User-Agent mac dinh cua Python
        # (loi 1010); request phai gia lam trinh duyet.
        ua = req.get_header("User-agent") or ""
        self.assertIn("Mozilla/5.0", ua)
        self.assertNotIn("Python-urllib", ua)

    def test_segment_end_tolerance(self):
        # Giờ kết thúc từ và đoạn của Groq thật lệch nhau vài chục ms;
        # vẫn phải nhận ra từ cuối đoạn (brk=2), không đòi khớp tuyệt đối.
        payload = json.loads(json.dumps(FIXTURE))
        payload["segments"][0]["end"] = 3.02
        payload["segments"][1]["end"] = 7.03
        self._mock_urlopen(payload)
        words = asr_groq.transcribe_words_groq(self._wav(30), self.acfg)
        self.assertEqual(words, EXPECTED_WORDS)

    def test_local_model_name_mapped(self):
        # Config that luu ten ngan "large-v3-turbo" (mac dinh cua config.py);
        # backend phai doi sang ten day du cua Groq API chu khong bao loi.
        calls = self._mock_urlopen(FIXTURE)
        acfg = dict(self.acfg, model="large-v3-turbo")
        words = asr_groq.transcribe_words_groq(self._wav(30), acfg)
        self.assertEqual(words, EXPECTED_WORDS)
        self.assertIn(b"whisper-large-v3-turbo", calls[0].data)
        self.assertNotIn(b"model\r\n\r\nlarge-v3-turbo\r\n", calls[0].data)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg chưa cài")
    def test_chunking_offsets(self):
        """Audio 650s -> 2 đoạn (0s, 600s); giờ từng từ cộng đúng giờ bắt đầu đoạn."""
        calls = self._mock_urlopen(FIXTURE)
        words = asr_groq.transcribe_words_groq(self._wav(650), self.acfg)
        self.assertEqual(len(calls), 2)
        for req in calls:
            self.assertLess(len(req.data), 25 * 1024 * 1024)  # mỗi request < 25 MB
        self.assertEqual(len(words), 12)
        self.assertEqual(words[:6], EXPECTED_WORDS)
        shifted = [(round(s + 600, 3), round(e + 600, 3), w, b)
                   for s, e, w, b in EXPECTED_WORDS]
        self.assertEqual(words[6:], shifted)

    def test_missing_key_falls_back_to_local(self):
        # Không có key (config lẫn env) thì rơi về faster-whisper local,
        # không gọi HTTP Groq, không báo lỗi dừng job.
        sentinel = [(0.0, 1.0, "你好", 2)]
        no_http = mock.patch.object(
            asr_groq.urllib.request, "urlopen",
            side_effect=AssertionError("không được gọi Groq khi chưa có key"))
        with (no_http,
              mock.patch("tmp_studio.asr.transcribe_words",
                         return_value=sentinel) as local):
            words = asr_groq.transcribe_words_groq(
                self._wav(10), {"model": "whisper-large-v3-turbo", "language": "zh"})
        local.assert_called_once()
        self.assertEqual(words, sentinel)

    def test_env_key_used(self):
        with mock.patch.dict(os.environ, {"GROQ_API_KEY": "gsk_env_key"}):
            calls = self._mock_urlopen(FIXTURE)
            asr_groq.transcribe_words_groq(self._wav(10), {"model": "whisper-large-v3-turbo"})
        self.assertEqual(calls[0].get_header("Authorization"), "Bearer gsk_env_key")

    def test_retry_on_429(self):
        calls = self._mock_urlopen([
            _http_error(asr_groq.GROQ_URL, 429),
            _http_error(asr_groq.GROQ_URL, 429),
            FIXTURE,
        ])
        sleeps = []
        with mock.patch.object(asr_groq.time, "sleep", sleeps.append):
            words = asr_groq.transcribe_words_groq(self._wav(10), self.acfg)
        self.assertEqual(len(calls), 3)
        self.assertEqual(sleeps, [1, 2])  # backoff 2^0, 2^1
        self.assertEqual(words, EXPECTED_WORDS)

    def test_401_no_retry(self):
        calls = self._mock_urlopen([_http_error(asr_groq.GROQ_URL, 401)])
        with self.assertRaisesRegex(RuntimeError, "không đúng"):
            asr_groq.transcribe_words_groq(self._wav(10), self.acfg)
        self.assertEqual(len(calls), 1)

    def test_bad_model(self):
        acfg = dict(self.acfg, model="tiny")
        with self.assertRaisesRegex(RuntimeError, "whisper-large-v3-turbo"):
            asr_groq.transcribe_words_groq(self._wav(10), acfg)

    def test_no_words_fallback_spread(self):
        payload = {"segments": [
            {"start": 0.0, "end": 2.0, "text": "你好"},
            {"start": 3.0, "end": 5.0, "text": "世界"},
        ]}
        self._mock_urlopen(payload)
        words = asr_groq.transcribe_words_groq(self._wav(10), self.acfg)
        self.assertTrue(words)
        self.assertEqual(words[0][2], "你")
        self.assertEqual(words[-1][3], 2)  # từ cuối đoạn cuối có brk=2

    def test_available(self):
        self.assertTrue(asr_groq.available(self.acfg))
        self.assertFalse(asr_groq.available({}))


if __name__ == "__main__":
    unittest.main()
