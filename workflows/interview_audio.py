"""Level separated dialogue or non-overlapping speech turns while protecting the remaining programme."""
import hashlib
import json
import math
import os
import subprocess
import tempfile
from collections import defaultdict
from contextlib import ExitStack
from pathlib import Path

import numpy as np
from scipy.io import wavfile

from audio_delivery import loudness_pass, wav_info
from delivery_tasks import asset

MODEL = Path(os.environ.get("TOOLBOX_VAD_MODEL") or Path(__file__).resolve().parent / "models/silero_vad.onnx")
MODEL_SHA = "1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3"
RECIPE = "interview-speaker-balance"


def number(value, low, high, label):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"Geçersiz {label}")
    return float(value)


def decode(path, work, index, maps):
    info = wav_info(path)
    raw = work / f"source-{index}.f32"
    subprocess.run(["ffmpeg","-nostdin","-v","error","-protocol_whitelist","file","-f","wav","-i",str(path),
                    "-map","0:a:0","-f","f32le","-acodec","pcm_f32le",str(raw)], check=True, capture_output=True)
    audio = np.memmap(raw, mode="r", dtype="<f4", shape=(info["sampleFrames"],info["channels"]))
    maps.callback(audio._mmap.close)
    if not np.isfinite(audio).all():
        raise ValueError("WAV sonlu olmayan örnekler içeriyor")
    return audio,info["sampleRate"]


def speech_regions(path, rate, frames, channels, work, maps):
    import onnxruntime as ort
    if not MODEL.is_file() or hashlib.sha256(MODEL.read_bytes()).hexdigest()!=MODEL_SHA:
        raise ValueError("Doğrulanmış yerel konuşma algılayıcısı bulunamadı")
    raw=work/"analysis-16k.f32"
    subprocess.run(["ffmpeg","-nostdin","-v","error","-protocol_whitelist","file","-f","wav","-i",str(path),
                    "-map","0:a:0","-ar","16000","-f","f32le",str(raw)],check=True,capture_output=True)
    audio=np.memmap(raw,dtype="<f4",mode="r").reshape(-1,channels)
    maps.callback(audio._mmap.close)
    opts=ort.SessionOptions()
    opts.inter_op_num_threads=opts.intra_op_num_threads=1
    runtime=ort.InferenceSession(str(MODEL),opts,providers=["CPUExecutionProvider"])
    states=[np.zeros((2,1,128),np.float32) for _ in range(channels)]
    contexts=[np.zeros((1,64),np.float32) for _ in range(channels)]
    active=None
    silence=None
    found=[]
    for i in range(0,len(audio),512):
        segment=audio[i:i+512]
        probabilities=[]
        # Separate recurrent states avoid cancelling opposite-polarity speech in a stereo sum.
        for ch in range(channels):
            frame=np.zeros((1,512),np.float32)
            frame[0,:len(segment)]=segment[:,ch]
            prob,states[ch]=runtime.run(None,{"input":np.concatenate((contexts[ch],frame),axis=1),
                                              "state":states[ch],"sr":np.array(16000,np.int64)})
            contexts[ch]=frame[:,-64:]
            probabilities.append(float(prob.item()))
        p=max(probabilities)
        if p>=.5:
            if active is None:active=i
            silence=None
        elif active is not None and p<.35:
            if silence is None:silence=i
            if i-silence>=3200:
                found.append((active,silence))
                active=silence=None
    if active is not None:found.append((active,silence if silence is not None else len(audio)))
    # A short pad catches consonants; when regions are close split the silent gap between them.
    intervals=[]
    for i,(start,end) in enumerate(found):
        if end-start<6400:continue
        left=max(0,start-640,(found[i-1][1]+start)//2 if i else 0)
        right=min(len(audio),end+640,(end+found[i+1][0])//2 if i+1<len(found) else len(audio))
        intervals.append((round(left*rate/16000),min(frames,round(right*rate/16000))))
    if len(intervals)<2:
        raise ValueError("Ayrı konuşma bölümleri güvenle bulunamadı. Konuşma zamanlarını veya ayrı ses izlerini kullanın.")
    return intervals


def measure(audio, regions, rate, work):
    # FFmpeg measures the concatenation, so short labelled turns contribute to their speaker's programme loudness.
    path=work/"meter-input.f32"
    with path.open("wb") as stream:
        for l,r in regions:
            np.ascontiguousarray(audio[l:r]).tofile(stream)
    call=subprocess.run(["ffmpeg","-nostdin","-hide_banner","-nostats","-f","f32le","-ar",str(rate),"-ac",str(audio.shape[1]),
                         "-i",str(path),"-af","loudnorm=print_format=json","-f","null","-"],capture_output=True,check=True)
    report,_=json.JSONDecoder().raw_decode(call.stderr[call.stderr.rfind(b"{"):].decode("utf8"))
    loud,peak=map(float,(report["input_i"],report["input_tp"]))
    if not math.isfinite(loud) or not math.isfinite(peak):
        raise ValueError("Konuşma bölümü ölçülemeyecek kadar kısa veya sessiz")
    return loud,peak


def speaker_name(config):
    if not isinstance(config,dict):
        raise ValueError("Konuşmacı kaydı nesne olmalı")
    name=config.get("speaker")
    if not isinstance(name,str) or not name.strip():
        raise ValueError("Konuşmacı adı gerekli")
    return name


def encode(samples,rate,path,work):
    scratch=work/"encode.wav"
    wavfile.write(scratch,rate,samples)
    subprocess.run(["ffmpeg","-nostdin","-v","error","-n","-f","wav","-i",str(scratch),"-map_metadata","-1",
                    "-c:a","pcm_s24le",str(path)],check=True,capture_output=True)


def apply_gain(dest, source, intervals, gain, rate, fade):
    factor=10**(gain/20)
    for l,r in intervals:
        dest[l:r]=source[l:r]*factor
        n=min(round(rate*.012),(r-l)//2) if fade else 0
        if n:
            ramp=np.linspace(1,factor,n,dtype=np.float32)[:,None]
            dest[l:l+n]=source[l:l+n]*ramp
            dest[r-n:r]=source[r-n:r]*ramp[::-1]


def deliver(job,root,dest):
    target=number(job.get("integrated",-19),-50,-5,"konuşma LUFS hedefi")
    ceiling=number(job.get("truePeak",-1.5),-9,0,"tepe sınırı")
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp, ExitStack() as maps:
        work=Path(temp)
        sources=[]
        groups=[]
        if "stems" in job:
            if "audio" in job or "turns" in job or not isinstance(job["stems"],list):
                raise ValueError("Ayrı izler ile tek kayıt kipleri karıştırılamaz")
            rate=None
            occupied=set()
            for i,stem in enumerate(job["stems"]):
                label=speaker_name(stem)
                path=asset(root,stem["audio"])
                data,frequency=decode(path,work,i,maps)
                channels=range(data.shape[1])
                if "channel" in stem:
                    ch=stem["channel"]
                    if type(ch) is not int or not 0<=ch<data.shape[1]:raise ValueError("Geçersiz konuşmacı kanalı")
                    data=data[:,ch:ch+1]
                    channels=[ch]
                active={(path,ch) for ch in channels}
                if occupied & active:
                    raise ValueError("Aynı kaynak kanalı iki konuşmacıya atanamaz")
                occupied.update(active)
                if rate is not None and (frequency!=rate or data.shape!=sources[0].shape):
                    raise ValueError("Konuşma izleri aynı süre, kanal düzeni ve örnekleme hızında olmalı")
                rate=frequency
                sources.append(data)
                groups.append((label,i,[(0,len(data))]))
            if len(groups)<2 or len({g[0] for g in groups})!=len(groups):
                raise ValueError("En az iki farklı konuşmacı izi gerekli")
            bed=None
            if "bed" in job:
                bed,br=decode(asset(root,job["bed"]),work,"bed",maps)
                if br!=rate or bed.shape!=sources[0].shape:raise ValueError("Müzik izi zaman çizelgesiyle uyuşmuyor")
            mode="supplied_isolated_tracks"
        else:
            path=asset(root,job["audio"])
            data,rate=decode(path,work,0,maps)
            sources.append(data)
            if job.get("overlap"):
                raise ValueError("Örtüşen konuşmaları bağımsız dengelemek için ayrı izler veya kanallar gerekli")
            if "turns" in job:
                turns=job["turns"]
                if not isinstance(turns,list):raise ValueError("turns liste olmalı")
                ordered=[]
                for turn in turns:
                    l,r=(round(number(turn.get(k),0,len(data)/rate,"konuşma zamanı")*rate) for k in ("start","end"))
                    ordered.append((l,r,speaker_name(turn)))
                by_speaker=defaultdict(list)
                last=0
                for l,r,name in sorted(ordered):
                    if l<last or r<=l:raise ValueError("Tek kayıtta örtüşen veya boş aralık kullanılamaz")
                    last=r
                    by_speaker[name].append((l,r))
                if len(by_speaker)<2:raise ValueError("İki farklı konuşmacının aralıkları gerekli")
                groups=[(k,0,v) for k,v in by_speaker.items()]
                mode="supplied_nonoverlapping_turns"
            else:
                intervals=speech_regions(path,rate,len(data),data.shape[1],work,maps)
                groups=[(f"Speech {i}",0,[bounds]) for i,bounds in enumerate(intervals,1)]
                mode="detected_speech_intervals_no_identity"
        baseline=[measure(sources[i],regions,rate,work) for _,i,regions in groups]
        # Use one achievable target across all groups, preserving within-voice dynamics and peak headroom.
        common=min(target,*(l+min(30,ceiling-.35-p) for l,p in baseline))
        mix=np.array(sources[0],dtype=np.float32) if mode!="supplied_isolated_tracks" else np.zeros_like(sources[0],subok=False)
        if mode=="supplied_isolated_tracks":
            for (_,index,_),(level,_) in zip(groups,baseline):
                mix+=sources[index]*10**((common-level)/20)
            def combined_peak(factor):
                scratch=work/"peak-check.wav"
                candidate=mix*factor
                if bed is not None:
                    candidate+=bed
                wavfile.write(scratch,rate,candidate)
                return float(loudness_pass(scratch,{"I":-16,"TP":ceiling})["input_tp"])
            peak=combined_peak(1)
            if peak>ceiling-.05:
                if bed is None:
                    common+=ceiling-.1-peak
                else:
                    if combined_peak(0)>ceiling-.05:
                        raise ValueError("Korunan müzik miks için gerekli tepe payını bırakmıyor")
                    low,high=0.,1.
                    for _ in range(9):
                        middle=(low+high)/2
                        if combined_peak(middle)<=ceiling-.05:low=middle
                        else:high=middle
                    if low<=0:
                        raise ValueError("Müziğin üzerinde konuşma için tepe payı yok")
                    common+=20*math.log10(low)
            mix.fill(0)
        if common<target-12:
            raise ValueError("Kaynak dinamiği veya tepe payı anlaşılır konuşma hedefini desteklemiyor")
        reports=[]
        delivered_tracks=[]
        for n,((label,i,regions),(level,peak)) in enumerate(zip(groups,baseline),1):
            dest_samples=mix if mode!="supplied_isolated_tracks" else np.empty_like(sources[i],subok=False)
            apply_gain(dest_samples,sources[i],regions,common-level,rate,mode!="supplied_isolated_tracks")
            if mode=="supplied_isolated_tracks":
                mix+=dest_samples
                track=dest/f"speaker-{n:02}.wav"
                encode(dest_samples,rate,track,work)
                delivered_tracks.append(track)
            reports.append({"label":label,"sourceLUFS":level,"sourceTruePeakDbTP":peak,"gainDb":round(common-level,3),
                            "intervalFrames":regions})
        if mode=="supplied_isolated_tracks":
            if bed is not None:mix+=bed
        if np.abs(mix).max()>1:raise ValueError("Konuşma ve müzik toplamı taşma yapıyor. Daha düşük konuşma hedefi gerekli.")
        final=dest/"interview.wav"
        encode(mix,rate,final,work)
        final_info=wav_info(final)
        if (final_info["sampleFrames"],final_info["channels"],final_info["sampleRate"])!=(len(mix),mix.shape[1],rate):
            raise ValueError("Teslim zaman çizelgesi değişti")
        peak=float(loudness_pass(final,{"I":-16,"TP":ceiling})["input_tp"])
        if not math.isfinite(peak) or peak>ceiling:
            raise ValueError("Korunan kaynak veya toplam miks tepe sınırını aşıyor. Ayrı izler ya da daha düşük hedef gerekli.")
        reopened,_=decode(final,work,"final",maps)
        for n,report in enumerate(reports):
            measured=reopened
            if delivered_tracks:
                measured,_=decode(delivered_tracks[n],work,f"speaker-check-{n}",maps)
                report["outputTrack"]=delivered_tracks[n].name
            after,_=measure(measured,report["intervalFrames"],rate,work)
            report["verifiedLUFS"]=after
            if abs(after-common)>1.0:raise ValueError("Konuşma bölümünün teslim seviyesi doğrulanamadı")
        info={"mode":mode,"requestedSpeechLUFS":target,"commonSpeechLUFS":round(common,3),"verifiedTruePeakDbTP":peak,
              "verifiedLoudnessBasis":"reopened_isolated_stems" if delivered_tracks else "reopened_mix_at_reported_intervals",
              "sampleRate":rate,"channels":mix.shape[1],"sampleFrames":len(mix),"groups":reports}
        if mode=="detected_speech_intervals_no_identity":
            info["interpretation"]=("Otomatik bölgeler seste algılanan konuşma parçalarıdır. Konuşmacı kimliği, "
                                    "örtüşen sözlerin ayrımı ve konuşma altındaki müziğin bağımsızlığı ölçülmedi.")
        (dest/"interview.json").write_text(json.dumps(info,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
        # Release Windows mappings before the scratch directory is removed.
        return {"output":final.name,"report":"interview.json","mode":mode,"groups":len(groups),"verifiedTruePeakDbTP":peak}
