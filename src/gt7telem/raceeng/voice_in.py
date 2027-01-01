"""Ask the engineer things: offline speech recognition on a short, fixed list of phrases.

Windows ships a recogniser (System.Speech) that needs no download and no network. Push to talk starts it for a few
seconds. On other systems there is no recogniser built in, so the keys and buttons for each question are the way to ask.
"""

from __future__ import annotations

import subprocess
import threading

from . import voice_out

PHRASES = {
    "fuel": "fuel", "how much fuel": "fuel", "fuel status": "fuel",
    "how many laps": "laps", "laps left": "laps", "how long to go": "laps",
    "when do I box": "box", "when do I pit": "box", "when is my stop": "box",
    "last lap": "last", "last lap time": "last", "best lap": "best", "best lap time": "best",
    "position": "position", "what position am I": "position", "tyre temps": "tyres", "how are the tyres": "tyres",
    "how is my pace": "pace", "am I on target": "pace", "what should I practise": "practice",
    "what if I box now": "box_now", "should I box now": "box_now",
    "can I stretch one lap": "stretch1", "can I stretch two laps": "stretch2", "can I stretch three laps": "stretch3",
    "what if I stay out": "stay_out", "can I stay out": "stay_out",
    "say again": "repeat", "repeat that": "repeat",
    "mute": "mute", "be quiet": "mute", "radio on": "unmute",
    "yes": "yes", "no": "no", "tyre wear on": "yes", "tyre wear off": "no",
    "I have pitted": "pitted", "I'm boxing": "boxing", "I am boxing": "boxing", "boxing this lap": "boxing", "new tyres": "new_tyres", "new tyres on": "new_tyres",
}
MIN_CONFIDENCE = 0.35


def script(listen_seconds: int = 5) -> str:
    """One recognition per line read from stdin; prints "<confidence> <phrase>" or "0 ". TRACE_WAV replaces the mic."""
    items = ",".join("'" + p.replace("'", "''") + "'" for p in PHRASES)
    return f"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$info = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers() |
    Where-Object {{ $_.Culture.Name -like 'en*' }} | Select-Object -First 1
if (-not $info) {{ [Console]::Out.WriteLine('unavailable'); exit 0 }}
$rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine($info)
$choices = New-Object System.Speech.Recognition.Choices
$choices.Add([string[]]@({items}))
$builder = New-Object System.Speech.Recognition.GrammarBuilder
$builder.Culture = $info.Culture
$builder.Append($choices)
$rec.LoadGrammar((New-Object System.Speech.Recognition.Grammar($builder)))
[Console]::Out.WriteLine('ready')
while (($line = [Console]::In.ReadLine()) -ne $null) {{
  try {{
    if ($env:TRACE_WAV) {{ $rec.SetInputToWaveFile($env:TRACE_WAV) }} else {{ $rec.SetInputToDefaultAudioDevice() }}
    $r = $rec.Recognize([TimeSpan]::FromSeconds({listen_seconds}))
    if ($r) {{ [Console]::Out.WriteLine(([string]::Format([Globalization.CultureInfo]::InvariantCulture, '{{0:0.00}} {{1}}', $r.Confidence, $r.Text))) }}
    else {{ [Console]::Out.WriteLine('0 ') }}
  }} catch {{ [Console]::Out.WriteLine('0 ') }}
}}
"""


def parse(line: str) -> str | None:
    """A reply line -> command, or None."""
    conf, _sep, text = line.strip().partition(" ")
    try:
        ok = float(conf) >= MIN_CONFIDENCE
    except ValueError:
        return None
    return PHRASES.get(text) if ok else None


class Listener:
    """`on_command(cmd)` is called from a background thread."""

    def __init__(self, on_command, command=None):
        self.on_command = on_command
        self._command = command
        self._proc = None
        self._busy = threading.Lock()
        self.available = None      # None until first use

    def listen(self) -> bool:
        """Start listening for one phrase; False if already listening."""
        if not self._busy.acquire(blocking=False):
            return False
        threading.Thread(target=self._once, daemon=True).start()
        return True

    def _once(self):
        try:
            if self._proc is None or self._proc.poll() is not None:
                cmd = self._command or voice_out.powershell_command(script())
                if not cmd:
                    self.available = False
                    return
                self._proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                              stderr=subprocess.DEVNULL, text=True,
                                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                self.available = self._proc.stdout.readline().strip() == "ready"
            if not self.available:
                return
            self._proc.stdin.write("listen\n")
            self._proc.stdin.flush()
            found = parse(self._proc.stdout.readline())
            if found:
                self.on_command(found)
        except Exception:
            self.available = False
        finally:
            self._busy.release()

    def close(self):
        if self._proc is not None:
            try:
                self._proc.kill()
            except Exception:
                pass
