"""The most natural free offline voice on this machine, one line at a time.

Order of preference: Piper (neural, if you installed it and put a voice model in <data folder>/voices), the Windows
OneCore voices, macOS `say`, then whatever voice.py finds. Speaker never overlaps itself: it is `speaking` until the
audio has finished.
"""

from __future__ import annotations

import base64
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from ..look import units
from ..sound import voice

# Reads base64 UTF-8 lines on stdin, speaks each with a OneCore voice (SAPI if that fails), answers "done".
WINDOWS_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$onecore = $false
try {
  Add-Type -AssemblyName System.Runtime.WindowsRuntime
  [void][Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
  $asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
  $synth = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
  $voices = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices
  $pick = $null
  foreach ($n in @($env:TRACE_VOICE, 'Natural', 'Mark', 'Ryan', 'George', 'David')) {
    if ($n -and -not $pick) { $pick = $voices | Where-Object { $_.DisplayName -like "*$n*" -and $_.Language -like 'en*' } | Select-Object -First 1 }
  }
  if ($pick) { $synth.Voice = $pick }
  if ($env:TRACE_RATE) { $synth.Options.SpeakingRate = [double]::Parse($env:TRACE_RATE, [Globalization.CultureInfo]::InvariantCulture) }
  if ($env:TRACE_VOLUME) { $synth.Options.AudioVolume = [double]::Parse($env:TRACE_VOLUME, [Globalization.CultureInfo]::InvariantCulture) }
  $onecore = $true
} catch { }
Add-Type -AssemblyName System.Speech
$sapi = New-Object System.Speech.Synthesis.SpeechSynthesizer
$sapi.Rate = 1
if ($env:TRACE_RATE) { $sapi.Rate = [int][math]::Max(-10, [math]::Min(10, ([double]::Parse($env:TRACE_RATE, [Globalization.CultureInfo]::InvariantCulture) - 1) * 10 + 1)) }
if ($env:TRACE_VOLUME) { $sapi.Volume = [int](100 * [double]::Parse($env:TRACE_VOLUME, [Globalization.CultureInfo]::InvariantCulture)) }
[Console]::Out.WriteLine('ready ' + $(if ($onecore) { $synth.Voice.DisplayName } else { $sapi.Voice.Name }))
while (($line = [Console]::In.ReadLine()) -ne $null) {
  try {
    $text = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($line))
    if ($onecore) {
      $op = $synth.SynthesizeTextToStreamAsync($text)
      $task = $asTask.MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream]).Invoke($null, @($op))
      $task.Wait()
      $net = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($task.Result)
      if ($env:TRACE_VOICE_WAV) {
        $f = [System.IO.File]::Create($env:TRACE_VOICE_WAV); $net.CopyTo($f); $f.Close()
      } else { (New-Object System.Media.SoundPlayer($net)).PlaySync() }
    } else {
      if ($env:TRACE_VOICE_WAV) { $sapi.SetOutputToWaveFile($env:TRACE_VOICE_WAV); $sapi.Speak($text); $sapi.SetOutputToNull() }
      else { $sapi.Speak($text) }
    }
    [Console]::Out.WriteLine('done')
  } catch { [Console]::Out.WriteLine('error ' + $_.Exception.Message) }
}
"""


LIST_SCRIPT = r"""
[void][Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
[Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object { $_.Language -like 'en*' } | ForEach-Object { [Console]::Out.WriteLine($_.DisplayName) }
"""


def windows_voices(run=subprocess.run) -> list:
    """English voices installed in Windows, [] anywhere else."""
    cmd = powershell_command(LIST_SCRIPT) if sys.platform.startswith("win") else None
    if not cmd:
        return []
    try:
        out = run(cmd, capture_output=True, text=True, timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [x.strip() for x in out.splitlines() if x.strip()]


def system_voices(run=subprocess.run, platform: str = sys.platform, which=shutil.which) -> list:
    """The English voices this computer has: Windows, macOS or Linux."""
    if platform.startswith("win"):
        return windows_voices(run)
    cmd = voice.list_command(platform, which)
    if not cmd:
        return []
    try:
        out = run(cmd, capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return voice.english_voices(cmd, out)


def voice_env(name="", speed=1.0, volume=1.0) -> dict:
    return {**os.environ, **({"TRACE_VOICE": name} if name else {}), "TRACE_RATE": f"{min(2.0, max(0.5, speed)):.2f}",
            "TRACE_VOLUME": f"{min(1.0, max(0.0, volume)):.2f}"}


def powershell_command(script: str, which=shutil.which) -> list | None:
    """Windows PowerShell 5.1 (the one that can load the Windows speech types)."""
    exe = which("powershell")
    if not exe:
        return None
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    return [exe, "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-EncodedCommand", encoded]


def piper_voice(folder: Path, which=shutil.which):
    """(piper executable, model) or None."""
    exe = which("piper")
    models = sorted(folder.glob("*.onnx")) if folder.is_dir() else []
    return (exe, models[0]) if exe and models else None


class _PowerShellVoice:
    def __init__(self, command, env=None):
        self.proc = subprocess.Popen(command, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        first = self.proc.stdout.readline().strip()
        if not first.startswith("ready"):
            raise RuntimeError("no Windows voice")
        self.name = first[6:]

    def say(self, text):
        self.proc.stdin.write(base64.b64encode(text.encode("utf-8")).decode("ascii") + "\n")
        self.proc.stdin.flush()
        reply = self.proc.stdout.readline().strip()
        if reply != "done":
            raise RuntimeError(reply or "voice stopped")

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


def quieter(path, volume: float):
    """Scale a 16-bit wav in place (the Windows player has no volume of its own)."""
    import wave

    import numpy as np
    with wave.open(path, "rb") as w:
        params, data = w.getparams(), w.readframes(w.getnframes())
    if params.sampwidth != 2:
        return
    data = (np.frombuffer(data, dtype="<i2") * max(0.0, min(1.0, volume))).astype("<i2").tobytes()
    with wave.open(path, "wb") as w:
        w.setparams(params)
        w.writeframes(data)


class _PiperVoice:
    def __init__(self, exe, model, speed=1.0, volume=1.0):
        self.speed, self.volume = speed, volume
        self.exe, self.model, self.name = exe, model, f"Piper {model.stem}"

    def say(self, text):
        fd, wav = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        try:
            subprocess.run([self.exe, "--model", str(self.model), "--length_scale", f"{1.0 / self.speed:.2f}", "--output_file", wav], input=text.encode("utf-8"),
                           check=True, capture_output=True, timeout=30)
            if self.volume < 0.995:
                quieter(wav, self.volume)
            if sys.platform.startswith("win"):
                import winsound
                winsound.PlaySound(wav, winsound.SND_FILENAME)
            else:
                player = next(p for p in ("afplay", "paplay", "aplay") if shutil.which(p))
                subprocess.run([player, wav], check=True, capture_output=True)
        finally:
            os.unlink(wav)

    def close(self):
        pass


class _SystemVoice:
    """macOS `say` or Linux spd-say / espeak, with the chosen voice, speed and volume."""
    name = "system voice"

    def __init__(self, name: str = "", speed: float = 1.0, volume: float = 1.0, run=subprocess.run, platform: str = sys.platform, which=shutil.which):
        self.how, self.run, self.platform, self.which = (name, speed, volume), run, platform, which

    def say(self, text):
        name, speed, volume = self.how
        for want in dict.fromkeys((name, "")):       # a voice that has been removed since: the usual one
            cmd = None if self.platform.startswith("win") else voice.voice_command(self.platform, text, self.which, want, speed, volume, wait=True)
            if cmd is None:
                break
            if self.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=voice.child_env()).returncode == 0:
                return
        voice.speak(text, threaded=False)

    def close(self):
        pass


def open_backend(voices_dir: Path | None = None, platform: str = sys.platform, name: str = "", speed: float = 1.0, volume: float = 1.0):
    if voices_dir is not None:
        found = piper_voice(voices_dir)
        if found:
            return _PiperVoice(*found, speed, volume)
    if platform.startswith("win"):
        cmd = powershell_command(WINDOWS_SCRIPT)
        if cmd:
            try:
                return _PowerShellVoice(cmd, voice_env(name, speed, volume))
            except Exception:
                pass
    return _SystemVoice(name, speed, volume)


_REOPEN = object()
_PREVIEW = object()


def _how(name, speed, volume) -> tuple:
    return name, min(2.0, max(0.5, speed)), min(1.0, max(0.0, volume))


class Speaker:
    def __init__(self, voices_dir: Path | None = None, backend_factory=None):
        self._how = ("", 1.0, 1.0)       # voice name, speed, volume
        self._factory = backend_factory or (lambda: open_backend(voices_dir, sys.platform, *self._how))
        self._q: queue.Queue = queue.Queue()
        self._pending = 0
        self._sample = None              # (text, how) of the test line being said or about to be
        self._sample_waiting = False
        self._lock = threading.Lock()
        self.name = ""
        self._thread = threading.Thread(target=self._work, daemon=True)
        self._thread.start()

    @property
    def speaking(self) -> bool:
        return self._pending > 0

    def set_voice(self, name: str = "", speed: float = 1.0, volume: float = 1.0):
        """Used from the next line on."""
        how = _how(name, speed, volume)
        if how != self._how:
            self._how = how
            self._q.put(_REOPEN)

    def say(self, text: str):
        with self._lock:
            self._pending += 1
        self._q.put(units.text(text))

    def preview(self, text: str, name: str = "", speed: float = 1.0, volume: float = 1.0):
        """A test line. The same one again while it's being said does nothing; a different one is said next, and only the
        latest of those."""
        want = (text, _how(name, speed, volume))
        with self._lock:
            if want == self._sample:
                return
            self._sample = want
            if self._sample_waiting:
                return
            self._sample_waiting = True
            self._pending += 1
        self._q.put(_PREVIEW)

    def close(self):
        self._q.put(None)
        self._thread.join(timeout=10)

    def _work(self):
        backend = None
        while True:
            text = self._q.get()
            if text is None:
                break
            if text is _REOPEN:
                if backend is not None:
                    backend.close()
                backend = None
                continue
            sample = None
            if text is _PREVIEW:
                with self._lock:
                    sample, self._sample_waiting = self._sample, False
                text, how = sample
                if how != self._how:
                    self._how = how
                    if backend is not None:
                        backend.close()
                    backend = None
            try:
                if backend is None:
                    backend = self._factory()
                    self.name = backend.name
                backend.say(text)
            except Exception:
                backend = _SystemVoice()
                try:
                    backend.say(text)
                except Exception:
                    pass
            finally:
                with self._lock:
                    self._pending -= 1
                    if sample is not None and self._sample is sample:
                        self._sample = None
        if backend is not None:
            backend.close()
