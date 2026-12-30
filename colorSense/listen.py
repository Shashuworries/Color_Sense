"""Wait for a spoken command with the Windows built-in offline recogniser."""
import subprocess
import sys

MIN_CONFIDENCE = 35   # low, because only three words are possible

SCRIPT = (
    "Add-Type -AssemblyName System.Speech;"
    "$r=New-Object System.Speech.Recognition.SpeechRecognitionEngine;"
    "$c=New-Object System.Speech.Recognition.Choices;"
    "$c.Add([string[]]@('color','repeat','quit'));"
    "$b=New-Object System.Speech.Recognition.GrammarBuilder;"
    "$b.Culture=$r.RecognizerInfo.Culture;$b.Append($c);"
    "$r.LoadGrammar((New-Object System.Speech.Recognition.Grammar($b)));"
    "$r.SetInputToDefaultAudioDevice();"
    "[console]::Beep(900,200);"          # speak after this: the recogniser is ready
    "$x=$r.Recognize([TimeSpan]::FromSeconds(10));"
    "if($x){'{0}|{1}' -f $x.Text,[int](100*$x.Confidence)}"
)


def listen():
    """Return (word, confidence 0-100), ("", 0) for silence, or None if unavailable."""
    if sys.platform != "win32":
        return None
    try:
        done = subprocess.run(["powershell", "-NoProfile", "-Command",
                               "$ErrorActionPreference='Stop';" + SCRIPT],
                              capture_output=True, text=True, check=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    word, _, score = done.stdout.strip().lower().partition("|")
    return word, int(score or 0)
