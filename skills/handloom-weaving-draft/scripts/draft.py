"""Create a rising-shed draft and reopen the interchange file before delivering the drawdown."""
import argparse
import json
from pathlib import Path
import tempfile
from PIL import Image, ImageDraw, ImageFont

from dtx_to_wif import PatternData, WarpWeftData, read_pattern_file, write_wif


def indexed(values):
    return {index: set(values_for_index) for index, values_for_index in enumerate(values, 1)}


def load_design(source):
    data = json.loads(source.read_bytes())
    shafts = data["shafts"]
    if not isinstance(data["title"],str) or not data["title"].strip() or any(not (32<=ord(c)<127) for c in data["title"]):
        raise ValueError("WIF title must be one line of printable ASCII.")
    if type(shafts) is not int or shafts < 1:
        raise ValueError("A positive shaft count is required.")
    def sequence(values, high):
        if not isinstance(values,list) or not values or any(type(n) is not int or not 1 <= n <= high for n in values):
            raise ValueError("Thread, shaft or treadle position outside this draft.")
        return values
    threading=sequence(data["threading"],shafts)
    tieup = data["tieup"]
    if not isinstance(tieup,list) or not tieup:
        raise ValueError("Define at least one treadle.")
    for raised in tieup:
        sequence(raised,shafts)
    treadling=sequence(data["treadling"],len(tieup))
    colors = [data["warp"],data["weft"]]
    if any(len(c)!=3 or any(type(i) is not int or not 0<=i<=255 for i in c) for c in colors):
        raise ValueError("RGB colors need three channels ranging from 0 through 255.")
    return PatternData(name=data["title"],num_shafts=shafts,num_treadles=len(tieup),
        threading=indexed([[i] for i in threading]),tieup=indexed(tieup),treadling=indexed([[i] for i in treadling]),
        liftplan={},warp=WarpWeftData(threads=len(threading),color=1,units="centimeters"),
        weft=WarpWeftData(threads=len(treadling),color=2,units="centimeters"),color_table={i:tuple(c) for i,c in enumerate(colors,1)},
        color_range=(0,255),is_rising_shed=True,source_program="Local handloom draft",source_version="1")


def list_numbers(numbers):
    return ", ".join(str(i) for i in sorted(numbers))


def draw(draft,rows,path):
    ncols,nrows=draft.warp.threads,draft.weft.threads
    step=max(8,min(64,round(780/max(ncols,nrows))))
    left,top=79,94
    image=Image.new("RGB",(max(530,left+ncols*step+40),top+nrows*step+121),"#f7f6f0")
    g=ImageDraw.Draw(image)
    normal=ImageFont.load_default(size=16)
    title=ImageFont.load_default(size=25)
    g.text((25,15),draft.name,font=title,fill="#182e32")
    g.text((25,51),f"{ncols} warp ends   /   {nrows} weft picks",font=normal,fill="#334e50")
    colors=[draft.color_table[draft.weft.color],draft.color_table[draft.warp.color]]
    for pick,row in enumerate(rows,1):
        y=top+(nrows-pick)*step
        if step>=20:
            g.text((left-12,y+step/2),str(pick),font=normal,anchor="rm",fill="#253f40")
        for end,warp_up in enumerate(row,1):
            x=left+(ncols-end)*step
            g.rectangle([x+1,y+1,x+step-1,y+step-1],fill=colors[int(warp_up)])
    if step>=20:
        for end in range(1,ncols+1):
            g.text((left+(ncols-end+.5)*step,top+nrows*step+10),str(end),font=normal,anchor="ma",fill="#253f40")
    g.text((25,top+nrows*step+42),"First pick at the bottom. First warp end on the right.",font=normal,fill="#253f40")
    for x,color,label in [(25,colors[1],"Warp on top"),(190,colors[0],"Weft on top")]:
        y=top+nrows*step+78
        g.rectangle((x,y,x+18,y+18),fill=color,outline="#627373")
        g.text((x+25,y+9),label,font=normal,fill="#253f40",anchor="lm")
    image.save(path)
    with Image.open(path) as readback:
        readback.load()
        for j,row in enumerate(rows):
            for i,value in enumerate(row):
                x,y=left+(ncols-i-.5)*step,top+(nrows-j-.5)*step
                if readback.getpixel((int(x),int(y)))!=colors[int(value)]:
                    raise ValueError("Image does not preserve the draft cells.")


def export(source,target):
    design=load_design(source)
    target=target.resolve()
    if target.exists():
        raise FileExistsError("Choose a new output directory.")
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        stage=Path(temp)/"draft"
        stage.mkdir()
        wif=stage/"desen.wif"
        with wif.open("w",encoding="ascii",newline="\r\n") as stream:
            write_wif(stream,design)
        draft=read_pattern_file(wif)
        for attr in ("threading","tieup","treadling","is_rising_shed","num_shafts","num_treadles","color_table"):
            if getattr(draft,attr)!=getattr(design,attr):
                raise ValueError("WIF round trip changed "+attr)
        if (draft.warp.threads,draft.weft.threads)!=(design.warp.threads,design.weft.threads):
            raise ValueError("WIF round trip changed the thread count.")
        threading=[next(iter(draft.threading[i])) for i in range(1,draft.warp.threads+1)]
        instructions=["# El tezgâhında dokuma","","İlk çözgü telini sağda say. Şemada ilk atkı sırası alttadır.",
                      "","## Tahar ve pedal bağlantıları","","Çözgü tellerini 1 numaralı telden başlayarak şu çerçevelerden geçir.",
                      "",", ".join(map(str,threading)),"","Yükselen ağızlıklı tezgahta pedal bağlantılarını şu şekilde kur.","",
                      "| Pedal | Kalkan çerçeveler |","|---:|:---|"]
        instructions += [f"| {k} | {list_numbers(v)} |" for k,v in sorted(draft.tieup.items())]
        instructions += ["","## Atkı sıraları","","Her sıra için yazılı pedala bas, mekiği geçir, atkıyı oturt ve pedalı bırak. "
                         "Bir sonraki sırada mekiği karşı yönden geçir.","","| Sıra | Pedal | Kalkan çerçeveler | Üstte kalan çözgü telleri |","|---:|---:|:---|:---|"]
        rows=[]
        for pick in range(1,draft.weft.threads+1):
            treadle,=draft.treadling[pick]
            raised=draft.tieup[treadle]
            row=[shaft in raised for shaft in threading]
            rows.append(row)
            lifted=[i for i,up in enumerate(row,1) if up]
            instructions.append(f"| {pick} | {treadle} | {list_numbers(raised)} | {list_numbers(lifted)} |")
        (stage/"dokuma-sirasi.md").write_text("\n".join(instructions)+"\n",encoding="utf8")
        draw(draft,rows,stage/"gecis-semasi.png")
        stage.rename(target)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("design",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    export(args.design,args.output)
