"""Normalize freely accessible electricity, steel and merchandise tables."""
import csv
import html
import re
from collections import defaultdict
from urllib.parse import urlencode

from common import fingerprint, read, source
from indicators import HS

COMTRADE='https://comtradeapi.un.org/public/v1/preview/C/A/HS?'
EMBER='https://raw.githubusercontent.com/ember-energy/ember-data-api/main/data/api_generation_yearly.csv'
STEEL='https://worldsteel.org/data/world-steel-in-figures/world-steel-in-figures-2026/'
ENERGY_TRADE_GAPS={
    '271111':'ロシアなど主要供給国の直接報告と、一部統計地域の帰属を確認できません。',
    '271121':'主要取引国に非報告・数量の欠損があり、天然ガス全体にはLNGも含まれます。',
    '2710':'ロシアなど主要供給国の直接報告がなく、石油製品の対象はHS 2710の範囲です。',
}
NEW_INDUSTRIAL_TRADE={'8901','5503','61','62'}
FUELS={
    'Coal':'石炭火力', 'Gas':'天然ガス火力', 'Fossil':'火力（化石燃料）', 'Nuclear':'原子力',
    'Hydro':'水力', 'Solar':'太陽光', 'Wind':'風力', 'Bioenergy':'バイオエネルギー',
    'Other Renewables':'その他の再生可能電源（地熱を含む）',
}


def trade_url(code, flow):
    return COMTRADE + urlencode(dict(period=2024,cmdCode=code,flowCode=flow,partnerCode=0,
                                    partner2Code=0,customsCode='C00',motCode=0,maxRecords=500))


def trade(raw,date,eligible,codes,emit,items,sources,add,missing):
    # Comtrade reporting identifiers for statistical areas that use a special code.
    reporters={int(k):v for k,v in codes.items()}
    reporters.update({251:'FRA',699:'IND',757:'CHE',579:'NOR',842:'USA',826:'GBR'})
    # Comtrade's "Other Asia, nes" is retained as an excluded statistical area.
    reporters.pop(490,None)
    for code,(category,item,name) in HS.items():
        for flow in ('M','X'):
            direction='輸入' if flow=='M' else '輸出'
            path=raw/'com'/f'{code}-{flow}'
            data={}
            if path.exists():
                try:
                    data=read(path)
                except ValueError:
                    pass
            if not data.get('data') or data.get('count')!=len(data['data']) or data['count']>=500:
                for suffix in ('量','額'):
                    items.append(missing(category,item,name,direction+suffix,
                                        f'UN Comtrade HS 2022 {code}。取得失敗、または抽出上限を超過。'))
                continue
            rows={}
            excluded={}
            for row in data['data']:
                cid=reporters.get(row['reporterCode'])
                valid = row['refYear']==2024 and row['cmdCode']==code and row['flowCode']==flow and                     row['partnerCode']==0 and row['partner2Code']==0 and row['customsCode']=='C00' and row['motCode']==0
                if not valid:
                    raise ValueError(f'Unexpected UN Comtrade dimension: {row}')
                if cid not in eligible:
                    excluded[row['reporterCode']]=row['primaryValue']
                    continue
                if cid in rows:
                    raise ValueError(f'Duplicate UN Comtrade reporter: {cid}, {code}, {flow}')
                rows[cid]=row
            sid=f'comtrade-{code}-{flow}'
            sources.append(source(sid,'UN Comtrade',f'Annual merchandise trade · HS {code} · {flow}',
                                  trade_url(code,flow),date,'UN Comtrade 無償の可視化・分析アプリ利用条件',
                                  tableOrIndicatorCode=code,dataYearOverride=2024,sha256=fingerprint(path),
                                  notes='原表の全件は同梱せず、報告国の対世界系列の上位のみ表示。'))
            by_value=sorted(rows,key=lambda cid:-(rows[cid]['primaryValue'] or 0))[:10]
            if code in {'8703','8704'}:
                items.append(missing(category,item,name,direction+'台数',
                    f'HS 2022 {code}。主要国で台数の単位コード5が欠けるため、比較可能な世界順位を算出できません。'))
            for key,suffix,unit in [('netWgt','量','t'),('primaryValue','額','米ドル')]:
                if code=='271121' and key=='netWgt':
                    items.append(missing(category,item,name,direction+suffix,
                        '気体の天然ガス。正味重量に不整合の疑いがあり、主要国の同一定義の数量を照合できません。'))
                    continue
                table=defaultdict(dict)
                unavailable=[]
                for cid,row in rows.items():
                    value=row[key]
                    if (row['classificationCode']!='H6' or value is None or
                        (key=='netWgt' and value==0 and (row['primaryValue'] or 0)>0)):
                        unavailable.append(cid)
                        continue
                    flag='E' if key=='netWgt' and row['isNetWgtEstimated'] else None
                    add(table,2024,cid,value/1000 if key=='netWgt' else value,flag)
                significant=set(by_value)&set(unavailable)
                if significant:
                    items.append(missing(category,item,name,direction+suffix,
                        '原表で貿易額上位の報告国に欠損または別のHS版があります（'+', '.join(sorted(significant))+'）。'))
                    continue
                if len(table[2024])<10:
                    items.append(missing(category,item,name,direction+suffix,'同じHS版の比較可能な報告国が不足。'))
                    continue
                unit_def='正味重量kgを1000で除しtに換算。' if key=='netWgt' else 'primaryValue、名目米ドル。'
                limits={}
                if code in ENERGY_TRADE_GAPS:
                    limits['quizExclusionReason']=ENERGY_TRADE_GAPS[code]+' 表は原表で比較できる報告国に限ります。'
                elif code in NEW_INDUSTRIAL_TRADE and (set(excluded) or unavailable):
                    limits['quizExclusionReason']='非報告国・対象外の統計地域・比較できない値があり、表は確認できた報告国に限ります。'
                emit(dict(datasetId=f'{sid}-{key.lower()}',category=category,itemId=item,itemNameJa=name,
                          metricKey=f'{flow}-{key}',metric=direction+suffix,
                          definition=f'報告国の対世界{direction}（HS 2022 {code}）。{unit_def}'
                          '2024年抽出時点の報告国を比較し、非報告国、別HS版、対象外地域を除外。'
                          'Other Asia, nes は国コードを割り当てず除外。',
                          unit=unit,commodityCode=code,classificationVersion='HS 2022 (H6)',basis='UN Comtrade annual',
                          sourceIds=[sid],tableOrIndicatorCode=code,reporterCodesExcluded=sorted(excluded),**limits),
                     table,eligible,False)


def electricity(raw,date,eligible,emit,sources,add):
    path=raw/'emberofficial'
    if not path.is_file():
        return
    fuels={**FUELS,'Clean':'クリーン電源（原子力含む）'}
    values=defaultdict(lambda:defaultdict(dict))
    with path.open() as f:
        for row in csv.DictReader(f):
            cid=row['country_code']
            fuel=row['variable']
            year=int(row['year'])
            if fuel not in fuels or year<2019:
                continue
            if row['country_or_region']=='World':
                cid='WLD'
            if cid not in eligible and cid!='WLD':
                continue
            for column in ('generation_twh','share_of_generation_pct','capacity_gw'):
                if row[column]!='':
                    add(values[(fuel,column)],year,cid,float(row[column]),None)
    sid='ember-generation'
    sources.append(source(sid,'Ember','Yearly electricity data · generation and installed capacity',EMBER,date,
                          'CC BY 4.0',sha256=fingerprint(path),
                          notes='Emberの公開API用CSV。国別の欠損は補完しない。'))
    for (fuel,column),table in sorted(values.items()):
        metric,unit={'generation_twh':('発電量','TWh'),'capacity_gw':('設備容量','GW'),
                    'share_of_generation_pct':('発電割合','%')}[column]
        label=fuels[fuel]
        item='electricity-'+fuel.lower().replace(' ','-')
        emit(dict(datasetId=f'ember-{item}-{column}',category='energy',itemId=item,itemNameJa=label,
                  metricKey=column,metric=metric,definition=f'{label}の年間{metric}。Ember系列 {fuel}。',
                  unit=unit,commodityCode=fuel,classificationVersion=None,basis='Ember yearly electricity',
                  sourceIds=[sid],tableOrIndicatorCode=f'{fuel}/{column}'),
             table,eligible,column!='share_of_generation_pct')


def steel(raw,date,eligible,countries,emit,sources,add):
    path=raw/'steel2026'
    if not path.is_file():
        return
    text=path.read_text()
    start=text.find('name="major-steel-producing-countries-2024-and-2025"')
    if start<0:
        return
    table=defaultdict(dict)
    names={c['nameEn']:c['countryId'] for c in countries}
    names.update({'China':'CHN','United States':'USA','Czechia':'CZE','Türkiye':'TUR','Turkey':'TUR','Taiwan, China':'TWN','Taiwan, China ':'TWN',
                  'Viet Nam':'VNM','Iran':'IRN','South Korea':'KOR','Russia':'RUS','World':'WLD'})
    unknown=[]
    for row in re.findall(r'<tr\b[^>]*>(.*?)</tr>',text[start:text.index('</table>',start)],re.S):
        cells=re.findall(r'<td\b[^>]*>(.*?)</td>',row,re.S)
        if len(cells)!=5:
            continue
        clean=lambda v: ' '.join(html.unescape(re.sub(r'<[^>]+>','',v)).split())
        flag='E' if '<sup>e</sup>' in cells[0] else None
        name=clean(re.sub(r'<sup>.*?</sup>','',cells[0]))
        cid=names.get(name)
        if not cid or (cid not in eligible and cid!='WLD'):
            if cells[1].strip():
                rank=int(clean(cells[1]))
                if rank<=10:
                    raise ValueError(f'Unmatched World Steel top-ten reporter {name}')
                unknown.append(name)
            continue
        for year,index in [(2025,2),(2024,4)]:
            value=clean(cells[index]).replace(' ','')
            if re.fullmatch(r'\d+(?:\.\d+)?',value):
                add(table,year,cid,float(value),flag)
    if len(table[2025])<30 or 'WLD' not in table[2025]:
        return
    sid='worldsteel-2026'
    sources.append(source(sid,'World Steel Association (worldsteel)','World Steel in Figures 2026',STEEL,date,
        '出所を各使用箇所で明記し数値を変更しない引用条件',sha256=fingerprint(path),
        notes='主要生産国表の上位値を引用。原表の100万トン数値を変更せず引用。'))
    emit(dict(datasetId='worldsteel-crude-steel',category='industry',itemId='crude-steel',itemNameJa='粗鋼',
              metricKey='production',metric='生産量',definition='世界鉄鋼協会の主要生産国表に基づく年間粗鋼生産量。'
              '表の丸め後に同値のときは同順位。',unit='100万t',commodityCode=None,classificationVersion=None,
              basis='World Steel in Figures',sourceIds=[sid],tableOrIndicatorCode='Major steel-producing countries',
              unmatchedReporters=unknown),table,eligible,True)

DAC = 'https://sdmx.oecd.org/public/rest/data/OECD.DCD.FSD,DSD_DAC1@DF_DAC1,1.8/._Z.11002%2B11010..1160..V?startPeriod=2023&endPeriod=2025'


def development_aid(raw,date,eligible,emit,sources,add):
    path=raw/'dac'
    if not path.is_file():
        return
    measures={
        ('11010','USD','6'):('amount','ODA供与額','100万米ドル','贈与相当額方式の政府開発援助（ODA）。当年米ドル、百万ドル単位。'),
        ('11002','PT_B5G','0'):('gni','ODA対GNI比','%','贈与相当額方式の政府開発援助（ODA）の国民総所得（GNI）比。'),
    }
    table=defaultdict(lambda:defaultdict(dict))
    with path.open() as stream:
        for row in csv.DictReader(stream):
            code=(row['MEASURE'],row['UNIT_MEASURE'],row['UNIT_MULT'])
            if code not in measures or row['DONOR'] not in eligible or not row['OBS_VALUE']:
                continue
            assert row['PRICE_BASE']=='V' and row['FLOW_TYPE']=='1160' and row['SECTOR']=='_Z'
            add(table[code],int(row['TIME_PERIOD']),row['DONOR'],float(row['OBS_VALUE']),row['OBS_STATUS'])
    sid='oecd-dac1'
    sources.append(source(sid,'OECD','DAC1: Flows by provider (ODA+OOF+Private), v1.8',DAC,date,
        'OECD Terms and Conditions §3 Data',sha256=fingerprint(path),tableOrIndicatorCode='DSD_DAC1@DF_DAC1'))
    for dimensions,measure in measures.items():
        key,metric,unit,definition=measure
        emit(dict(datasetId=f'{sid}-{key}',category='economy',itemId='oda',itemNameJa='政府開発援助（ODA）',
                  metricKey=key,metric=metric,definition=definition+' OECD DAC1収録の国別供与者のみ。',
                  unit=unit,commodityCode=None,classificationVersion='OECD DAC1 1.8',basis='ODA grant equivalent',
                  sourceIds=[sid],tableOrIndicatorCode='/'.join(dimensions)),table[dimensions],eligible,False)


def japan_import_url(year):
    return COMTRADE + urlencode(dict(period=year,reporterCode=392,cmdCode='TOTAL',flowCode='M',
                                    partner2Code=0,customsCode='C00',motCode=0,maxRecords=500))


def japan_imports(raw,date,eligible,codes,emit,sources,add):
    partners={int(code):country for code,country in codes.items()}
    partners.update({251:'FRA',699:'IND',757:'CHE',579:'NOR',842:'USA'})
    partners.pop(490,None)
    values=defaultdict(dict)
    for year in (2024,2025):
        path=raw/f'japan-import-{year}'
        if not path.is_file():
            continue
        payload=read(path)
        rows=payload.get('data') or []
        if not rows or len(rows)!=payload.get('count') or len(rows)>=500:
            continue
        for row in rows:
            if (row['refYear'],row['reporterCode'],row['cmdCode'],row['flowCode'],row['classificationCode'],
                row['partner2Code'],row['customsCode'],row['motCode']) != (year,392,'TOTAL','M','H6',0,'C00',0):
                raise ValueError(f'Unexpected Japan import dimension: {row}')
            cid=partners.get(row['partnerCode'])
            if cid in eligible and cid!='JPN':
                add(values,year,cid,row['primaryValue'],None)
    if not values:
        return
    for year in sorted(values):
        sid=f'comtrade-japan-import-{year}'
        sources.append(source(sid,'UN Comtrade',f'Japan merchandise imports by partner, {year}',japan_import_url(year),
            date,'UN Comtrade 無償の可視化・分析アプリ利用条件',sha256=fingerprint(raw/f'japan-import-{year}'),
            tableOrIndicatorCode='392/TOTAL/M',notes='台湾を含み得る相手地域コード490は単一地域に帰属させず、順位の対象外。'))
    sid='comtrade-japan-import'
    reason='台湾などを含み得る相手地域コード490は除外。対象の国・地域に絞った順位のため出題しない。'
    emit(dict(datasetId=sid,category='trade',itemId='japan-import-partners',itemNameJa='日本の主要輸入相手国',
        metricKey='partner-import-value',metric='相手国別の財輸入総額',
        definition='日本報告、全商品（TOTAL）、相手国別の名目米ドル（primaryValue）。サービス貿易、世界計・その他集計を除外。'+reason,
        unit='米ドル',commodityCode='TOTAL',classificationVersion='HS 2022 (H6)',basis='UN Comtrade annual partner',
        sourceIds=[f'{sid}-{max(values)}'],sourceIdsByYear={year:[f'{sid}-{year}'] for year in values},
        tableOrIndicatorCode='392/TOTAL/M',quizExclusionReason=reason),
        values,eligible,False)
