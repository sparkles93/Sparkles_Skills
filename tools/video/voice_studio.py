#!/usr/bin/env python3
"""Local, authorized voiceover assembly. No hosted inference or publishing."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import wave
from array import array

RATE = 48000
REPO = Path(__file__).resolve().parents[2]
VAULT = Path.home() / ".sparkles-voice"
os.umask(0o077)

def require(ok, message):
    if not ok:
        raise ValueError(message)

def private(path):
    path = Path(path).expanduser().resolve()
    require(not path.is_relative_to(REPO) or path.is_relative_to(REPO / ".sparkles-studio") or path.is_relative_to(REPO / "private"),
            "Private inputs and outputs must be outside the repository or in its ignored workspace.")
    return path

def read(path):
    return json.loads(Path(path).read_text(), parse_constant=lambda x: (_ for _ in ()).throw(ValueError("Nonfinite JSON")))
    
def write(path, value):
    path = Path(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(value, f, indent=2, ensure_ascii=False, allow_nan=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)

def sha(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def ff(*args):
    executable = shutil.which("ffmpeg")
    require(executable, "Install FFmpeg.")
    result = subprocess.run([executable, "-hide_banner", "-nostdin", "-v", "error", "-y", *map(str,args)],
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=300)
    require(result.returncode == 0, result.stderr.decode(errors="replace")[-2000:])

def decode(source, target, tempo=1):
    ff("-protocol_whitelist", "file,pipe", "-format_whitelist", "wav,mp3,flac,mov,aiff,ogg,aac",
       "-i", source, "-vn", "-af", f"atempo={tempo:.8f}", "-ac", 1, "-ar", RATE, "-c:a", "pcm_s16le", target)

def pcm(path):
    with wave.open(str(path), "rb") as f:
        require((f.getnchannels(), f.getsampwidth(), f.getframerate()) == (1, 2, RATE), "Unexpected WAV format")
        return f.readframes(f.getnframes())

def quality(data):
    a = array("h")
    a.frombytes(data)
    if sys.byteorder != "little":
        a.byteswap()
    require(len(a) > RATE/10, "Empty or very short audio")
    rms = math.sqrt(sum(v*v for v in a)/len(a))/32768
    peak = max(abs(v) for v in a)/32768
    require(rms > .002, "Silent/inaudible audio")
    require(peak < .9999, "Clipped audio: regenerate or review gain")
    return {"seconds":len(a)/RATE,"rms_dbfs":round(20*math.log10(rms),2),"peak_dbfs":round(20*math.log10(peak),2)}

def profile_path(name):
    require(re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,62}", name), "Invalid profile name")
    return private(VAULT / name)

def enroll(args):
    require(args.consent, "Explicit voice-owner consent required")
    reference, transcript = private(args.reference), private(args.transcript)
    require(reference.is_file() and transcript.is_file(), "Reference and transcript must be local files")
    text = transcript.read_text().strip()
    require(5 <= len(text.split()) <= 100, "Supply exact short reference transcript")
    folder = profile_path(args.profile)
    require(not folder.exists(), "Profile exists; choose a new version rather than overwrite")
    folder.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as temp:
        stage = Path(temp)/"profile"
        stage.mkdir(mode=0o700)
        decode(reference, stage/"reference.wav")
        stats = quality(pcm(stage/"reference.wav"))
        require(5 <= stats["seconds"] <= 20, "Use 5-20 seconds of clean speech")
        write(stage/"profile.json", {"version":1,"consent":True,"transcript":text,
              "reference_sha256":sha(stage/"reference.wav"),"quality":stats})
        stage.rename(folder)
    return {"status":"enrolled","profile":args.profile,"quality":stats}

def cues(path):
    doc = read(private(path))
    require(isinstance(doc,dict) and doc.get("version")==1, "Expected cues version 1")
    duration = doc["duration"]
    require(type(duration) in (float,int) and math.isfinite(duration) and .5 <= duration <= 900, "Invalid duration")
    rows = doc["cues"]
    require(isinstance(rows,list) and 1 <= len(rows) <= 120, "Expected 1-120 cues")
    previous=0
    for i,row in enumerate(rows):
        start,end,text,evidence = (row[k] for k in ("start","end","text","evidence"))
        require(all(type(v) in (int,float) and math.isfinite(v) for v in (start,end)), "Invalid cue timing")
        require(previous <= start < end <= duration and end-start >= .25, f"Cue {i+1}: overlap or invalid interval")
        require(isinstance(text,str) and 0 < len(text.strip()) <= 400 and "\n" not in text, f"Cue {i+1}: invalid speech")
        require(isinstance(evidence,str) and evidence.strip(), f"Cue {i+1}: missing visual evidence")
        previous=end
    return doc

def stamp(seconds):
    ms=round(seconds*1000)
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"

def render(args):
    doc=cues(args.cues)
    profile=profile_path(args.profile)
    meta=read(profile/"profile.json")
    reference=profile/"reference.wav"
    require(meta.get("consent") is True and sha(reference)==meta["reference_sha256"],"Profile authorization or integrity invalid")
    model=private(args.model)
    require(model.is_dir(), "Use a pre-downloaded, audited local model directory")
    require(args.model_approved, "Review model license, revision and dependencies first")
    output=private(args.output)
    require(not output.exists(),"Output already exists; use a new directory")
    output.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    os.environ["HF_HUB_OFFLINE"]="1"
    os.environ["TRANSFORMERS_OFFLINE"]="1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"]="1"
    import numpy as np
    import soundfile as sf
    from mlx_audio.tts.utils import load_model
    engine=load_model(str(model))
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        stage=Path(temp)/"output"
        stage.mkdir(mode=0o700)
        total=round(doc["duration"]*RATE)
        combined=bytearray(total*2)
        timing=[]
        captions=[]
        for i,row in enumerate(doc["cues"]):
            kwargs={"text":row["text"],"ref_audio":str(reference)}
            if args.engine=="qwen":
                kwargs["ref_text"]=meta["transcript"]
            results=list(engine.generate(**kwargs))
            require(results and len({r.sample_rate for r in results})==1, "Invalid speech chunks")
            raw=stage/f"raw-{i}.wav"
            samples=np.concatenate([np.asarray(r.audio).reshape(-1) for r in results])
            require(np.isfinite(samples).all() and np.max(np.abs(samples))<1,"Invalid or clipped generated samples")
            sf.write(raw,samples,results[0].sample_rate,subtype="PCM_16")
            normalized=stage/f"cue-{i}.wav"
            decode(raw,normalized)
            original=quality(pcm(normalized))
            begin=round(row["start"]*RATE)
            end=round(row["end"]*RATE)
            available=(end-begin)/RATE-.06
            tempo=max(1,original["seconds"]/available)
            require(tempo<=1.12,f"Cue {i+1} too long; shorten text or widen interval")
            if tempo>1:
                decode(raw,normalized,tempo)
            data=pcm(normalized)
            measured=quality(data)
            require(begin+len(data)//2<=end,"Generated speech exceeds cue; revise script")
            combined[begin*2:begin*2+len(data)]=data
            actual_end=(begin+len(data)//2)/RATE
            timing.append({"cue":i+1,"start":begin/RATE,"end":actual_end,"tempo":tempo,**measured})
            lines=textwrap.wrap(row["text"],42,break_long_words=False,break_on_hyphens=False)
            # Cue-level captions only. Long cues require a reviewed subdivision.
            require(len(lines)<=2 and all(len(x)<=42 for x in lines),f"Cue {i+1}: split caption into shorter spoken cues")
            captions.append({"start":begin/RATE,"end":actual_end,"text":"\n".join(lines)})
            raw.unlink()
            normalized.unlink()
        with wave.open(str(stage/"voice.wav"),"wb") as f:
            f.setparams((1,2,RATE,0,"NONE","not compressed"))
            f.writeframes(combined)
        (stage/"captions.srt").write_text("\n\n".join(f"{i+1}\n{stamp(c['start'])} --> {stamp(c['end'])}\n{c['text']}" for i,c in enumerate(captions))+"\n")
        write(stage/"report.json",{"status":"requires_listening_and_review","engine":args.engine,
              "duration":total/RATE,"cues":timing,"captions":captions,"voice_sha256":sha(stage/"voice.wav"),
              "cue_sha256":sha(private(args.cues)),"alignment":"cue-level, not word-aligned"})
        stage.rename(output)
    return {"status":"requires_listening_and_review","output":str(output)}

def attach(args):
    project=private(args.project)
    output=private(args.output)
    report=read(output/"report.json")
    wav=output/"voice.wav"
    require(sha(wav)==report["voice_sha256"],"Voice file changed")
    manifest=read(project/"production.json")
    timeline=read(project/"timeline.json")
    require(abs(timeline["duration"]-report["duration"])<=1/RATE,"Voice length does not match timeline")
    require(not any(a["role"]=="voice" for a in timeline.get("audio",[])),"Existing voice: review and remove explicitly first")
    require("generated-voice" not in manifest["sources"],"Source ID already exists")
    require(len(timeline.get("audio",[]))<32 and len(manifest["sources"])<100,"Studio source/track limit")
    manifest["sources"]["generated-voice"]=str(wav)
    timeline.setdefault("audio",[]).append({"source":"generated-voice","start":0,"duration":report["duration"],"role":"voice"})
    require(not timeline.get("captions"),"Existing captions: merge or replace explicitly")
    timeline["captions"]=report["captions"]
    timeline["revision"]=timeline.get("revision",0)+1
    require(timeline["revision"]<=100,"Timeline revision limit")
    # Stage copies; never overwrite project inputs automatically.
    dest=output/"studio-patch"
    dest.mkdir(mode=0o700)
    write(dest/"production.json",manifest)
    write(dest/"timeline.json",timeline)
    return {"status":"patch_ready_for_review","patch":str(dest)}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    e=sub.add_parser("enroll")
    e.add_argument("--profile",required=True);e.add_argument("--reference",required=True);e.add_argument("--transcript",required=True);e.add_argument("--consent",action="store_true")
    v=sub.add_parser("validate");v.add_argument("--cues",required=True)
    r=sub.add_parser("render")
    for key in ("profile","cues","model","output"):
        r.add_argument("--"+key,required=True)
    r.add_argument("--engine",choices=["qwen","chatterbox"],default="qwen")
    r.add_argument("--model-approved",action="store_true")
    a=sub.add_parser("attach");a.add_argument("--project",required=True);a.add_argument("--output",required=True)
    args=p.parse_args()
    try:
        if args.command=="validate":
            doc=cues(args.cues)
            result={"status":"valid","duration":doc["duration"],"count":len(doc["cues"])}
        else:
            result={"enroll":enroll,"render":render,"attach":attach}[args.command](args)
        print(json.dumps(result,indent=2))
        return 0
    except (ValueError,OSError,KeyError,TypeError,RuntimeError,ImportError,subprocess.TimeoutExpired) as exc:
        print(json.dumps({"status":"failed","reason":str(exc)}),file=sys.stderr)
        return 1

if __name__=="__main__":
    raise SystemExit(main())
