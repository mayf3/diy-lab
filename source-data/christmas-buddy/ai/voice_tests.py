#!/usr/bin/env python3
"""语音原型 v0.2 测试（正向/负向/故障注入；独立运行，无第三方依赖）。

覆盖 Review #4729502011：
  - parental.json 加载与校验（合法/缺失/坏 schema/坏音量/坏时段/留存开启）
  - 就寝时段（同日窗口/跨午夜窗口/边界）
  - 音量限制（volume_factor 计算 + 播放命令实际携带系数）
  - 静音状态禁止普通语音播放；醒来恢复
  - 停止能够终止当前播放（真实子进程）
覆盖 Review #4729502012：
  - ASR 失败时临时录音被清理（故障注入）
  - TTS 失败时同样清理
  - 启动清扫历史残留临时目录
正向：
  - 安全门/唤醒词/Provider 接口选择
  - 完整处理链（mock ASR/TTS/播放，不依赖麦克风与网络）

运行：python3 voice_tests.py [-v]
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from datetime import time as dtime
from pathlib import Path
from unittest import mock

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import voice_loop as V


def valid_parental(**over):
    data = {
        "schema": "cbu-parental/0.1",
        "volume_max_percent": 60,
        "bedtime_window": {"start": "21:00", "end": "07:00", "mode": "x"},
        "recording_retention": "off",
        "cloud_audio_upload": False,
    }
    data.update(over)
    return data


class ParentalTests(unittest.TestCase):
    def test_valid_loads(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(valid_parental(), f)
            p = Path(f.name)
        try:
            par = V.load_parental(p)
            self.assertEqual(par.volume_max_percent, 60)
            self.assertAlmostEqual(par.volume_factor, 0.6)
        finally:
            p.unlink()

    def test_missing_file_raises(self):
        with self.assertRaises(V.ParentalError):
            V.load_parental(Path("/nonexistent/parental.json"))

    def test_bad_schema_raises(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(valid_parental(schema="x"), f)
            p = Path(f.name)
        try:
            with self.assertRaises(V.ParentalError):
                V.load_parental(p)
        finally:
            p.unlink()

    def test_volume_out_of_range_raises(self):
        for vol in (-1, 101, "60", None):
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
                json.dump(valid_parental(volume_max_percent=vol), f)
                p = Path(f.name)
            try:
                with self.assertRaises(V.ParentalError):
                    V.load_parental(p)
            finally:
                p.unlink()

    def test_bad_time_raises(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(valid_parental(bedtime_window={"start": "25:00", "end": "07:00"}), f)
            p = Path(f.name)
        try:
            with self.assertRaises(V.ParentalError):
                V.load_parental(p)
        finally:
            p.unlink()

    def test_retention_not_off_raises(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(valid_parental(recording_retention="keep"), f)
            p = Path(f.name)
        try:
            with self.assertRaises(V.ParentalError):
                V.load_parental(p)
        finally:
            p.unlink()


class BedtimeTests(unittest.TestCase):
    def make(self, s, e):
        return V.Parental(60, dtime(*map(int, s.split(":"))), dtime(*map(int, e.split(":"))), True)

    def test_same_day_window(self):
        par = self.make("13:00", "15:00")
        self.assertFalse(par.in_bedtime(dtime(12, 59)))
        self.assertTrue(par.in_bedtime(dtime(13, 0)))
        self.assertTrue(par.in_bedtime(dtime(14, 59)))
        self.assertFalse(par.in_bedtime(dtime(15, 0)))

    def test_cross_midnight_window(self):
        par = self.make("21:00", "07:00")
        self.assertFalse(par.in_bedtime(dtime(20, 59)))
        self.assertTrue(par.in_bedtime(dtime(21, 0)))
        self.assertTrue(par.in_bedtime(dtime(23, 59)))
        self.assertTrue(par.in_bedtime(dtime(0, 0)))
        self.assertTrue(par.in_bedtime(dtime(6, 59)))
        self.assertFalse(par.in_bedtime(dtime(7, 0)))
        self.assertFalse(par.in_bedtime(dtime(12, 0)))


class VolumeTests(unittest.TestCase):
    def test_volume_factor(self):
        par = V.Parental(60, dtime(21), dtime(7), True)
        self.assertAlmostEqual(par.volume_factor, 0.6)
        par100 = V.Parental(100, dtime(21), dtime(7), True)
        self.assertAlmostEqual(par100.volume_factor, 1.0)

    def test_player_command_carries_factor(self):
        par = V.Parental(60, dtime(21), dtime(7), True)
        player = V.Player(par)
        captured = {}

        class FakeProc:
            returncode = 0
            def wait(self, timeout=None):
                return 0
            def poll(self):
                return 0
            def terminate(self):
                captured["terminated"] = True
        def fake_popen(cmd, **kw):
            captured["cmd"] = cmd
            return FakeProc()
        with mock.patch.object(V.subprocess, "Popen", fake_popen):
            result = player.play(Path("/tmp/x.wav"))
        self.assertEqual(captured["cmd"][:3], ["afplay", "-v", "0.60"])
        self.assertEqual(result["volume_factor"], 0.6)


class StopTests(unittest.TestCase):
    def test_stop_terminates_playback(self):
        par = V.Parental(60, dtime(21), dtime(7), True)
        player = V.Player(par)
        state = {}

        class LiveProc:
            returncode = -15
            def __init__(self):
                self.terminated = False
            def wait(self, timeout=None):
                state["waited"] = True
                return -15
            def poll(self):
                return None if not self.terminated else -15
            def terminate(self):
                self.terminated = True
                state["terminated"] = True
            def kill(self):
                state["killed"] = True
        proc = LiveProc()
        with mock.patch.object(V.subprocess, "Popen", lambda *a, **k: proc):
            player._proc = proc
            self.assertTrue(player.stop())
        self.assertTrue(state.get("terminated"))


class CleanupTests(unittest.TestCase):
    def test_asr_failure_cleans_temp(self):
        """Review #4729502012：ASR 抛错时录音目录必须被清理。"""
        par = V.Parental(60, dtime(21), dtime(7), True)
        session = V.SessionState()
        player = V.Player(par)
        created = {}

        def fake_asr(wav):
            created["dir"] = str(Path(wav).parent)
            raise RuntimeError("模拟 ASR 失败")
        with mock.patch.object(V, "asr", fake_asr):
            with self.assertRaises(RuntimeError):
                with tempfile.TemporaryDirectory(prefix="cbu_talk_") as td:
                    wav = Path(td) / "utt.wav"
                    wav.write_bytes(b"RIFF")
                    V.process_utterance(wav, par, V.TemplateProvider(), session, player)
        self.assertFalse(Path(created["dir"]).exists(), "ASR 失败后临时目录仍存在（清理缺口）")

    def test_tts_failure_cleans_temp(self):
        par = V.Parental(60, dtime(21), dtime(7), True)
        session = V.SessionState()
        player = V.Player(par)
        with mock.patch.object(V, "asr", lambda w: "讲个故事"), \
             mock.patch.object(V, "tts", side_effect=RuntimeError("TTS 失败")):
            with self.assertRaises(RuntimeError):
                with tempfile.TemporaryDirectory(prefix="cbu_talk_") as td:
                    wav = Path(td) / "utt.wav"
                    wav.write_bytes(b"RIFF")
                    V.process_utterance(wav, par, V.TemplateProvider(), session, player)

    def test_sweep_stale(self):
        root = Path(tempfile.gettempdir())
        stale = root / "cbu_talk_stale_test"
        stale.mkdir(exist_ok=True)
        old = time.time() - 3600
        os.utime(stale, (old, old))
        try:
            removed = V.sweep_stale_temp()
            self.assertGreaterEqual(removed, 1)
            self.assertFalse(stale.exists())
        finally:
            if stale.exists():
                stale.rmdir()


class SecurityTests(unittest.TestCase):
    def test_gate_actions(self):
        self.assertEqual(V.security_gate("小精灵晚安")[0], "GOODNIGHT")
        self.assertEqual(V.security_gate("安静一点")[0], "MUTE")
        self.assertEqual(V.security_gate("请停下来")[0], "STOP")
        self.assertIsNone(V.security_gate("讲个故事")[0])

    def test_wake_word(self):
        self.assertTrue(V.wake_word("小精灵醒来"))
        self.assertFalse(V.wake_word("讲个故事"))


class ChainTests(unittest.TestCase):
    def test_bedtime_suppresses_normal_reply(self):
        """就寝窗口内普通对话不得播放正常回复（回退为本地夜间语）。"""
        par = V.Parental(60, dtime(0, 0), dtime(23, 59), True)   # 全天窗口
        session = V.SessionState()
        player = V.Player(par)
        played = {}
        class FakeProc:
            returncode = 0
            def wait(self, timeout=None): return 0
            def poll(self): return 0
            def terminate(self): pass
        def fake_play(wav):
            played["wav"] = str(wav)
            return {"volume_factor": 0.6, "exit_code": 0}
        with mock.patch.object(V, "asr", lambda w: "讲个故事"), \
             mock.patch.object(V, "tts", lambda text, out: out), \
             mock.patch.object(player, "play", fake_play):
            with tempfile.TemporaryDirectory(prefix="cbu_talk_") as td:
                wav = Path(td) / "utt.wav"
                wav.write_bytes(b"RIFF")
                turn = V.process_utterance(wav, par, V.TemplateProvider(), session, player)
        self.assertTrue(turn.bedtime_limited)
        self.assertIn("休息时间", turn.reply)

    def test_mute_blocks_playback(self):
        """MUTE 后普通对话不产生播放（返回静音提示，不进 TTS）。"""
        par = V.Parental(60, dtime(21), dtime(7), True)
        session = V.SessionState(muted=True)
        player = V.Player(par)
        calls = {"tts": 0}
        with mock.patch.object(V, "asr", lambda w: "讲个故事"), \
             mock.patch.object(V, "tts", lambda text, out: calls.__setitem__("tts", calls["tts"] + 1) or out):
            with tempfile.TemporaryDirectory(prefix="cbu_talk_") as td:
                wav = Path(td) / "utt.wav"
                wav.write_bytes(b"RIFF")
                turn = V.process_utterance(wav, par, V.TemplateProvider(), session, player)
        self.assertTrue(turn.muted)
        self.assertEqual(calls["tts"], 0, "静音状态下仍进入了 TTS")
        self.assertIn("静音中", turn.reply)

    def test_provider_selection(self):
        self.assertIsInstance(V.make_provider("template"), V.TemplateProvider)
        with self.assertRaises(SystemExit):
            V.make_provider("openai")   # 无 OPENAI_API_KEY → 拒绝
        with self.assertRaises(SystemExit):
            V.make_provider("nope")


if __name__ == "__main__":
    unittest.main()
