"""Speak the script with Kokoro, a free and open AI voice. One sound file per line."""
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from kokoro import KPipeline

RATE = 24000
SAY = {"Apodikt": "[Apodikt](/ˌæpədˈɪkt/)", "Bittensor": "[Bittensor](/bˈɪtˌɛnsəɹ/)"}

out = Path("voice")
out.mkdir(exist_ok=True)
script = json.loads(Path("video/script.json").read_text(encoding="utf8"))
speaker, speed = (sys.argv[1:] + ["af_heart", "0.96"][len(sys.argv) - 1:])[:2]
pipe = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
length: dict[str, list[float]] = {}
for scene, lines in script.items():
    for i, line in enumerate(lines):
        for word, sound in SAY.items():
            line = line.replace(word, sound)
        wave = np.concatenate([np.asarray(r.audio) for r in pipe(line, voice=speaker, speed=float(speed))])
        loud = np.flatnonzero(np.abs(wave) > 0.01)
        wave = wave[max(0, loud[0] - 480):loud[-1] + 2400]  # no dead air at either end
        sf.write(out / f"{scene}-{i}.wav", wave, RATE)
        length.setdefault(scene, []).append(round(len(wave) / RATE, 3))
(out / "length.json").write_text(json.dumps(length))
print(length, sum(map(sum, length.values())))
