"""Timeline audio, sidechain ducking, loudness normalization and delivery mux."""
from pathlib import Path

from .common import ff, input_args, require
from .media import loudness, streams, probe
from .plan import media_window


def mix(directory, timeline, sources, total):
    entries = [dict(item) for item in timeline.get("audio", [])]
    for shot in timeline["shots"]:
        if shot.get("gain_db", -60) > -60 and "source" in shot and sources[shot["source"]]["audio"]:
            entries.append({**shot, "role": "effects", "fade_in": .03, "fade_out": .03})
    output = directory / "audio.wav"
    if not entries:
        ff("-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{total:.9f}",
           "-c:a", "pcm_s24le", output)
        return output, False
    inputs, filters = [], []
    roles = {"voice": [], "music": [], "effects": []}
    for i, item in enumerate(entries):
        length = item["duration"]
        src, begin, end, speed = media_window(item, sources, length, f"Audio channel {i+1}")
        inputs += ["-ss", str(begin), *input_args(src["path"])]
        label = f"part{i}"
        roles[item["role"]].append(f"[{label}]")
        fx = [f"atrim=duration={end-begin:.7f}", "asetpts=PTS-STARTPTS",
              f"atempo={speed}", "aresample=48000", "aformat=sample_fmts=fltp:channel_layouts=stereo"]
        if item.get("denoise"):
            fx.extend(("highpass=f=70", "afftdn=nr=8:nf=-45"))
        if item.get("fade_in", 0):
            fx.append(f"afade=t=in:st=0:d={item['fade_in']}")
        if item.get("fade_out", 0):
            fade = item["fade_out"]
            fx.append(f"afade=t=out:st={length-fade:.6f}:d={fade}")
        fx.extend((f"volume={item.get('gain_db', 0)}dB", f"adelay={round(item['start']*48000)}S:all=1",
                   f"apad=whole_dur={total:.9f}"))
        filters.append(f"[{i}:{src['audio']['index']}]{','.join(fx)}[{label}]")
    outputs = []
    for role, pads in roles.items():
        if pads:
            filters.append(f"{''.join(pads)}amix=inputs={len(pads)}:normalize=0[{role}]")
            outputs.append(role)
    if "voice" in outputs and "music" in outputs:
        filters.extend(("[voice]asplit=2[voiceout][key]",
                        "[music][key]sidechaincompress=threshold=0.035:ratio=7:attack=18:release=280[ducked]"))
        outputs = [{"voice": "voiceout", "music": "ducked"}.get(x, x) for x in outputs]
    labels = "".join(f"[{x}]" for x in outputs)
    filters.append(f"{labels}amix=inputs={len(outputs)}:normalize=0,atrim=duration={total:.9f}[mix]")
    raw = directory / "mix.wav"
    ff("-v", "error", *inputs, "-filter_complex", ";".join(filters), "-map", "[mix]", "-c:a", "pcm_f32le", raw)
    stats = loudness(raw, target_lra=7)
    require(stats["input_i"] != "-inf", "The authored audio is silent. Fix sources or remove the audio entries.")
    normalization = ("loudnorm=I=-15:TP=-2:LRA=7:linear=true"
                     f":measured_I={stats['input_i']}:measured_TP={stats['input_tp']}"
                     f":measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}"
                     f":offset={stats['target_offset']}")
    ff("-v", "error", *input_args(raw), "-af", normalization, "-ar", "48000", "-c:a", "pcm_s24le", output)
    raw.unlink()
    return output, True


def mux(video, audio, target):
    ff("-v", "error", *input_args(video), *input_args(audio), "-map", "0:v:0", "-map", "1:a:0",
       "-map_metadata", "-1", "-map_metadata:s:v", "-1", "-map_metadata:s:a", "-1", "-map_chapters", "-1",
       "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", target)
