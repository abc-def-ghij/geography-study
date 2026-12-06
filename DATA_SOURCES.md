# データの出典

取得日は2026年12月6日。系列・国別項目の出典ID、取得URL、取得日、元指標コード、利用条件は [sources.json](docs/data/sources.json) に記録しています。大きな原表は公開ファイルに含めていません。出典リンクの閲覧には通信が必要です。

| 提供元 | 利用内容・条件 | 参照先 |
| --- | --- | --- |
| Natural Earth v5.1.2 | 1:50mを基本に、欠ける小地域に1:10mを使用。経緯度からSVGに変換。地名データも使用。パブリックドメイン | [境界データ](https://github.com/nvkelso/natural-earth-vector/tree/v5.1.2/geojson) · [利用条件](https://www.naturalearthdata.com/about/terms-of-use/) |
| 国連統計部・外務省 | M49識別コード、国連加盟国数、正式な政治的地位の注記を確認 | [国連 M49](https://unstats.un.org/unsd/methodology/m49/overview/) · [外務省 世界と日本のデータ](https://www.mofa.go.jp/mofaj/area/world.html) |
| 外務省 | 基礎データの国別項目。公開データ利用規約第1.0版。短い項目を引用・要約 | [各国・地域情勢](https://www.mofa.go.jp/mofaj/area/index.html) · [利用条件](https://www.mofa.go.jp/mofaj/annai/legalmatters/index.html) |
| CIA / factbook.json | World Factbook 上の首都、言語、民族、宗教、自然、産業・貿易情報。取得したアーカイブの項目年を優先表示。パブリックドメイン、ミラーCC0 | [公開アーカイブ](https://github.com/factbook/factbook.json) |
| FAO | FAOSTATの作物・畜産、農畜産品貿易、林産物。FAOデータベース規約とCC BY 4.0。原表を国・品目・要素・年・単位で集計 | [FAOSTAT](https://www.fao.org/faostat/en/#data) · [一括配布カタログ](https://bulks-faostat.fao.org/production/datasets_E.json) · [利用条件](https://www.fao.org/contact-us/terms/db-terms-of-use/en/) |
| FAO FishStat | 2026年版漁獲・養殖と水産貿易。ISSCAAP、ISSCFCを使用。FAOデータベース規約とCC BY 4.0 | [原表配布](https://www.fao.org/fishery/static/Data/) · [2026年版更新](https://www.fao.org/statistics/events/events-detail/global-production.-march-2026-update/en) |
| 世界銀行 | WDI人口、社会、GDP、部門別構成、貿易額、漁獲、養殖、資源レント。原系列の提供元も出典データに記載。条件付きCC BY 4.0 | [World Development Indicators](https://databank.worldbank.org/source/world-development-indicators) · [利用条件](https://data.worldbank.org/summary-terms-of-use) |
| UN Comtrade | 年次の対世界貿易、HS 2022のみ。無償可視化・分析アプリの利用条件に基づき上位集計を掲載 | [データ利用・再配布方針](https://uncomtrade.org/docs/re-dissemination-of-data/) |
| Ember | 発電量、発電構成、設備容量。公式API用公開CSVのCC BY 4.0 | [データ](https://ember-energy.org/data/yearly-electricity-data/) · [公開CSV](https://github.com/ember-energy/ember-data-api/blob/main/data/api_generation_yearly.csv) |
| World Steel Association (worldsteel) | 2025年粗鋼の上位国。出所を使用箇所に明記し、原表の値と単位を引用 | [World Steel in Figures 2026](https://worldsteel.org/data/world-steel-in-figures/world-steel-in-figures-2026/) · [引用条件](https://worldsteel.org/global/copyright/) |
| OECD | DAC1のODA供与額・対GNI比、贈与相当額ベース。OECDの公開データ利用条件と出典を適用 | [OECD DAC1](https://data-explorer.oecd.org/vis?df%5Bag%5D=OECD.DCD.FSD&df%5Bid%5D=DSD_DAC1%40DF_DAC1&df%5Bvs%5D=1.8) · [データ利用条件](https://www.oecd.org/en/about/terms-conditions.html) |

## 取得・採用を保留した資料

| 調査先 | 結果 |
| --- | --- |
| [USGS Mineral Commodity Summaries 2026](https://www.usgs.gov/data/mineral-commodity-summaries-2026-data-release) · [鉄鉱石原表PDF](https://pubs.usgs.gov/periodicals/mcs2026/mcs2026-iron-ore.pdf) | 直接接続はHTTP 403。下記の公開ミラー経由でCSVとメタデータを取得 |
| [EIA International API](https://api.eia.gov/v2/international/data/) | HTTP 403。公開CSVを確認できた発電分野はEmberを採用 |
| [OICA生産統計](https://oica.net/production-statistics/) | 非商用の引用条件を確認し、下記の比較可能な部分を収録 |
| [財務省貿易統計](https://www.customs.go.jp/toukei/info/index.htm) | 接続のHTTPトンネルが403。日本の品目別輸入相手国表は未収録 |
| [外務省 各国・地域情勢](https://www.mofa.go.jp/mofaj/area/index.html) | 複数URLが当初403。公式ページの別の公開URLで一部を取得。残った空欄は取得済みの公開アーカイブを参照 |
| [世界銀行 WDI](https://data.worldbank.org/summary-terms-of-use) | IEA・UN Tourism由来の系列を個別条件の確認まで保留 |
| [UN Comtrade公開プレビュー](https://comtradeapi.un.org/public/v1/preview/C/A/HS?period=2024&cmdCode=0203&flowCode=M&partnerCode=0) | 一部の並列取得が429。時間を空けて順次再取得。2024年HS 0203輸入はメキシコの正味重量が欠損のため、重量ランキングを公開対象から外した |

## 今回の追加調査

- FAOSTAT肥料の品目別原表とFood Balancesは取得成功。肥料製品・リン鉱石の生産・輸出入を分離し、穀類自給率を原表の生産・輸入・輸出から計算。 [Fertilizers by Product](https://www.fao.org/faostat/en/#data/RFB) · [Food Balances](https://www.fao.org/faostat/en/#data/FBS)
- UN Comtradeから日本報告の全商品相手国別輸入額を取得。コード490は台湾以外の不特定地域を含み得るため出題・順位対象から除外。 [UN Comtrade の地域区分](https://uncomtrade.org/docs/taiwan-province-of-china-trade-data/)
- USGS Science Data Catalogの直接取得はHTTP 403。ScienceBase、オーストリア財務省World Mining Data、Energy Instituteのデータ配布先への接続はプロキシで失敗。検索索引で原表の所在を確認しました。 [USGSカタログ](https://data.usgs.gov/datacatalog/data/USGS%3A69837e43b66b01367d7ec7c7) · [World Mining Data](https://www.bmf.gv.at/en/topics/mining/mineral-resources-policy/wmd.html) · [Energy Institute](https://www.energyinst.org/statistical-review/resources-and-data-downloads)
- セントクリストファー・ネイビス統計局の2022年国勢調査に宗教所属の図があります。刊行物は複製等に事前同意を求めており、数値の再配布は保留。 [2022年国勢調査概要](https://nia.gov.kn/wp-content/uploads/2026/10/Population-and-Housing-Census-2022.pdf#page=28)

## 追加実装で採用した資料

- EIAの個別APIに続き公開一括ファイルを調査し、`INTL.zip` の取得に成功。原表メタデータで著作権表示が `None` の国別年次系列から、原油・乾性天然ガス・石炭、地熱、総発電設備容量などを収録。EIAの原油貿易旧系列は主要報告国が欠けるため未収録。 [国際エネルギー原表](https://www.eia.gov/opendata/bulk/INTL.zip) · [再利用条件](https://www.eia.gov/about/copyrights_reuse.php)
- FishStatのASFIS原表からマグロ属、タイセイヨウサケ、太平洋サケ類の漁獲と養殖を分離。太平洋サケ類は原表コードで対象を定義し、マスの個別コードを加算しない。 [FAO FishStat Global Production](https://www.fao.org/fishery/static/Data/GlobalProduction_2026.1.0.zip)
- 外務省のセントクリストファー・ネービス基礎データへの対応を修正し、宗教欄を補完。2022年国勢調査図の数値は引き続き保留。イスラエルの地理は公開済みFactbookアーカイブとの対応を修正。 [外務省](https://www.mofa.go.jp/mofaj/area/scn/data.html?newwindow=true) · [World Factbook アーカイブ](https://github.com/factbook/factbook.json)

## 鉱産・工業・エネルギー貿易の補完

- USGSのデータ公開 DOI 10.5066/P1WKQ63T。CC0 1.0の付属メタデータと公表CSVのミラーを取得し、CSV・XMLのSHA-256を記録。2026年5月27日の改訂版レアアースPDFからブラジルの埋蔵量修正を読み取り、世界計の下限記号は分母に使いません。マンガンの採掘は世界表のマンガン含有量、クロムは鉱石重量と酸化物含有量の異なる系列。白金族全体の埋蔵量を別扱い。 [公式データカタログ](https://data.usgs.gov/datacatalog/data/USGS%3A69837e43b66b01367d7ec7c7) · [公表CSVのミラー](https://raw.githubusercontent.com/therealjameswilson/critical-minerals-records-stage-v3/main/data/raw/usgs_mcs2026_commodities_data.csv) · [USGSの刊行物と改訂履歴](https://pubs.usgs.gov/publication/mcs2026)
- OICAのFAQは非商用の利用を認めています。2025年全車種PDFと公開図表から台数を抽出。全車種表では車種範囲の限定行を除外し、乗用車と商用車は公開図表中の個別報告だけを使用。商用車図表の `-1` は欠損です。 [利用条件](https://oica.net/faq/) · [全車種PDF](https://oica.net/wp-content/uploads/2025/11/prod-total-2025.pdf) · [車種別図表を含む公開ページ](https://oica.net/production%20statistics/?jet_blog_ajax=1&nocache=1776041359)
- Energy InstituteのExcel公式配布はこの環境からHTTP 403。2026年版の公開Excelから変換されたJSONを取得し、報告書の原油・石油製品・LNG表の単位と代表値を照合。引用条件はEnergy Institute Statistical Review of World Energy 2026への帰属。原油・精製石油製品は百万t、LNGは標準状態換算の十億m³、いずれも2025年です。公表表と同じ小数第1位に丸め、地域集計で国別順位を判断できない表は部分収録。 [公式配布](https://www.energyinst.org/statistical-review/resources-and-data-downloads) · [Excel変換JSON](https://raw.githubusercontent.com/hall-brad/energy-statistical-review-dashboard/main/ei_data.json) · [原油・精製石油製品](https://gegenwind-straubenhardt.de/rc_images/2026_07_28_statistical_review_of_world_energy_2026.pdf#page=44) · [LNG](https://gegenwind-straubenhardt.de/rc_images/2026_07_28_statistical_review_of_world_energy_2026.pdf#page=54) · [引用条件](https://gegenwind-straubenhardt.de/rc_images/2026_07_28_statistical_review_of_world_energy_2026.pdf#page=85)
- UN Comtrade 2024年HS 2022の原表から、LNG（271111）、気体の天然ガス（271121）、石油製品（2710）、商船（8901）、合成短繊維（5503）、衣類（61、62）を抽出。報告国の一部に限定。気体天然ガスの重量には不整合の疑いがあり、全車種の貿易台数には主要報告国の数量欄の欠損があるため保留しています。 [UN Comtrade API](https://comtradeapi.un.org/) · [再配布条件](https://uncomtrade.org/docs/re-dissemination-of-data/)
- ウランの採掘量についてWorld Nuclear Associationとブラジル鉱業庁の公開表の所在を確認。配布先からの原表取得はHTTP 403。BGS World Mineral Productionの代替PDFも接続時HTTP 403でした。NEA・IAEAの確認回収可能資源は、費用条件付きの資源区分として今後調査します。 [WNA 公開表](https://world-nuclear.org/information-library/facts-and-figures/uranium-production-by-country) · [WNA 利用条件](https://world-nuclear.org/general/permission-for-use-of-content) · [ブラジル鉱業庁](https://www.gov.br/anm/en/brazilian-mineral-summary-2026/uranium.pdf) · [BGS原表PDF](https://nora.nerc.ac.uk/id/eprint/541620/1/WMP_2020%20to%202024.pdf)
- 造船の建造量はUNCTAD掲載の総トン数のシリーズを調査。Clarksons由来の集計の再利用条件を確認できていないため、収録したHS 8901貿易とは別に保留。 [UNCTAD 建造統計](https://stats.unctad.org/shipbuilding)
- 日本は外務省の国連演説、スウェーデンは議会サイトで法令第2条を確認。各国カードでは確認できた記述に出典を付け、全国構成の割合は未確認として表示。スウェーデン政府法令集と議会のHTML直接取得はHTTP 403でした。 [日本外務省](https://www.mofa.go.jp/mofaj/press/enzetsu/un_121022_jp.html) · [スウェーデン議会](https://www.riksdagen.se/sv/dokument-och-lagar/dokument/svensk-forfattningssamling/lag-2009724-om-nationella-minoriteter-och_sfs-2009-724/)
