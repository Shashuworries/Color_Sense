"""Speak a sentence with the operating system's own offline voice."""
import os
import shutil
import subprocess
import sys


def speak(text, lang="en"):
    """Return True if the sentence was spoken, False if no voice is available."""
    env = dict(os.environ, SPEAK_TEXT=text, SPEAK_LANG=lang)   # passed as data, never as part of a command
    if sys.platform == "win32":
        script = ("Add-Type -AssemblyName System.Speech;"
                  "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
                  "$v=$s.GetInstalledVoices()|?{$_.VoiceInfo.Culture.Name -like ($env:SPEAK_LANG+'*')}"
                  "|select -First 1;"
                  "if($v){$s.SelectVoice($v.VoiceInfo.Name)}elseif($env:SPEAK_LANG -ne 'en'){exit 1};"
                  "$s.Speak($env:SPEAK_TEXT)")
        command = ["powershell", "-NoProfile", "-Command", script]
    else:
        tool = shutil.which("say" if sys.platform == "darwin" else "espeak-ng") or shutil.which("espeak")
        if not tool:
            return False
        voice = []
        if lang == "hi":
            voice = ["-v", "Lekha" if sys.platform == "darwin" else "hi"]
        command = [tool, *voice, text]
    try:
        subprocess.run(command, env=env, check=True, capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return False
    return True
