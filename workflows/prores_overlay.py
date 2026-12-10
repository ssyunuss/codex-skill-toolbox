"""ProRes 4444 delivery from the already verified straight-alpha reference."""
import hashlib
import math
from fractions import Fraction

def checked_codec(value):
    normal = str(value).casefold().replace(" ", "").replace("-", "")
    if normal in {"qtrle", "appleanimation"}:
        return "qtrle"
    if normal in {"prores4444", "prores", "appleprores4444"}:
        return "prores4444"
    raise ValueError("Saydam kurgu için desteklenen teslim kodekleri ProRes 4444 ve QTRLE. İstenen kodek: " + str(value))


def color_tags(job, stream):
    # Still frames have already been normalized to sRGB by image_sequence.
    declared = job.get("sourceColorSpace")
    transfers = {"srgb":"iec61966-2-1","bt709":"bt709"}
    if declared is not None and declared not in transfers:
        raise ValueError("sourceColorSpace sRGB için srgb veya BT.709 için bt709 olmalı.")
    tagged = stream.get("color_transfer")
    primary = stream.get("color_primaries")
    if "frames" in job:
        if declared not in {None,"srgb"}:raise ValueError("Hazırlanmış RGBA kareleri sRGB kullanıyor.")
        return transfers["srgb"]
    if any(s.get("side_data_type")=="ICC Profile" for s in stream.get("side_data_list",[])):
        raise ValueError("Bu ICC profilli videoyu önce yönetilen sRGB RGBA karelerine dönüştürün.")
    if tagged not in {None,"unknown","unspecified",*transfers.values()} or primary not in {None,"unknown","unspecified","bt709"}:
        raise ValueError("ProRes tesliminden önce kaynağı sRGB veya SDR BT.709 renk uzayına dönüştürün.")
    if declared is not None:
        if tagged in transfers.values() and tagged!=transfers[declared]:
            raise ValueError("Bildirilen kaynak renk uzayı etiketli transfer ile çelişiyor.")
        return transfers[declared]
    if primary=="bt709" and tagged in transfers.values():
        return tagged
    raise ValueError("Kaynak video renk etiketi belirsiz. Kaynak gerçekten sRGB veya BT.709 ise sourceColorSpace sağlayın.")


def compare_pixels(reference, output, size, count):
    from alpha_overlay import decoded
    import numpy as np
    width,height=size
    pixels=width*height
    frame_size=pixels*4
    maxima={"rgbMax8":0,"rgbWorstFrameRMSE8":0.0,"alphaMax8":0,"alphaWorstFrameRMSE8":0.0,
            "blackMax8":0,"blackWorstFrameRMSE8":0.0,"whiteMax8":0,"whiteWorstFrameRMSE8":0.0}
    checksum=hashlib.sha256()
    alpha_range=[255,0]
    def measure(name,diff,maximum,rmse_limit):
        peak=int(np.abs(diff).max())
        rmse=math.sqrt(np.square(diff,dtype=np.float64).mean())
        maxima[name+"Max8"]=max(maxima[name+"Max8"],peak)
        maxima[name+"WorstFrameRMSE8"]=max(maxima[name+"WorstFrameRMSE8"],rmse)
        if peak>maximum or rmse>rmse_limit:
            raise ValueError(f"ProRes {i+1}. kare {name} toleransı aşıldı: max={peak} RMSE={rmse:.3f}")
    with decoded(reference,"rgba") as a, decoded(output,"rgba") as b:
        for i in range(count):
            src=a.read(frame_size); dst=b.read(frame_size)
            if len(src)!=frame_size or len(dst)!=frame_size:raise ValueError("Eksik ProRes veya referans karesi.")
            checksum.update(dst)
            original=np.frombuffer(src,np.uint8).reshape(-1,4).astype(np.int32)
            result=np.frombuffer(dst,np.uint8).reshape(-1,4).astype(np.int32)
            oa,ra=original[:,3:],result[:,3:]
            if np.any((oa==0)&(ra!=0)) or np.any((oa==255)&(ra!=255)):
                raise ValueError("ProRes tam saydam veya tam opak pikselleri korumadı.")
            alpha_range=[min(alpha_range[0],int(ra.min())),max(alpha_range[1],int(ra.max()))]
            measure("alpha",ra-oa,1,1.0)
            measure("rgb",result[:,:3]-original[:,:3],12,2.0)
            for key,bg in (("black",0),("white",255)):
                comp1=(original[:,:3]*oa+bg*(255-oa)+127)//255
                comp2=(result[:,:3]*ra+bg*(255-ra)+127)//255
                measure(key,comp2-comp1,12,2.25)
    return dict(pixelComparison=maxima,straightRGBA_SHA256=checksum.hexdigest(),alphaRange=alpha_range)


def encode(reference, output, job, report):
    from alpha_overlay import video_streams
    from video_denoise import _audio_proof, _capture, _input, _sar, _video_timeline
    video,audio=video_streams(reference)
    transfer=color_tags(job,video)
    timing=_video_timeline(reference,video)
    scale=Fraction(video["time_base"]).denominator
    ticks=Fraction(timing["lastDuration"])*scale
    if ticks.denominator!=1:raise ValueError("Son karenin süresi MOV zaman tabanına sığmıyor.")
    movie_scale=math.lcm(scale,*(int(a["sample_rate"]) for a in audio))
    if movie_scale>2147483647:movie_scale=scale
    _capture(["ffmpeg","-v","error","-xerror","-nostdin","-n","-copyts","-noautorotate","-threads","1",
              "-filter_threads","1",*_input(reference),"-map","0:v:0","-map","0:a?","-c:a","copy",
              "-vf",("scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuva444p10le,"
                     "sidedata=mode=delete:type=ICC_PROFILE,"
                     f"setparams=range=limited:color_primaries=bt709:color_trc={transfer}:colorspace=bt709"),
              "-c:v","prores_ks","-threads:v","1","-profile:v","4444","-alpha_bits","16",
              "-qscale:v","1","-tag:v","ap4h","-color_range","tv","-colorspace","bt709",
              "-color_primaries","bt709","-color_trc",transfer,"-fps_mode:v","passthrough",
              "-enc_time_base:v","demux","-video_track_timescale",str(scale),"-movie_timescale",str(movie_scale),
              "-bsf:v",f"setts=duration='if(eq(N,{timing['frames']-1}),{int(ticks)},DURATION)'",
              "-avoid_negative_ts","disabled","-movflags","+faststart+write_colr",str(output)])
    actual,tracks=video_streams(output)
    actual_timing=_video_timeline(output,actual)
    if (actual["codec_name"]!="prores" or actual.get("profile")!="4444" or actual.get("codec_tag_string")!="ap4h"
        or actual.get("pix_fmt") not in {"yuva444p10le","yuva444p12le","yuva444p16le"}
        or (actual["width"],actual["height"])!=tuple(report["size"]) or _sar(actual)!=_sar(video)
        or actual.get("color_space")!="bt709" or actual.get("color_primaries")!="bt709"
        or actual.get("color_range")!="tv" or actual.get("color_transfer")!=transfer):
        observed={k:actual.get(k) for k in ("codec_name","profile","codec_tag_string","pix_fmt","width","height","color_space","color_primaries","color_range","color_transfer","sample_aspect_ratio")}
        raise ValueError(f"ProRes 4444 MOV profil, alfa, boyut veya renk etiketleri doğrulanamadı: {observed}; beklenen {report['size']}, {transfer}, SAR {_sar(video)}")
    if actual_timing!=timing or [_audio_proof(output,a) for a in tracks]!=[_audio_proof(reference,a) for a in audio]:
        raise ValueError("ProRes kare zamanları veya kopyalanan ses içerikleri kaynakla uyuşmuyor.")
    report.update(compare_pixels(reference,output,report["size"],timing["frames"]))
    report.update(codec="prores",profile="4444",fourcc="ap4h",pixelFormat=actual["pix_fmt"],
                  colorMatrix="bt709",colorPrimaries="bt709",transfer=transfer,colorRange="tv",
                  verifiedAgainstStraightReference=True,verificationMode="bounded ProRes RGB/alpha and black/white composites",
                  rgbaBitExact=not (report["pixelComparison"]["rgbMax8"] or report["pixelComparison"]["alphaMax8"]),
                  verifiedTimeline=True,frameTimingToleranceSeconds=0,
                  referenceTimeSHA256=timing["timeSHA256"],frameEndsSHA256=timing["frameEndsSHA256"],
                  rgbLimits8={"maximum":12,"frameRMSE":2},alphaLimits8={"maximum":1,"preserveZeroAndFull":True},
                  compositeLimits8={"maximum":12,"frameRMSE":2.25})
