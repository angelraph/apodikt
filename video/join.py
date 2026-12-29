"""Put the filmed scenes, the voice and the captions together."""
import json
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

RATE = 48000
script = json.loads(Path("video/script.json").read_text(encoding="utf8"))
info = {s: json.loads(Path(f"film/{s}.json").read_text()) for s in script}
sound = np.zeros(int(sum(i["seconds"] for i in info.values()) * RATE) + RATE)
vtt, words, start = ["WEBVTT", ""], [], 0.0


def stamp(t: float) -> str:
    return f"{int(t // 3600):02}:{int(t // 60) % 60:02}:{t % 60:06.3f}"


for scene, i in info.items():
    words.append(f"[{int(start // 60)}:{int(start % 60):02}] " + " ".join(script[scene]))
    for h in i["heard"]:
        wave, rate = sf.read(f"voice/{h['file']}")
        wave = np.interp(np.arange(int(len(wave) * RATE / rate)) * rate / RATE, np.arange(len(wave)), wave)
        at = int((start + h["at"]) * RATE)
        sound[at:at + len(wave)] += wave
    for c in i["cues"]:
        vtt += [f"{stamp(start + c['from'])} --> {stamp(start + c['to'])}", c["text"], ""]
    start += i["seconds"]
sf.write("film/voice.wav", sound[:int(start * RATE)], RATE)
Path("film/list.txt").write_text("".join(f"file '{s}.mp4'\n" for s in script))
Path("film/apodikt-demo.vtt").write_text("\n".join(vtt), encoding="utf8")
Path("film/transcript.txt").write_text("\n\n".join(words), encoding="utf8")
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-i", "film/list.txt", "-i", "film/voice.wav", "-c:v", "libx264", "-preset", "slow",
                "-crf", "19",
                "-pix_fmt", "yuv420p", "-af", "highpass=f=70,loudnorm=I=-15:TP=-1.5:LRA=9",
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "film/apodikt-demo.mp4"], check=True)
print(f"{start:.1f} seconds")
