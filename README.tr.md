# Codex Skill Toolbox · Yerel beceri çantası

[English guide](README.md) · [Çalışan örnekler](examples/) · [MIT lisansı](LICENSE)

Elde etmek istediğin sonucu Türkçe veya İngilizce yaz. Çanta, bilgisayarındaki becerileri ve 54 kaynak depodan gelen 1.844 rehberi tarar. Hangi rehberin yerelde açılabildiğini, diğerlerinin kaynağını ve bir işte birden fazla beceriyi nasıl kullanabileceğini gösterir.

Örneğin baskıya çıkacak bir çıkartma sayfası için baskı PDF’i ile kesim SVG’sinin hizasını kontrol edebilirsin. Bir dokuma işi için tezgâha uygun sıra listesini ve desenin önizlemesini üretebilirsin. İkisini de denemek için örnek girdiler depoda bulunuyor.

## Terminalden dene

Git ve Python 3.11 veya üstü gerekir. Arama, Python standart kütüphanesiyle çevrimdışı çalışır. Windows’ta Python 3.12 yüklüyse `python` yerine `py -3.12` yazabilirsin.

```sh
git clone https://github.com/ssyunuss/codex-skill-toolbox.git
cd codex-skill-toolbox
python toolbox.py select "çıkartma baskı PDF ile SVG kesim çizgilerini kontrol et"
python toolbox.py search "Blender" --limit 5 --json
```

Yerel bir sonuçta gösterilen `SKILL.md` dosyasını aç. Katalog sonuçlarında yayıncı ve kaynak bağlantısı bulunur. Sonraki sayfa için `--offset`, belirli bir beceri klasöründe arama için `--skills-dir YOL` kullan. İş birkaç teslim içeriyorsa her biri için arama yapıp gereken becerileri birlikte kullanabilirsin.

## Codex sohbetinde kullan

```sh
python install.py
```

Yeni bir Codex sohbetinde isteğini şöyle yazabilirsin:

> $yerel-beceri-cantasi Baskıya göndermeden önce çıkartma sayfamın PDF ve SVG kesim çizgilerini kontrol et.

Kurucu rehberi, arama programını, kataloğu ve örnekleri `~/.agents/skills/yerel-beceri-cantasi` altına kopyalar. Tek projeye kurmak için `python install.py --skills-dir "/proje/yolu/.agents/skills"` kullan. Aynı kurulum tekrar çalıştırılabilir. Farklı bir sürüme geçerken mevcut çanta klasörünü önce yedeğe taşı.

## Çalıştırabileceğin beş beceri

| Beceri | Girdi | Çıktı |
| --- | --- | --- |
| [Baskı ve kesim kontrolü](skills/vector-print-cut-preflight/SKILL.md) | Baskı PDF’i, kesim SVG’si ve iş ölçüleri | Baskıya teslim için hiza ve geometri kontrolleri |
| [Gönüllü vardiya planı](skills/volunteer-shift-planner/SKILL.md) | Vardiya ihtiyacı ve gönüllülerin müsaitliği | Yetkinliklere uygun atama çizelgesi veya planın uygulanamadığını gösteren rapor |
| [Türkçe Braille](skills/turkish-braille-embosser/SKILL.md) | Türkçe düz metin | Kabartma yazıcı için BRF ve Unicode kontrol kopyası |
| [Sulama hidroliği](skills/irrigation-network-hydraulics/SKILL.md) | EPANET boru şebekesi senaryoları | Karşılaştırma için basınç ve debiler |
| [Dokuma taslağı](skills/handloom-weaving-draft/SKILL.md) | Tahar, bağlantı, ayak sırası ve iplik renkleri | WIF taslağı, tezgâh sıraları ve PNG desen önizlemesi |

![Örnekte turkuaz çözgü ve kehribar atkıyla oluşan dokuma deseni](examples/weaving/drawdown.png)

Deseni kendin üretmek ve diğer çıktıları karşılaştırmak için [örnek komutları](examples/README.md) izleyebilirsin.

Her rehber kendi komutunu ve bağımlılıklarını gösterir. Braille ve sulama örnekleri gerektiğinde indirilen, sürümü sabit Windows x64 motorlarını kullanır. Katalogda Blender, Unity, illüstrasyon, eğitim, yazılım geliştirme, araştırma ve ticaret gibi alanlarda da rehberler bulunur. Her rehberin işini gerçekleştirmek için kendi uygulaman, modelin veya hesabın gerekebilir.

## İsteğe bağlı MCP bağlantısı

Model Context Protocol (MCP) sunucusu, bir istemcinin arama ve seçim araçlarını doğrudan çağırmasını sağlar. Terminalden arama kendi başına çalışır. Depo klasöründe işletim sistemine uygun komutları çalıştır.

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r mcp/requirements.txt
codex mcp add skill-toolbox -- (Resolve-Path .venv/Scripts/python.exe).Path -I (Resolve-Path mcp/server.py).Path
```

**Linux veya macOS**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r mcp/requirements.txt
codex mcp add skill-toolbox -- "$PWD/.venv/bin/python" -I "$PWD/mcp/server.py"
```

Depoyu bu konumda tutup yeni bir sohbet aç. Sunucu `select_for_task`, `search` ve `list_configured_servers` araçlarını sunar. Sonuncusu, kendi Codex yapılandırmandaki sunucu adlarıyla etkinlik durumlarını döndürür. Resmî MCP kataloğunda herkese açık bir konuyu aramak istersen kayıt komutunun sonuna `--enable-registry` ekle ve `search_mcp_registry` aracını çağır. Çevrimiçi arama, verdiğin konu metnini gönderir. Bağlantıyı `codex mcp remove skill-toolbox` ile kaldırabilirsin.

## Kaynaklar ve katkı

İşin canlı bir uygulama veya veri kaynağı gerektiriyorsa yayıncının kurulum rehberinden başlayabilirsin. Örneğin [Blender](https://www.blender.org/lab/mcp-server/) ile sahne düzenlemek, [Figma](https://developers.figma.com/docs/figma-mcp-server/) ile tasarımı incelemek, [NASA Earthdata](https://github.com/nasa/earthdata-mcp) ile uydu verisi bulmak veya [Dünya Bankası Data360](https://worldbank.github.io/data360-mcp/) üzerinden kalkınma göstergelerini almak mümkün. Her biri ayrı bir bağlantı kullanır. İstemci ayarları ve özel Codex profilleri için [MCP rehberine](mcp/README.md) bakabilirsin.

[Katalog](catalog/skills.json) kaynak rehberlerin adlarını, konularını ve bağlantılarını içerir. MIT lisansı bu projenin özgün kodunu, rehberlerini ve örneklerini kapsar. Bağlantı verilen rehberler ve isteğe bağlı motorlar kendi yayıncılarının koşullarına tabidir. Kaynak veya çalıştırılabilir beceri eklemek için [katkı rehberine](CONTRIBUTING.md) bakabilirsin.
