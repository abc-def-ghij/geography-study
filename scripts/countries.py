"""Combine Natural Earth geometry and attributed country profile fields."""
import html
import re
import unicodedata
import zipfile
from collections import defaultdict

from common import DATA, DOCS, MOFA, NATURAL, arguments, read, source, write
from lessons import LESSONS, REFERENCE_ONLY
from demographics import note as demographic_note

CORE_EXTRA = set('CHN FRA FIN DNK GBR NLD USA AUS NZL ISR PSX KAZ CUB'.split())
REGIONS = {
    'Asia': 'アジア', 'Europe': 'ヨーロッパ', 'Africa': 'アフリカ',
    'North America': '北アメリカ', 'South America': '南アメリカ', 'Oceania': 'オセアニア',
}
REGION_BOXES = {
    'Asia': [515, 20, 485, 242.5], 'Europe': [388, 21, 345, 172.5],
    'Africa': [369, 119, 394, 197], 'North America': [0, 0, 500, 250],
    'South America': [190, 182, 307, 153.5], 'Oceania': [735, 244, 265, 132.5],
}
CAPITAL_ROLES = {
    'BOL': [('ラパス', '行政'), ('スクレ', '憲法上')],
    'ZAF': [('プレトリア', '行政'), ('ケープタウン', '立法'), ('ブルームフォンテーン', '司法')],
    'SWZ': [('ムババーネ', '行政'), ('ロバンバ', '王宮・立法')],
    'NLD': [('アムステルダム', '首都'), ('ハーグ', '政府所在地')],
    'BEN': [('ポルトノボ', '首都'), ('コトヌー', '政府所在地')],
    'CIV': [('ヤムスクロ', '首都'), ('アビジャン', '政府機能の一部')],
    'LKA': [('スリジャヤワルダナプラコッテ', '立法'), ('コロンボ', '商業・行政機能の一部')],
    'MYS': [('クアラルンプール', '首都'), ('プトラジャヤ', '行政')],
    'CHL': [('サンティアゴ','首都'),('バルパライソ','国会所在地')],
    'MMR': [('ネーピードー','行政首都'),('ヤンゴン','旧首都')],
    'NRU': [('ヤレン地区','政府所在地。公式首都なし')],

}
CAPITAL_REVIEW = set('ISR PSE IDN GNQ YEM NRU CHE TZA SSD MNE MMR BDI BTN SVN LBY SDN AFG'.split())
GEC = {'ISR':'is','NOR':'no','PSE':None,'SSD':'od','SRB':'ri','ROU':'ro','KOS':'kv','VAT':'vt','TLS':'tt',
       'MNE':'mj','BES':None,'COD':'cg','COG':'cf','ERI':'er','FLK':'fk','TWN':'tw'}
# Slugs that differ from short or formal Natural Earth names.
SLUGS = """
AFG afghanistan AGO angola ALB albania AND andorra ARE uae ARG argentine
ATG antigua BFA burkinafaso BIH bih BHR bahrain BHS bahamas BLR belarus
BOL bolivia BRB barbados BRN brunei BWA botswana CAF car CAN canada
CHE switzerland CHN china CIV cote_d CHL chile COD congo_min COG congo
COM comoros CPV cv CRI costarica CUB cuba CZE czech DEU germany
DMA dominica DOM dominican_rep DNK denmark DZA algeria EGY egypt
ESP spain ETH ethiopia FIN finland FRA france FSM micronesia
GBR uk GEO georgia GHA ghana GMB gambia GNB guinea_b GNQ eq_guinea
GNQ eq_guinea GRC greece GRD grenada GTM guatemala GUY guyana HRV croatia HUN hungary
IDN indonesia IRN iran ISR israel ITA italy JAM jamaica JOR jordan
KAZ kazakhstan KEN kenya KGZ kyrgyz KHM cambodia KIR kiribati KNA scn
KOR korea KWT kuwait LAO laos LBN lebanon LBR liberia LCA s_lucia
KOS kosovo LKA srilanka LSO lesotho LTU lithuania LVA latvia MAR morocco MDA moldova
MDG madagascar MDV maldives MEX mexico MHL marshall MKD macedonia
MMR myanmar MNE montenegro MNG mongolia MOZ mozambique MRT mauritania
MUS mauritius MYS malaysia NAM namibia NER niger NGA nigeria NLD netherlands
NOR norway NRU nauru NZL nzl PAK pakistan PER peru PHL philippines
PNG png PRK n_korea PRT portugal PRY paraguay PSE plo QAT qatar
ROU romania RUS russia RWA rwanda SAU saudi SDN sudan SGP singapore
SLB solomon SLE s_leone SLV el_salvador SMR sanmarino_r SOM somali
SRB serbia SSD s_sudan STP stp SUR suriname SVK slovak SVN slovenia
SWE sweden SWZ swaziland SYC seychelles SYR syria TCD chad TJK tajikistan
TLS easttimor TON tonga TTO trinidad TUR turkey TUV tuvalu TWN taiwan TZA tanzania
UKR ukraine URY uruguay USA usa UZB uzbekistan VAT vatican VCT svg
VNM vietnam VUT vanuatu WSM samoa ZAF s_africa ZMB zambia ZWE zimbabwe
"""
tokens = SLUGS.split()
SLUGS = dict(zip(tokens[::2], tokens[1::2]))


def clean(value):
    return ' '.join(html.unescape(re.sub(r'<[^>]*>', ' ', value or '')).split())


def norm(value):
    return re.sub(r'[^a-z0-9]', '', unicodedata.normalize('NFKD', value).lower())


def short(value):
    return clean(value)[:1200]


def dated(text):
    normalized = unicodedata.normalize('NFKC', text)
    years = re.findall(r'(?<![0-9A-Za-z])(?:19|20)[0-9]{2}(?:\b|(?=年))', normalized)
    return int(years[-1]) if years else None


def datum(text, sid, note=None):
    return {'name':text, 'sourceIds':[sid], 'year':dated(text), 'note':note}


def mofa_fields(page):
    sections = {}
    if not page.is_file():
        return sections
    content = page.read_text(encoding='utf-8', errors='replace')
    for match in re.finditer(r'<h3\b[^>]*>(.*?)</h3>(.*?)(?=<h[23]\b|</article>|\Z)', content, re.S):
        heading = re.sub(r'^\d+[\s　．.]*', '', clean(match[1]))
        if heading.startswith('人種・民族'):
            heading = '民族'
        if heading.startswith('パレスチナ自治政府所在地'):
            heading = '首都'
        key = next((field for field in ('首都','民族','言語','宗教','主要産業','主要貿易品目') if heading.startswith(field)), None)
        if key is None or key in sections:
            continue
        values = [clean(text) for text in re.findall(r'<(?:p|li|dd)\b[^>]*>(.*?)</(?:p|li|dd)>', match[2], re.S)]
        values = [text for text in values if text and 'ページトップ' not in text]
        if values and len(' '.join(values)) < 600:
            sections[key] = ' ／ '.join(values)
    return sections


def field(profile, chapter, key):
    return profile.get(chapter, {}).get(key, {})


def map_id(properties):
    code = properties['ISO_A3_EH']
    return properties['ADM0_A3'] if code == '-99' else code


def is_core(properties):
    code = properties['ADM0_A3']
    return code in CORE_EXTRA or (properties['TYPE'] == 'Sovereign country' and code not in {'SOL','CYN','TWN'})


def point(coords):
    return [(coords[0] + 180) * 1000 / 360, (90 - coords[1]) * 500 / 180]


def path_data(geometry):
    polygons = geometry['coordinates']
    if geometry['type'] == 'Polygon':
        polygons = [polygons]
    parts = []
    extents = []
    for poly in polygons:
        for index, ring in enumerate(poly):
            coords = [tuple(round(v, 2) for v in point(pair)) for pair in ring]
            coords = [p for i, p in enumerate(coords) if i == 0 or p != coords[i-1]]
            if len(set(coords)) < 3:
                continue
            parts.append('M' + ' '.join(f'{x:g},{y:g}' for x, y in coords) + 'Z')
            if index == 0:
                xs, ys = zip(*coords)
                extents.append((min(xs), min(ys), max(xs), max(ys)))
    return ''.join(parts), extents


def coords(text):
    return [(int(deg) + int(minutes)/60) * (-1 if sign in 'SW' else 1)
            for deg, minutes, sign in re.findall(r'(\d+)\s+(\d+)\s*([NSEW])', text)][::-1] or None


def main():
    args = arguments()
    raw = args.raw
    date = args.date
    countries, sources, shapes = [], [], []
    geographies = read(raw/'ne')['features']
    low_resolution = {f['properties']['ADM0_A3']: f['geometry'] for f in read(raw/'ne50')['features']}
    cities = defaultdict(dict)
    city_file = raw/'citiesfull'
    if city_file.exists():
        for feature in read(city_file)['features']:
            props = {k.lower():v for k,v in feature['properties'].items()}
            if not props.get('name_ja'):
                continue
            for key in ('name','nameascii','name_en','namealt'):
                if props.get(key):
                    cities[props.get('adm0_a3')][norm(props[key])] = props['name_ja']
    profiles = {}
    with zipfile.ZipFile(raw/'factbook') as archive:
        rev = archive.comment.decode('ascii', errors='ignore').strip()
        ref = rev if re.fullmatch('[0-9a-f]{40}', rev) else 'master'
        for file in archive.namelist():
            if file.endswith('.json'):
                profiles[file.rsplit('/',1)[-1][:2]] = (file.split('/',1)[1], read_bytes(archive, file))
    sources.extend([
        source('ne', 'Natural Earth', 'Admin 0 Countries 1:10m / 1:50m (v5.1.2)',
               NATURAL + 'ne_10m_admin_0_countries.geojson', date, 'Public domain',
               notes='Natural Earth default de facto borders。縮尺差があり、政治的地位を示すものではありません。'),
        source('ne-cities', 'Natural Earth', 'Populated Places 1:10m (v5.1.2)',
               NATURAL + 'ne_10m_populated_places.geojson', date, 'Public domain'),
        source('un-m49', '国連統計部', 'M49 統計地域コード',
               'https://unstats.un.org/unsd/methodology/m49/overview/', date, '国・地域コードを参照'),
    ])
    for geo in geographies:
        p = geo['properties']
        ne_id = p['ADM0_A3']
        cid = map_id(p)
        core = is_core(p)
        selected = core or cid in {'TWN','KOS'}
        actual = geo['geometry']
        geometry = low_resolution.get(ne_id, actual)
        d, bounds = path_data(geometry)
        if not d:
            d, bounds = path_data(actual)
        if not bounds:
            continue
        x1,y1,x2,y2 = max(bounds, key=lambda b:(b[2]-b[0])*(b[3]-b[1]))
        w,h = x2-x1,y2-y1
        center = [(x1+x2)/2, (y1+y2)/2]
        if p.get('LABEL_X') is not None and w < 18 and h < 18:
            center = point((p['LABEL_X'],p['LABEL_Y']))
            if not (x1-3 <= center[0] <= x2+3 and y1-3 <= center[1] <= y2+3):
                center = [(x1+x2)/2, (y1+y2)/2]
        shapes.append(dict(id=cid if selected else f'geo-{ne_id}', d=d,
                           center=[round(v,2) for v in center], extent=[round(w,2),round(h,2)],
                           small=selected and max(w,h) < 18))
        if not selected:
            continue
        name = p['NAME_JA'] or p['NAME']
        name = {'TWN':'台湾','KOS':'コソボ','VAT':'バチカン','PSE':'パレスチナ','GBR':'イギリス','USA':'アメリカ合衆国',
                'CIV':'コートジボワール','TLS':'東ティモール','COD':'コンゴ民主共和国','COG':'コンゴ共和国'}.get(cid,name)
        region = p['CONTINENT']
        slug = SLUGS.get(cid,norm(p['NAME_EN'] or p['NAME']))
        mofa = mofa_fields(raw/'mofa-pages'/slug)
        mofa_id = f'mofa-{cid}'
        if mofa:
            mofa_url = MOFA + slug + '/data.html'
            # The official query variant successfully supplied this profile.
            if cid == 'KNA':
                mofa_url += '?newwindow=true'
            sources.append(source(mofa_id,'外務省',f'{name} 基礎データ',mofa_url,
                                  date,'公共データ利用規約 1.0',notes='簡潔な項目の抜粋。'))
        profile_path, profile = profiles.get(GEC.get(cid,p['FIPS_10'].lower()),('',''))
        profile = profile or {}
        sid = f'cia-{cid}'
        if profile:
            sources.append(source(sid,'CIA / factbook.json',f'{name} World Factbook（アーカイブ）',
                                  f'https://github.com/factbook/factbook.json/blob/{ref}/{profile_path}',
                                  date,'Public domain / CC0',notes='アーカイブ。項目内の参照年を優先。'))
        country_name = field(profile,'Government','Country name')
        aliases = [p['FORMAL_EN'], p['NAME_ALT'], country_name.get('conventional long form',{}).get('text'),
                   {'GBR':'英国 UK','USA':'米国 USA','PRK':'朝鮮民主主義人民共和国 北朝鮮',
                    'CZE':'チェコ共和国 Czechia','SWZ':'スワジランド','MMR':'ビルマ','TUR':'トルコ Türkiye',
                    'KOR':'韓国 Republic of Korea','CHN':'中国 China','THA':'タイ Thailand',
                    'VAT':'聖座 Holy See','PSE':'パレスチナ国'}.get(cid)]
        aliases = list(dict.fromkeys(clean(x) for x in aliases if x and x.lower() not in {'none',name.lower()}))
        capital = field(profile,'Government','Capital')
        cap_en = clean(capital.get('name',{}).get('text'))
        position = coords(capital.get('geographic coordinates',{}).get('text',''))
        caps = []
        if cid in CAPITAL_ROLES and cap_en:
            caps = [dict(nameJa=ja, nameEn=None, role=role, coordinates=position if i == 0 and cid not in {'LKA','MMR','NRU'} else None,
                         sourceId=sid) for i,(ja,role) in enumerate(CAPITAL_ROLES[cid])]
        elif cid in {'KAZ','UKR','GNQ'} and mofa.get('首都'):
            ja,en = {'KAZ':('アスタナ','Astana'),'UKR':('キーウ','Kyiv'),
                     'GNQ':('シウダ・デ・ラ・パス','Ciudad de la Paz')}[cid]
            if mofa['首都'].startswith(ja):
                caps = [dict(nameJa=ja,nameEn=en,role=None,coordinates=position if cid!='GNQ' else None,sourceId=mofa_id)]
                cap_en = en
        elif cid == 'PSE' and mofa.get('首都'):
            un_id = 'un-palestine-status'
            sources.append(source(un_id,'国連パレスチナ人民の不可譲の権利の行使に関する委員会',
                       'Key issues at stake','https://www.un.org/unispal/permanent-status-issues/',
                       date,'公開資料に基づく要約'))
            caps = [
                dict(nameJa='東エルサレム',nameEn='East Jerusalem',role='パレスチナ側が首都とする。地位は係争中',coordinates=None,sourceId=un_id),
                dict(nameJa='ラマッラ',nameEn='Ramallah',role='パレスチナ自治政府所在地',coordinates=None,sourceId=mofa_id),
            ]
        elif cap_en and cap_en.lower() not in {'none','na','n/a'}:
            cap_short = re.split(r'\s*\(|;',cap_en)[0].strip()
            cap_ja = cities[ne_id].get(norm(cap_short))
            official = mofa.get('首都','')
            if official and len(official) <= 35 and not re.search(r'[。；、／：・]|暫定|移転', official):
                simple = re.fullmatch(r'([^（(]+)(?:[（(][A-Za-z .\-]+[）)])?', official)
                if simple:
                    cap_ja = simple[1]
            cap_ja = {'JPN':'東京','VAT':'バチカン市国','USA':'ワシントンD.C.','DNK':'コペンハーゲン',
                      'GBR':'ロンドン','KOR':'ソウル','PRK':'平壌','CHN':'北京','GNQ':'シウダー・デ・ラ・パス' if official.startswith('シウダー') else cap_ja}.get(cid,cap_ja)
            label = cap_en if re.search(r';|\b(?:seat|claimed|administrative|legislative)\b',cap_en) else cap_ja or cap_short
            caps = [dict(nameJa=label, nameEn=cap_en, role=None, coordinates=position,
                         sourceId=sid, labelSourceId=mofa_id if official and cap_ja and official.startswith(cap_ja) else 'ne-cities' if cap_ja else sid)]
        elif mofa.get('首都'):
            caps = [dict(nameJa=mofa['首都'], nameEn=None, role=None, coordinates=None, sourceId=mofa_id)]
        result = dict(countryId=cid, nameJa=name, nameEn=p['NAME_EN'] or p['NAME'],
                      aliases=aliases, regionId=region, mapId=cid, sourceId='ne',
                      m49=None if p['ISO_N3_EH']=='-99' else p['ISO_N3_EH'],
                      status='observer' if cid in {'VAT','PSE'} else 'member' if core else 'region',
                      capitals=caps or None,
                      capitalQuiz=bool(caps and len(caps)==1 and cap_en and caps[0]['nameJa'] not in (name,cap_en) and
                                       cid not in CAPITAL_REVIEW and not re.search(r'[;(]|capital|seat',cap_en,re.I)),
                      capitalNote=mofa.get('首都') if cid in CAPITAL_REVIEW or cid in CAPITAL_ROLES or cid=='KAZ' else None,
                      capitalNoteSource=mofa_id if mofa.get('首都') else None)
        result['politicalNote'] = {
            'TWN':'台湾は学習上の地域として収録。政治的地位について見解が分かれています。',
            'KOS':'コソボは学習上の地域として収録。国家承認の有無は国によって異なります。',
            'PSE':'国連の非加盟オブザーバー国。エルサレムの地位と境界は最終的な解決が争点です。',
            'ISR':'エルサレムを首都としています。市の地位は争点で、国によって扱いが異なります。',
        }.get(cid)
        for ja,key,app_key in [('言語','Languages','languages'),('民族','Ethnic groups','ethnicGroups'),
                               ('宗教','Religions','religions')]:
            entry = field(profile,'People and Society',key)
            note = clean(entry.get('note',''))
            if key == 'Languages':
                entry = entry.get('Languages', entry)
            value = short(entry.get('text'))
            if key == 'Ethnic groups' and cid in {'CHN','EGY','SVK','THA'} and mofa.get(ja):
                # These headings describe ethnic groups, independently of Factbook's classification.
                result[app_key] = [datum(mofa[ja],mofa_id)]
                continue
            if key == 'Ethnic groups' and (cid in {'JPN','VAT'} or re.search(r'\b(?:nationality|nationalities|country of birth)\b', note+' '+value,re.I)):
                result[app_key] = None
                if profile:
                    basis = '出生国別' if 'country of birth' in note.lower() else '国籍別'
                    result['ethnicityGap'] = datum(f'参照資料の集計区分は{basis}です。民族別の全国構成は未確認です。',sid)
                continue
            if ja in mofa and len(mofa[ja]) <= 310 and (key != 'Ethnic groups' or not re.search('国籍別|出生国',mofa[ja])):
                result[app_key] = [datum(mofa[ja],mofa_id)]
            else:
                result[app_key] = [datum(value,sid,short(note) or None)] if value and value.lower() not in {'na','n/a','none'} else None
        ethnicity_note = demographic_note(raw,args.date,cid,sources)
        if ethnicity_note:
            result['ethnicityNote'] = ethnicity_note
        industries = []
        for key, label in [('Agricultural products','主な農畜産品'),('Industries','工業・サービス'),
                           ('Exports - commodities','主要輸出品'),('Imports - commodities','主要輸入品')]:
            item = field(profile,'Economy',key)
            text = short(item.get('text'))
            if key == 'Industries' and mofa.get('主要産業') and len(mofa['主要産業']) <= 220:
                industries.append(dict(category='主要産業',**datum(mofa['主要産業'],mofa_id)))
            elif text and text.lower() not in {'na','n/a','none'}:
                # Remove parentheticals that claim unverified worldwide ranks.
                if key == 'Industries':
                    text = re.sub(r"\s*\([^()]*(?:world.s|largest|leading)[^()]*\)",'',text,flags=re.I)
                industries.append(dict(category=label,**datum(text,sid,short(item.get('note')) or None)))
        result['industries'] = industries or None
        facts = []
        if cid == 'PSE' and mofa.get('首都'):
            facts.append(dict(factId='PSE:territory',text='ヨルダン川西岸地区とガザ地区に分かれる。',
                              category='地域',sourceIds=[mofa_id],year=None))
        for key, label in [('Terrain','地形'),('Climate','気候'),('Natural resources','天然資源')]:
            text = short(field(profile,'Geography',key).get('text'))
            if text and text.lower() not in {'na','n/a','none'}:
                facts.append(dict(factId=f"{cid}:{key.lower().replace(' ','-')}",text=text,
                                  category=label,sourceIds=[sid],year=dated(text)))
        if cid in LESSONS:
            field_name,summary = LESSONS[cid]
            if field(profile,'Geography',field_name).get('text'):
                facts.insert(0,dict(factId=f'{cid}:reviewed-geography',text=summary,category='地理の要点',
                                    sourceIds=[sid],year=None,quizClue=cid not in REFERENCE_ONLY,sourceField=f'Geography / {field_name}'))
        result['facts'] = facts or None
        countries.append(result)
    assert len(countries) == 197 and len({x['countryId'] for x in countries}) == 197
    assert sum(x['status']=='member' for x in countries)==193
    write(DATA/'countries.json',dict(schemaVersion=1, regions=REGIONS, countries=sorted(countries,key=lambda x:x['countryId'])))
    write(DOCS/'maps/world.json',dict(schemaVersion=1,features=shapes,regions=REGION_BOXES))
    path_markup = ''.join(f'<path d="{s["d"]}"/>' for s in shapes)
    (DOCS/'maps/world.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 500" role="img" aria-label="Natural Earth 世界地図">'
        '<rect width="1000" height="500" fill="#dfedf5"/><g fill="#f9faf0" fill-rule="evenodd" stroke="#526d79" stroke-width=".35">'
        +path_markup+'</g></svg>\n')
    write(raw/'country-sources.json',sources)


def read_bytes(archive, file):
    import json
    return json.loads(archive.read(file))


if __name__ == '__main__':
    main()
