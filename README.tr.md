# Codex Skill Toolbox · Yerel beceri çantası

[ZIP olarak indir](https://github.com/ssyunuss/codex-skill-toolbox/archive/refs/heads/main.zip) · [Çalışan örnekler](examples/) · [MIT lisansı](LICENSE)

Elde etmek istediğin sonucu yaz. Tek bir çevrimdışı aramada beceri rehberlerini, resmî MCP dizinini, topluluk depolarını ve Docker MCP ürünlerini tarayabilirsin. Paket, dosya üretmek ve denetlemek için yerelde kullanabileceğin 29 beceri de içerir. Sonuçlarda her adayın kaynağını görüp gereksinimlerini inceleyebilirsin.

| Kaynak | İncelenen | Bu indirmede |
| --- | ---: | --- |
| Beceri kayıtları | 18.865 | 17.398 bağlantılı kayıt ve 17 paketlenmiş rehber |
| Ek yayıncı rehberleri | 12 | 10 ek kayıt, 2 ana dizinde de var |
| Resmî MCP dizini | 84.196 | 77.597 aranabilir sunucu adı |
| Topluluk MCP depoları | 5.022 | 4.124 aranabilir depo |
| Docker MCP Catalog | 315 | 265 aranabilir ürün |

Beceri bağlantıları 657 farklı GitHub deposunu kapsıyor. Topluluk MCP depoları ayrı bir envanter. Paketlenmiş 17 rehber ve diğer 12 uzmanlık birlikte 29 yerel beceriyi oluşturuyor. MCP kayıtları bir sunucuyu bulmaya yarar. Kullanmak için ilgili sunucuya bağlanmak gerekir.

Her kaynak kaydının yayına nasıl yansıdığını [beceri dökümünde](catalog/README.md) ve [MCP dökümünde](catalog/mcp.md) inceleyebilirsin.

## Terminalden dene

ZIP dosyasını indirip bir klasöre çıkarabilir veya depoyu Git ile klonlayabilirsin. Çevrimdışı arama için Python 3.11 veya üstü yeterli. Windows’ta Python 3.12 yüklüyse `python` yerine `py -3.12` yazabilirsin.

```sh
git clone https://github.com/ssyunuss/codex-skill-toolbox.git
cd codex-skill-toolbox
python lookup.py search "Blender" --limit 5
python toolbox.py select "çıkartma baskı PDF ile SVG kesim çizgilerini kontrol et"
python lookup.py stats
```

Yerel bir sonuçta gösterilen `SKILL.md` dosyasını aç. Katalog sonuçlarında yayıncı ve kaynak bağlantısı bulunur. Sonraki sayfa için `--offset`, belirli bir beceri klasöründe arama için `--skills-dir YOL` kullan. İş birkaç teslim içeriyorsa her biri için arama yapıp gereken becerileri birlikte kullanabilirsin.

`python lookup.py batch examples/tasks.json planim` her teslim için arama yapar ve paralel yürütülebilecek işleri gösterir. Yalnızca topluluk sunucularını aramak için `python mcp_catalog.py search "maps" --source community --limit 10` kullan.

## Codex sohbetinde kullan

```sh
python install.py
```

Yeni bir Codex sohbetinde isteğini şöyle yazabilirsin:

> $yerel-beceri-cantasi Baskıya göndermeden önce çıkartma sayfamın PDF ve SVG kesim çizgilerini kontrol et.

Kurucu rehberi, arama programını, kataloğu ve örnekleri `~/.agents/skills/yerel-beceri-cantasi` altına kopyalar. Tek projeye kurmak için `python install.py --skills-dir "/proje/yolu/.agents/skills"` kullan. Aynı kurulum tekrar çalıştırılabilir. Farklı bir sürüme geçerken mevcut çanta klasörünü önce yedeğe taşı.

## Paketten bir beceriyi dene

29 rehberin tümü [skills/](skills/) klasöründe. [Teslim aracı](workflows/README.md), dosya üreten 15 tarif ve iki inceleme işlemi içerir. Örneğin Pillow yüklüyken `python workflows/run.py delivery-workflow --input examples/page-handoff.json --output provalar` iki örnek sayfayı CBZ olarak paketler, arşivi yeniden açar ve sayfa sayısını denetler.

| Beceri | Girdi | Çıktı |
| --- | --- | --- |
| [Baskı ve kesim kontrolü](skills/vector-print-cut-preflight/SKILL.md) | Baskı PDF’i, kesim SVG’si ve iş ölçüleri | Baskıya teslim için hiza ve geometri kontrolleri |
| [Gönüllü vardiya planı](skills/volunteer-shift-planner/SKILL.md) | Vardiya ihtiyacı ve gönüllülerin müsaitliği | Yetkinliklere uygun atama çizelgesi veya planın uygulanamadığını gösteren rapor |
| [Braille baskı](skills/turkish-braille-embosser/SKILL.md) | Paketteki kabartma tablosuna uygun düz metin | Kabartma yazıcı için BRF ve Unicode kontrol kopyası |
| [Sulama hidroliği](skills/irrigation-network-hydraulics/SKILL.md) | EPANET boru şebekesi senaryoları | Karşılaştırma için basınç ve debiler |
| [Dokuma taslağı](skills/handloom-weaving-draft/SKILL.md) | Tahar, bağlantı, ayak sırası ve iplik renkleri | WIF taslağı, tezgâh sıraları ve PNG desen önizlemesi |
| [Nota dizgisi](skills/musicxml-score-delivery/SKILL.md) | Özgün bir beste | Düzenlenebilir MusicXML, MIDI ve nota görünümü |
| [Animasyon kontrolü](skills/local-vector-lottie-loop-review/SKILL.md) | Yerel vektör animasyonu | Döngüyü kontrol etmek için render edilen kareler |
| [Referansla render karşılaştırma](skills/reference-render-review/SKILL.md) | Aynı açılardan referanslar ve aday görseller | Yan yana görüntüler ve işaretlenen noktaların ölçümleri |
| [Çizgi roman sayfası](skills/translated-comic-page/SKILL.md) | Sayfa görseli ve çeviriler | Düzenlenebilir dizgi, birleştirilmiş sayfa ve CBZ |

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

Depoyu bu konumda tutup yeni bir sohbet aç. Yerel katalogları birlikte taramak için `search_all`, yalnızca beceri seçmek için `select_for_task` kullan. `list_configured_servers` kendi Codex yapılandırmandaki sunucu adlarını ve etkinlik durumlarını verir. Güncel resmî dizinde çevrimiçi arama için kayıt komutunun sonuna `--enable-registry` ekle ve `search_mcp_registry` aracına herkese açık bir konu ver. Bağlantıyı `codex mcp remove skill-toolbox` ile kaldırabilirsin.

## Kaynaklar ve katkı

İşin canlı bir uygulama veya veri kaynağı gerektiriyorsa yayıncının kurulum rehberinden başlayabilirsin. Örneğin [Blender](https://www.blender.org/lab/mcp-server/) ile sahne düzenlemek, [Figma](https://developers.figma.com/docs/figma-mcp-server/) ile tasarımı incelemek, [NASA Earthdata](https://github.com/nasa/earthdata-mcp) ile uydu verisi bulmak veya [Dünya Bankası Data360](https://worldbank.github.io/data360-mcp/) üzerinden kalkınma göstergelerini almak mümkün. Her biri ayrı bir bağlantı kullanır. İstemci ayarları ve özel Codex profilleri için [MCP rehberine](mcp/README.md) bakabilirsin.

[Katalog](catalog/skills.json) kaynak rehberlerin adlarını, konularını ve bağlantılarını içerir. MIT lisansı bu projenin özgün kodunu, rehberlerini ve örneklerini kapsar. Bağlantı verilen rehberler ve isteğe bağlı motorlar kendi yayıncılarının koşullarına tabidir. Kaynak veya çalıştırılabilir beceri eklemek için [katkı rehberine](CONTRIBUTING.md) bakabilirsin.
