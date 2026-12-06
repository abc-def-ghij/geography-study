"""Import attributable USGS world tables, preserving the original measurement basis."""
import csv
import re
import subprocess
from collections import defaultdict

from common import fingerprint, source

MIRROR = 'https://raw.githubusercontent.com/therealjameswilson/critical-minerals-records-stage-v3/main/data/raw/'
RAW_CSV = MIRROR + 'usgs_mcs2026_commodities_data.csv'
RAW_XML = MIRROR + 'usgs_mcs2026_metadata.xml'
RARE_PDF = MIRROR + 'usgs_mcs2026_rare_earths.pdf'
CATALOG = 'https://data.usgs.gov/datacatalog/data/USGS%3A69837e43b66b01367d7ec7c7'
REPORT = 'https://pubs.usgs.gov/publication/mcs2026'
UNITS = {
    'metric tons':'t', 'thousand metric tons':'千t', 'million metric tons':'百万t',
    'thousand metric dry tons':'千乾燥t', 'kilograms':'kg',
}
# Keyed by the original commodity and exact Statistics_detail column.
METALS = {
    'Copper': ('copper-metal','銅','銅含有量'), 'Gold': ('gold','金','金含有量'),
    'Silver': ('silver','銀','銀含有量'), 'Lead': ('lead','鉛','鉛含有量'),
    'Zinc': ('zinc','亜鉛','亜鉛含有量'), 'Tin': ('tin','スズ','スズ含有量'),
    'Nickel': ('nickel','ニッケル','ニッケル含有量'), 'Cobalt': ('cobalt','コバルト','コバルト含有量'),
    'Lithium': ('lithium','リチウム','リチウム含有量'),
    'Molybdenum': ('molybdenum','モリブデン','モリブデン含有量'),
    'Tungsten': ('tungsten','タングステン','タングステン含有量'),
    'Rare Earths': ('rare-earths','レアアース','希土類酸化物（REO）換算。主にランタノイド・イットリウム'),
    'Phosphate Rock': ('phosphate-rock','リン鉱石','販売可能なリン鉱石の重量'),
    'Graphite (Natural)': ('natural-graphite','天然黒鉛','天然黒鉛の重量'),
    'Antimony': ('antimony','アンチモン','アンチモン含有量'),
    'Fluorspar': ('fluorspar','蛍石','蛍石の重量'),
    'Tantalum': ('tantalum','タンタル','タンタル含有量'),
}
# item ID, label, identifier suffix, displayed metric, measurement basis, category
SPECS = {
    (commodity,detail):(item,label,kind,metric,basis,'mining')
    for commodity,(item,label,basis) in METALS.items()
    for detail,kind,metric in [('Mine production','mine','採掘量'),('Reserves','reserves','埋蔵量')]
}
SPECS.update({
    ('Iron Ore','Mine production: Usable ore'):('iron-ore','鉄鉱石','usable-ore','採掘量（利用可能鉱石）','利用可能鉱石の重量','mining'),
    ('Iron Ore','Mine production: Iron content'):('iron-ore','鉄鉱石','iron-content','採掘量（鉄含有量）','鉄含有量','mining'),
    ('Iron Ore','Reserves (million metric tons): Crude ore'):('iron-ore','鉄鉱石','crude-ore-reserves','埋蔵量（原鉱石）','原鉱石の重量','mining'),
    ('Iron Ore','Reserves (million metric tons): Iron content'):('iron-ore','鉄鉱石','iron-content-reserves','埋蔵量（鉄含有量）','鉄含有量','mining'),
    ('Bauxite','Bauxite, mine production'):('bauxite','ボーキサイト','mine','採掘量','ボーキサイト乾燥重量','mining'),
    ('Bauxite','Bauxite reserves'):('bauxite','ボーキサイト','reserves','埋蔵量','ボーキサイト乾燥重量','mining'),
    ('Chromium','Mine production'):('chromium','クロム鉱石','mine','採掘量','原表脚注の鉱石総重量','mining'),
    ('Chromium','Reserves: Ore'):('chromium','クロム鉱石','ore-reserves','埋蔵量（鉱石重量）','クロム鉱石総重量','mining'),
    ('Chromium','Reserves: Cr2O3 content'):('chromium','クロム鉱石','oxide-reserves','埋蔵量（Cr₂O₃含有量）','酸化クロム（Cr₂O₃）含有量','mining'),
    ('Manganese','Mine production'):('manganese','マンガン鉱石','mine','採掘量','マンガン含有量（原表の世界採掘量の定義）','mining'),
    ('Manganese','Reserves'):('manganese','マンガン鉱石','reserves','埋蔵量','鉱石総重量','mining'),
    ('Potash','Mine production'):('potash','カリウム塩','mine','採掘量','酸化カリウム（K₂O）換算','mining'),
    ('Potash','Reserves, Recoverable ore'):('potash','カリウム塩','ore-reserves','埋蔵量（回収可能鉱石）','回収可能な鉱石重量','mining'),
    ('Potash','Reserves: K2O equivalent'):('potash','カリウム塩','oxide-reserves','埋蔵量（K₂O換算）','酸化カリウム（K₂O）換算','mining'),
    ('Platinum','Mine production: Platinum'):('platinum','白金','mine','採掘量','白金（Pt）含有量','mining'),
    ('Palladium','Mine production: Palladium'):('palladium','パラジウム','mine','採掘量','パラジウム（Pd）含有量','mining'),
    ('Platinum-Group Metals','PGM reserves'):('platinum-group-metals','白金族金属','reserves','埋蔵量','白金族金属全体の含有量','mining'),
    ('Molybdenum','Reserves (thousand metric tons)'):('molybdenum','モリブデン','reserves','埋蔵量','モリブデン含有量','mining'),
    ('Aluminum','Smelter production'):('aluminium-smelter','アルミニウム地金','smelter','一次製錬生産量','一次製錬所の金属生産量','industry'),
    ('Alumina','Alumina, refinery production'):('alumina','アルミナ','refinery','精製生産量','アルミナ乾燥重量','industry'),
    ('Copper','Refinery production'):('refined-copper','精製銅','refinery','精製生産量','製錬・精製後の銅含有量','industry'),
    ('Iron And Steel','Pig iron'):('pig-iron','銑鉄','production','生産量','銑鉄の重量','industry'),
    ('Cement','Cement production'):('cement','セメント','production','生産量','セメントの重量。クリンカー設備能力は別指標','industry'),
})
ALIASES = {
    'China':'CHN', 'United States':'USA', 'Burma':'MMR', 'Congo (Kinshasa)':'COD',
    'Korea, Republic of':'KOR', 'Korea, North':'PRK', 'Côte d’Ivoire':'CIV',
    'Czechia':'CZE', 'Turkey':'TUR',
}
EXCLUDED_AREAS = {'Greenland','New Caledonia'}


def read_world(path):
    with path.open(encoding='cp1252', newline='') as f:
        for row in csv.DictReader(f):
            if row['Section'].startswith('World') and row['Year'] in {'2024','2025'}:
                yield row


def amount(value):
    token=value.strip().replace(',','')
    return float(token) if re.fullmatch(r'\d+(?:\.\d+)?',token) else None


def revised_rare_earths(path):
    if not path.is_file():
        return None
    report=subprocess.check_output(['pdftotext','-layout',str(path),'-'],text=True)
    brazil=re.search(r'^Brazil\s+[\d,]+\s+[\d,]+\s+([\d,]+)\s*$',report,re.M)
    world=re.search(r'^\s*World total \(rounded\)\s+[\d,]+\s+[\d,]+\s+([>\d,]+)\s*$',report,re.M)
    if not brazil or not world or amount(brazil[1])!=11000000 or world[1]!='>75,000,000':
        raise ValueError('Cannot confirm MCS 2026 v1.3 rare-earth revisions')
    return brazil[1],world[1]


def usgs(raw,date,countries,eligible,emit,sources,add,choose_year):
    path=raw/'mcs'
    xml=raw/'mcs-xml'
    if not path.is_file() or not xml.is_file():
        return
    if 'CC0 1.0' not in xml.read_text(errors='replace') or 'P1WKQ63T' not in xml.read_text(errors='replace'):
        raise ValueError('Unverified MCS metadata')
    aliases={c['nameEn']:c['countryId'] for c in countries} | ALIASES
    tables=defaultdict(lambda:defaultdict(dict))
    omitted=defaultdict(lambda:defaultdict(list))
    rare_pdf=raw/'mcs-rare-pdf'
    rare_revision=revised_rare_earths(rare_pdf)
    rare_reserves=('Rare Earths','Reserves')
    for row in read_world(path):
        detail=row['Statistics_detail']
        original_country=row['Country']
        if original_country=='World total':
            detail=re.sub(r'[:,]? rounded$', '', detail)
        series=(row['Commodity'],detail)
        if series not in SPECS:
            continue
        if series==rare_reserves and not rare_revision:
            # The official revision invalidates the February CSV reserves for Brazil.
            continue
        if row['Unit'].strip() not in UNITS:
            raise ValueError(f'Unknown MCS unit: {row}')
        series=(*series,row['Unit'].strip())
        year=int(row['Year'])
        cid=aliases.get(original_country)
        token=row['Value']
        if year==2025 and series[:2]==rare_reserves:
            token={'Brazil':rare_revision[0],'World total':rare_revision[1]}.get(original_country,token)
        value=amount(token)
        if original_country=='World total':
            # An approximate total that explicitly omits countries cannot be used as a global denominator.
            if value is not None and 'excludes' not in row['Notes'].lower():
                add(tables[series],year,'WLD',value,'E' if 'Estimated.' in row['Notes'] else None)
        elif cid in eligible and value is not None:
            add(tables[series],year,cid,value,'E' if 'Estimated.' in row['Notes'] else None)
        elif cid in eligible or original_country=='Other countries' or original_country in EXCLUDED_AREAS:
            omitted[series][year].append((original_country,row['Value'],value))
        else:
            raise ValueError(f'Unresolved MCS country: {original_country}')

    if not tables:
        return
    sid='usgs-mcs-2026'
    sources.append(source(sid,'U.S. Geological Survey (USGS)','Mineral Commodity Summaries 2026 Data Release',
        CATALOG,date,'CC0 1.0',archiveUrl=RAW_CSV,metadataUrl=RAW_XML,sha256=fingerprint(path),
        metadataSha256=fingerprint(xml),notes='DOI 10.5066/P1WKQ63T。公式CSVの公開ミラーと付属メタデータを取得。個別に定義が異なる列は分離。'))
    rare_id='usgs-mcs-2026-rare-earths-v1-3'
    if rare_revision:
        sources.append(source(rare_id,'U.S. Geological Survey (USGS)','Mineral Commodity Summaries 2026 v1.3 · Rare Earths',
            REPORT,date,'米国連邦政府の公有資料',archiveUrl=RARE_PDF,sha256=fingerprint(rare_pdf),
            notes='2026年5月27日改訂。ブラジルの埋蔵量を1,100万tに更新。世界計は下限値としてのみ公表。'))
    for (commodity,detail,raw_unit),table in sorted(tables.items()):
        item,label,key,metric,basis,category=SPECS[commodity,detail]
        years=sorted(table,reverse=True)
        year,_=choose_year(table,eligible,years,.9)
        if year is None:
            continue
        named=sorted((v for cid,(v,_) in table[year].items() if cid in eligible), reverse=True)
        cutoff=named[9] if len(named)>=10 else 0
        gaps=omitted[commodity,detail,raw_unit][year]
        uncertain=any(v is None and token.strip() not in {'—','-','–'} for _,token,v in gaps)
        pooled=sum(v for _,_,v in gaps if v is not None)
        reasons=[]
        if uncertain:
            reasons.append('非公表・不明・下限のみの値を除外したため世界順位は確定しません。')
        if pooled and pooled>=cutoff:
            reasons.append('その他の国・対象外地域の集計が順位に影響し得ます。')
        if len(named)<10:
            reasons.append('原表で数値を個別確認できる対象国・地域が10件未満です。')
        qualifier=' '.join(reasons)
        definition=f'USGS MCS 2026の{metric}。{basis}。原表の {detail} 列を使用。'
        if qualifier:
            definition+=' 表は個別に確認できた国・地域の順位。'
        meta=dict(datasetId=f'usgs-mcs-{item}-{key}',category=category,itemId=item,itemNameJa=label,
            metricKey=key,metric=metric,definition=definition,unit=UNITS[raw_unit],commodityCode=commodity,
            classificationVersion='USGS Mineral Commodity Summaries 2026',basis=basis,
            sourceIds=[sid,rare_id] if (commodity,detail)==rare_reserves else [sid],
            tableOrIndicatorCode=f'{commodity} / {detail}',originalUnit=raw_unit,
            sourceOmissions=[{'reporter':country,'token':token} for country,token,_ in gaps])
        if qualifier:
            meta['quizExclusionReason']=qualifier
        emit(meta,table,eligible,True)
