"""Calculate an Earth observer's direction to one solar-system body with JPL Horizons."""
import argparse
import csv
import json
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


ENDPOINT = "https://ssd.jpl.nasa.gov/api/horizons.api"
DIRECTIONS = ("kuzey", "kuzey-kuzeydoğu", "kuzeydoğu", "doğu-kuzeydoğu", "doğu",
              "doğu-güneydoğu", "güneydoğu", "güney-güneydoğu", "güney", "güney-güneybatı",
              "güneybatı", "batı-güneybatı", "batı", "batı-kuzeybatı", "kuzeybatı", "kuzey-kuzeybatı")
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def instant(value, zone=None):
    if not re.search(r"[T ]\d{2}:\d{2}", value):
        raise ValueError("Tarih ve yerel saat gerekli")
    value = datetime.fromisoformat(value)
    if value.microsecond:
        raise ValueError("Zamanı tam saniye olarak verin")
    if not zone:
        if value.utcoffset() is None:
            raise ValueError("UTC ofseti veya --zone ile IANA saat dilimi gerekli")
        return value
    tz = ZoneInfo(zone)
    if value.utcoffset() is not None:
        local = value.astimezone(tz)
        if local.replace(tzinfo=None) != value.replace(tzinfo=None) or local.utcoffset() != value.utcoffset():
            raise ValueError("Verilen UTC ofseti bu tarihteki yerel saat dilimiyle uyuşmuyor")
        return local
    candidates = {}
    for fold in (0, 1):
        local = value.replace(tzinfo=tz, fold=fold)
        utc = local.astimezone(timezone.utc)
        if utc.astimezone(tz).replace(tzinfo=None) == value:
            candidates[utc] = local
    if len(candidates) != 1:
        raise ValueError("Bu yerel saat yok veya iki kez geçiyor. Geçerli saati ve ofseti açıkça verin")
    return next(iter(candidates.values()))


def request_url(target, lat, lon, height_m, utc):
    if utc.year < 1962:
        raise ValueError("1962 öncesi Horizons zamanları UT1 kullanır. Bu UTC hesaplayıcısı 1962 ve sonrası içindir.")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 .()_+/=,-]*;?", target) or len(target)>100:
        raise ValueError("Bir Horizons hedef adı veya kimliği gerekli")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180 and math.isfinite(height_m)):
        raise ValueError("Koordinat veya rakım geçersiz")
    params = {"format":"json", "COMMAND":target, "OBJ_DATA":"NO", "MAKE_EPHEM":"YES", "EPHEM_TYPE":"OBSERVER",
              "CENTER":"coord@399", "COORD_TYPE":"GEODETIC", "SITE_COORD":f"{lon},{lat},{height_m/1000}",
              "TIME_TYPE":"UT", "TLIST_TYPE":"CAL", "TLIST":utc.strftime("%Y-%m-%d %H:%M:%S"),
              "QUANTITIES":"4", "APPARENT":"AIRLESS", "CSV_FORMAT":"YES", "TIME_DIGITS":"SECONDS", "EXTRA_PREC":"YES"}
    return ENDPOINT+"?"+urlencode({k:v if k=="format" else "'"+v+"'" for k,v in params.items()})


def position(reply, utc):
    signature = reply.get("signature") if isinstance(reply, dict) else None
    if not isinstance(signature, dict) or signature.get("source") != "NASA/JPL Horizons API":
        raise ValueError("JPL Horizons yanıtı tanınamadı")
    text = reply.get("result")
    if not isinstance(text, str):
        raise ValueError("Horizons gözlem metni eksik. " + str(reply.get("error", ""))[:300])
    if reply.get("error") or "$$SOE" not in text or "$$EOE" not in text:
        if re.search(r"no (?:matches|matching|match)\b", text, re.I):
            raise ValueError("Horizons hedefi bulamadı. Adını veya kimliğini kontrol edin.")
        if re.search(r"Multiple .*match|Matching (?:small|major)-bodies", text, re.I):
            matches = [line.strip() for line in text.splitlines() if re.match(r"\s*-?\d+\s+\S",line)]
            raise ValueError("Hedef adı belirsiz. Kesin Horizons kimliğini seçin. " + " / ".join(matches[:6])[:700])
        message = str(reply.get("error") or "\n".join(text.splitlines()[-12:])).strip()
        raise ValueError("Horizons tek bir konum döndürmedi. Hedef adını veya Horizons kimliğini kontrol edin. "+message[:900])
    header, data = text.split("$$SOE",1)
    body = re.search(r"^Target body name:\s*(.+?)(?:\s+\{source:.*)?$",header,re.MULTILINE)
    if not body or "a-app" not in header:
        raise ValueError("Hedef kimliği veya kırılmasız gözlem sütunları eksik")
    rows = list(csv.reader(data.split("$$EOE",1)[0].strip().splitlines()))
    if len(rows)!=1:
        raise ValueError("Beklenen tek gözlem satırı yok")
    row = [field.strip() for field in rows[0]]
    stamp = f"{utc.year:04d}-{MONTHS[utc.month-1]}-{utc.day:02d} {utc:%H:%M:%S}"
    if len(row)!=6 or not re.fullmatch(re.escape(stamp)+r"(?:\.0+)?",row[0]):
        raise ValueError("Horizons yanıtındaki zaman veya sütun biçimi uyuşmuyor")
    try:
        az, el = map(float,row[3:5])
    except ValueError as err:
        raise ValueError("Bu anda hedef için sayısal yön ve yükseklik yok") from err
    if not (0<=az<=360 and -90<=el<=90):
        raise ValueError("Ufuk koordinatları aralık dışında")
    return body[1].strip(), az%360, el


def observe(target, lat, lon, height_m, local):
    utc = local.astimezone(timezone.utc)
    url = request_url(target,lat,lon,height_m,utc)
    with urlopen(url,timeout=35) as response:
        resolved, az, el = position(json.load(response),utc)
    return {"target":resolved,"localTime":local.isoformat(),"utcTime":utc.isoformat(),
            "latitudeNorthDeg":lat,"longitudeEastDeg":lon,"heightMetres":height_m,
            "azimuthDegTrueNorthClockwise":az,"elevationDegAirless":el,
            "compassDirection":DIRECTIONS[math.floor(az/22.5+.5)%16],
            "horizon":"above" if el>0 else "below" if el<0 else "on","sourceURL":url}


def note(result):
    az=result["azimuthDegTrueNorthClockwise"]; el=result["elevationDegAirless"]
    def degrees(x):return f"{x:.2f}".replace(".",",")+"°"
    sky = {"above":"Düz ufkun üzerinde. Gün ışığı, arazi ve hava gözlenebilirliği etkiler.",
           "below":"Düz ufkun altında kaldığından bu anda görülemez.",
           "on":"Merkezi düz ufuk çizgisinde."}[result["horizon"]]
    lat = result["latitudeNorthDeg"]
    lon = result["longitudeEastDeg"]
    return (f"# {result['target']} için gözlem notu\n\n{result['localTime']} yerel saat "
            f"({result['utcTime']} UTC). Gözlem yeri {abs(lat):g}° {'kuzey' if lat>=0 else 'güney'} enlemi, "
            f"{abs(lon):g}° {'doğu' if lon>=0 else 'batı'} boylamı, {result['heightMetres']:g} m rakım.\n\n"
            f"**{result['compassDirection']}**, gerçek kuzeyden saat yönünde **{degrees(az)}**. "
            f"Atmosferik kırılma eklenmeden ufuk yüksekliği **{degrees(el)}**. {sky}\n\n"
            f"[NASA/JPL Horizons gözlem satırı]({result['sourceURL']})\n")


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--target",required=True); ap.add_argument("--at",required=True)
    ap.add_argument("--latitude",required=True,type=float); ap.add_argument("--longitude",required=True,type=float)
    ap.add_argument("--height-m",type=float,default=0); ap.add_argument("--zone")
    ap.add_argument("--format",choices=("markdown","json"),default="markdown")
    ap.add_argument("--output",type=Path)
    args=ap.parse_args()
    try:
        result=observe(args.target,args.latitude,args.longitude,args.height_m,instant(args.at,args.zone))
        output=json.dumps(result,indent=2,ensure_ascii=False)+"\n" if args.format=="json" else note(result)
        if args.output:
            with args.output.open("x",encoding="utf8") as stream:
                stream.write(output)
        else:
            sys.stdout.write(output)
    except (ValueError,URLError,OSError,ZoneInfoNotFoundError) as err:
        ap.exit(1,f"Gözlem hesaplanamadı. {err}\n")


if __name__=="__main__":
    main()
