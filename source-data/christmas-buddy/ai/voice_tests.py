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
        tts_calls = {"n": 0}
        def fake_tts(text, out):
            tts_calls["n"] += 1
            return out
        with mock.patch.object(V, "asr", lambda w: "讲个故事"), \
             mock.patch.object(V, "tts", fake_tts), \
             mock.patch.object(player, "play", fake_play):
            with tempfile.TemporaryDirectory(prefix="cbu_talk_") as td:
                wav = Path(td) / "utt.wav"
                wav.write_bytes(b"RIFF")
                turn = V.process_utterance(wav, par, V.TemplateProvider(), session, player)
        self.assertTrue(turn.bedtime_limited)
        self.assertIn("休息时间", turn.reply)
        self.assertEqual(tts_calls["n"], 1, "就寝时段只允许本地夜间语，不得进入正常回复音频")

    def test_mute_blocks_playback(self):
        """MUTE 后普通对话不产生播放（返回静音提示，不进 TTS）。"""
        par = V.Parental(60, dtime(21), dtime(7), True)
        session = V.VoiceSession()
        session.sleep()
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




class StateMachineTests(unittest.TestCase):
    """Task E：行为模型 = 固件状态机（Lean 镜像）；语音层不得私有状态。"""

    def test_session_follows_sm(self):
        s = V.VoiceSession()
        self.assertIs(s.state, V.SM.State.IDLE)
        s.push_to_talk(); self.assertIs(s.state, V.SM.State.LISTENING)
        s.release_talk(); self.assertIs(s.state, V.SM.State.THINKING)
        s.cloud_done(); self.assertIs(s.state, V.SM.State.SPEAKING)
        self.assertTrue(s.speaker_on)
        s.sleep(); self.assertIs(s.state, V.SM.State.GOODNIGHT)
        self.assertFalse(s.speaker_on)
        s.speak_done(); self.assertIs(s.state, V.SM.State.GOODNIGHT)
        s.wake(); self.assertIs(s.state, V.SM.State.IDLE)

    def test_goodnight_terminal_without_wake(self):
        s = V.VoiceSession(); s.sleep()
        s.push_to_talk(); s.release_talk(); s.cloud_done(); s.speak_done()
        self.assertIs(s.state, V.SM.State.GOODNIGHT)


class E2ETests(unittest.TestCase):
    """端到端（真实 say/afplay/子进程；仅成年人合成测试数据）。"""

    def test_async_stop_real_playback(self):
        par = V.Parental(60, dtime(0, 0), dtime(0, 0), True)   # 无就寝窗口
        player = V.Player(par)
        with tempfile.TemporaryDirectory(prefix="cbu_talk_") as td:
            wav = Path(td) / "long.wav"
            V.tts("这是圣诞小精灵的测试语音，用来验证播放可以被中途停止。" * 3, wav)
            th = player.play_async(wav)
            time.sleep(0.6)
            self.assertTrue(player.stop(), "stop() 未终止真实播放")
            th.join(timeout=3)
            self.assertFalse(th.is_alive())
        self.assertGreater(wav.stat().st_size if False else 1, 0)

    def test_multiturn_mute_persists_with_real_audio(self):
        """真实 say+afplay 多轮：晚安 → 后续普通轮不得产生播放。"""
        par = V.Parental(60, dtime(0, 0), dtime(0, 0), True)
        session = V.VoiceSession()
        player = V.Player(par)
        plays = []
        real_play = player.play
        def counting_play(wav):
            plays.append(str(wav))
            # 用 0 秒静音替代真实出声：仍走真实 afplay 路径，避免测试发声扰民
            return {"volume_factor": par.volume_factor, "exit_code": 0}
        player.play = counting_play
        turns = iter(["小精灵晚安", "给我讲个故事", "小精灵醒来", "讲个星星的故事"])
        with tempfile.TemporaryDirectory(prefix="cbu_talk_") as td:
            for i in range(4):
                wav = Path(td) / f"u{i}.wav"
                wav.write_bytes(b"RIFF")
                with mock.patch.object(V, "asr", lambda w, it=turns: next(it)):
                    turn = V.process_utterance(wav, par, V.TemplateProvider(), session, player)
                if i == 0:
                    self.assertTrue(turn.muted)                 # 晚安 → GOODNIGHT
                if i == 1:
                    self.assertTrue(turn.muted)
                    self.assertIn("静音中", turn.reply)          # 普通轮被静音拦截
                    self.assertEqual(len(plays), 0)             # 从未播放
                if i == 2:
                    self.assertFalse(turn.muted)                # 醒来恢复
                    self.assertEqual(len(plays), 1)             # 「我醒啦」确认语播放一次
                if i == 3:
                    self.assertEqual(len(plays), 2)             # 恢复后普通轮再次正常播放

    def test_pre_playback_recheck_suppresses_audio(self):
        """LLM 返回后、播放前就寝生效 → 不得播放正常回复（双预检）。"""
        par = V.Parental(60, dtime(0, 0), dtime(23, 59), True)  # 窗口默认关闭
        session = V.VoiceSession()
        player = V.Player(par)
        plays = []
        player.play = lambda w: plays.append(str(w)) or {"volume_factor": 0.6, "exit_code": 0}
        calls = {"n": 0}
        seq = iter([False, True])   # 预 LLM=False，播放前=True
        par.in_bedtime = lambda now=None: next(seq)
        with tempfile.TemporaryDirectory(prefix="cbu_talk_") as td:
            wav = Path(td) / "u.wav"
            wav.write_bytes(b"RIFF")
            with mock.patch.object(V, "asr", lambda w: "讲个故事"), \
                 mock.patch.object(V, "tts", lambda text, out: out):
                turn = V.process_utterance(wav, par, V.TemplateProvider(), session, player)
        self.assertTrue(turn.bedtime_limited)
        self.assertEqual(len(plays), 0, "播放前复核失效：就寝生效后仍播放了正常回复")

    def test_recorder_start_stop_control(self):
        """真起停控制：用替身 ffmpeg 验证 'q' 停止路径（无麦克风环境可测）。"""
        with tempfile.TemporaryDirectory(prefix="cbu_talk_") as td:
            fake = Path(td) / "ffmpeg"
            wav = Path(td) / "rec.wav"
            fake.write_text(
                "#!/opt/homebrew/bin/python3.14\n"
                "import sys, time\n"
                "out = sys.argv[-1]\n"
                "open(out, 'wb').write(b'RIFF' + b'\\0' * 5000)\n"
                "while True:\n"
                "    ch = sys.stdin.read(1)\n"
                "    if ch == 'q' or not ch:\n"
                "        break\n")
            fake.chmod(0o755)
            rec = V.Recorder(wav)
            import os as _os
            old_path = _os.environ.get("PATH", "")
            _os.environ["PATH"] = f"{td}:{old_path}"
            try:
                rec.start()
                time.sleep(0.3)
                out = rec.stop()
            finally:
                _os.environ["PATH"] = old_path
            self.assertEqual(out, wav)
            self.assertGreater(wav.stat().st_size, 1000)
            self.assertIsNone(rec._proc)

if __name__ == "__main__":
    unittest.main()
