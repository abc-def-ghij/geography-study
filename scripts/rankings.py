"""Normalize original tables and generate within-year country rankings."""
import csv
import math
import re
import zipfile
from collections import defaultdict

from common import DATA, FAO, WB, arguments, fingerprint, read, source, write
from indicators import AGRICULTURE, COVERAGE, FORESTRY, LIVESTOCK, WDI
from extra_statistics import development_aid, electricity, japan_imports, steel, trade
from oica import production as oica_production
from energy_institute import trade_tables as ei_trade
from fishstat import fishstat
from eia import eia
from usgs import usgs

FAO_FILES = {
 'fao':'Production_Crops_Livestock_E_All_Data_(Normalized).zip',
 'trade':'Trade_CropsLivestock_E_All_Data_(Normalized).zip',
 'forest':'Forestry_E_All_Data_(Normalized).zip',
 'fertilizer':'Inputs_FertilizersProduct_E_All_Data_(Normalized).zip',
 'food-balance':'FoodBalanceSheets_E_All_Data_(Normalized).zip',
}
METRICS = {'Production':'生産量','Stocks':'飼育頭羽数','Import quantity':'輸入量','Export quantity':'輸出量'}
WB_LABELS = dict(zip(WDI,[
 '年央人口','人口密度','人口増加率','出生率','合計特殊出生率','高齢化率','都市人口比率','出生時平均余命',
 '名目GDP','1人当たりGDP（名目）','1人当たりGDP（PPP）','農林水産業の対GDP比','鉱工業・建設業等の対GDP比',
 'サービス業の対GDP比','農業就業者比率','工業就業者比率','サービス業就業者比率','輸出額','輸入額',
 '国際観光客到着数','漁獲量','養殖生産量','漁獲・養殖生産量','発電量','石炭火力の割合','ガス火力の割合',
 '石油火力の割合','原子力の割合','水力の割合','再生可能電力の割合','対GDP比','対GDP比',
]))
FERTILIZERS = {
    '4001': ('fertilizer-urea', '肥料（尿素）'),
    '4002': ('fertilizer-ammonium-sulphate', '肥料（硫酸アンモニウム）'),
    '4011': ('phosphate-rock', 'リン鉱石'),
    '4016': ('fertilizer-potassium-chloride', '肥料（塩化カリウム）'),
    '4021': ('fertilizer-npk', '肥料（NPK複合）'),
    '4022': ('fertilizer-dap', '肥料（リン酸二アンモニウム）'),
    '4023': ('fertilizer-map', '肥料（リン酸一アンモニウム）'),
}
FAO_TITLES = {
    'fao':'Crops and livestock products', 'trade':'Crops and livestock products trade',
    'forest':'Forestry production and trade', 'fertilizer':'Fertilizers by Product',
    'food-balance':'Food Balances (2010-)',
}
RECENT = re.compile(rb',"20(?:19|2[0-9])","20(?:19|2[0-9])",')
METRIC_CODE = {'Production':'production','Stocks':'stocks','Import quantity':'imports','Export quantity':'exports'}


def source_years(rows, eligible, years, min_ratio):
    """Return latest year retaining reporting coverage and prior top reporters."""
    max_count = max((len(rows[y].keys() & eligible) for y in years), default=0)
    for year in years:
        present = rows[year].keys() & eligible
        if len(present) < max(1, math.ceil(max_count*min_ratio)):
            continue
        prior = next((y for y in years if y < year and len(rows[y].keys()&eligible) >= max_count*.9),None)
        if prior:
            top = sorted((i for i in rows[prior] if i in eligible), key=lambda i:-rows[prior][i][0])[:10]
            if any(i not in present for i in top):
                continue
        return year, max_count
    return None, max_count


def calculate(meta, table, eligible, additive, min_ratio=.9):
    years = sorted((y for y in table if table[y].keys() & eligible),reverse=True)
    year, max_count = source_years(table,eligible,years,min_ratio)
    if year is None:
        return
    if 'sourceIdsByYear' in meta:
        meta = dict(meta)
        meta['sourceIds'] = meta.pop('sourceIdsByYear')[year]
    values = table[year]
    order = sorted(((value,cid,flag) for cid,(value,flag) in values.items() if cid in eligible),
                   key=lambda row:(-row[0],row[1]))
    world = values.get('WLD',(None,''))[0] if additive else None
    if not world or world < sum(row[0] for row in order)*.999:
        world = None
    entries = []
    previous = None
    for position,(value,cid,flag) in enumerate(order[:10],1):
        if value != previous:
            rank = position
        entries.append(dict(rank=rank,countryId=cid,value=value,
                            share=round(value/world*100,6) if world else None,flag=flag or None))
        previous = value
    boundary_tie = len(order)>10 and order[9][0]==order[10][0]
    note = f'収録対象のうち値がある {len(order)} か国・地域（調査期間の最大 {max_count}）。未報告は除外。'
    if year < years[0]:
        note += f' {years[0]}年は報告範囲または前年上位国の条件を満たさなかったため、比較可能な年まで遡及。'
    if boundary_tie:
        note += ' 10位相当の同値が表外にもあります。'
    if meta.get('quizExclusionReason'):
        note += ' '+meta['quizExclusionReason']
    return dict(**meta,year=year,worldTotal=world,entries=entries,boundaryTie=boundary_tie,
                rankQuiz=len(order)>=10 and not bool(meta.get('quizExclusionReason')),
                coverageNote=note,eligibleCount=len(order)),order


def add(table, year, cid, value, flag):
    if value is None or not math.isfinite(value):
        return
    if cid in table[year]:
        old = table[year][cid]
        if old != (value,flag):
            raise ValueError(f'Conflicting normalized row: {year} {cid}: {old} and {(value,flag)}')
    table[year][cid]=(value,flag)


def faostat(raw, key, codes, eligible, emit):
    allowed = {'forest': FORESTRY, 'fertilizer': FERTILIZERS}.get(key, {**AGRICULTURE,**LIVESTOCK})
    needle = set(code.encode() for code in allowed)
    values = defaultdict(lambda:defaultdict(dict))
    labels = {}
    unmatched = set()
    with zipfile.ZipFile(raw/key) as zip_file:
        main = next(n for n in zip_file.namelist() if n.endswith('(Normalized).csv'))
        with zip_file.open(main) as stream:
            header = next(stream).decode('latin-1').strip().split(',')
            code_index = header.index('Item Code')
            for raw_line in stream:
                if not RECENT.search(raw_line):
                    continue
                fields = raw_line.split(b'","',code_index+1)
                if len(fields)<=code_index or fields[code_index] not in needle:
                    continue
                row = dict(zip(header,next(csv.reader([raw_line.decode('latin-1')]))))
                code, metric, unit = (row[k] for k in ('Item Code','Element','Unit'))
                if metric not in METRICS or row['Value']=='' or row['Flag'] in {'M','L'}:
                    continue
                m49 = row['Area Code (M49)'].lstrip("'")
                # 'China' is FAOSTAT's aggregate; 'China, mainland' is M49 156.
                if row['Area']=='China':
                    continue
                cid = 'WLD' if row['Area']=='World' else codes.get(m49)
                if not cid:
                    unmatched.add((m49,row['Area']))
                    continue
                labels[code]=row['Item']
                add(values[(code,metric,unit,row['Element Code'])],int(row['Year']),cid,float(row['Value']),row['Flag'])
    names = {'t':'t','m³':'m³','m3':'m³','An':'頭','Head':'頭','1000 An':'千頭・羽','1000 Head':'千頭・羽','1000 No':'千個'}
    for (code,metric,unit,element),table in sorted(values.items()):
        item,label = allowed[code]
        category = 'forestry' if key=='forest' else 'livestock' if code in LIVESTOCK else 'agriculture'
        if key=='fertilizer':
            category='mining' if code=='4011' else 'industry'
        code_metric = METRIC_CODE[metric]
        extra = f'。FAOSTAT品目「{labels[code]}」の原表定義に従います。'
        if category=='livestock' and metric=='Production' and code in {'1035','867','1058','977','1017'}:
            extra += ' 食肉生産はFAOSTATの生産系列で、貿易品目の加工・温度区分とは比較できません。'
            label=label.split('（')[0]+'（FAOSTAT生産系列）'
        if metric.endswith('quantity'):
            extra += ' 対世界の貿易量。貿易額と別系列。'
        if metric=='Stocks':
            extra += ' 生体のみ。食肉生産量と別系列。'
        dataset_id=f'faostat-{key}-{code}-{element}'
        emit(dict(datasetId=dataset_id,category=category,itemId=item,itemNameJa=label,metricKey=code_metric,
                  metric=METRICS[metric],definition=f'{label}の{METRICS[metric]}{extra}',unit=names.get(unit,unit),
                  commodityCode=code,classificationVersion='FAOSTAT品目・要素コード',basis='annual physical quantity',
                  sourceIds=[f'faostat-{key}'], tableOrIndicatorCode=f'{code}/{element}', originalUnit=unit),
             table, eligible, True)
    return sorted(unmatched)


def cereal_self_sufficiency(raw, codes, eligible, emit):
    elements = {'5511','5611','5911'}
    components = defaultdict(dict)
    with zipfile.ZipFile(raw/'food-balance') as archive, archive.open(FAO_FILES['food-balance'].replace('.zip','.csv')) as stream:
        header = next(stream).decode('utf-8-sig').strip().split(',')
        for line in stream:
            if b',"2905",' not in line or not RECENT.search(line):
                continue
            row = dict(zip(header,next(csv.reader([line.decode('latin-1')]))))
            element = row['Element Code']
            country = codes.get(row['Area Code (M49)'].lstrip("'"))
            if (row['Area']=='China' or country not in eligible or element not in elements or
                row['Unit']!='1000 t' or not row['Value'] or row['Flag'] in {'M','L'}):
                continue
            value = float(row['Value'])
            if value < 0:
                continue
            key = (int(row['Year']), country)
            if element in components[key]:
                raise ValueError(f'Duplicate Food Balance component: {key} {element}')
            components[key][element] = (value,row['Flag'])
    values = defaultdict(dict)
    for (year,country), members in components.items():
        if members.keys() != elements:
            continue
        production, imports, exports = (members[code][0] for code in ('5511','5611','5911'))
        supply = production + imports - exports
        if supply > 0:
            add(values,year,country,round(100 * production / supply, 6),'D')
    emit(dict(datasetId='faostat-food-balance-cereal-ssr',category='economy',itemId='cereal-ssr',
        itemNameJa='穀類（ビールを除く）',metric='穀類自給率',metricKey='self-sufficiency',
        definition='重量ベース。生産 ÷（生産＋輸入−輸出）×100。FAOSTAT Food Balancesの穀類（ビールを除く）を同一年・千トンで計算。'
                   '在庫増減は含まない。3項目が揃わない国と分母が0以下の国は除外。輸出が輸入を上回る場合は100％を超え得る。'
                   '食料全体のカロリーベース自給率とは定義が異なる。',
        unit='%',commodityCode='2905',classificationVersion='FAOSTAT Food Balances',
        basis='production / (production + imports - exports)',sourceIds=['faostat-food-balance'],
        tableOrIndicatorCode='2905/5511+5611-5911'),values,eligible,False)


def worldbank(raw, date, eligible, emit, sources):
    for code,(category,item,label,unit,definition,additive) in WDI.items():
        path = raw/'wb'/code
        meta_path = path.with_suffix(path.suffix+'.meta')
        if not path.exists() or not meta_path.exists():
            continue
        data, metadata = read(path), read(meta_path)
        if len(metadata)<2 or not metadata[1] or len(data)<2 or not data[1]:
            continue
        original=metadata[1][0]
        upstream=original['sourceOrganization']
        # The IEA and UN Tourism series require source-specific redistribution review.
        if 'IEA Energy Statistics' in upstream or 'UN Tourism' in upstream:
            continue
        table=defaultdict(dict)
        for row in data[1]:
            cid=row['countryiso3code']
            if cid in eligible or cid=='WLD':
                add(table,int(row['date']),cid,row['value'],row.get('obs_status'))
        sid='wdi-'+code
        sources.append(source(sid,'世界銀行',original['name'],
            WB+f'country/all/indicator/{code}?format=json&source=2&date=2020:2025&per_page=20000',
            date,'World Bank Data Terms / CC BY 4.0',tableOrIndicatorCode=code,
            notes=upstream,definition=original['sourceNote'],metadataUrl=WB+f'indicator/{code}?format=json&source=2'))
        emit(dict(datasetId=sid,category=category,itemId=item,itemNameJa=label,metricKey=code,
                  metric=WB_LABELS[code],definition=definition,unit=unit,commodityCode=None,classificationVersion=None,
                  basis='World Development Indicators annual',sourceIds=[sid],tableOrIndicatorCode=code),
             table,eligible,additive)


def main():
    args=arguments()
    raw=args.raw
    country_rows=read(DATA/'countries.json')['countries']
    eligible={c['countryId'] for c in country_rows} - {'VAT','KOS'}
    codes={c['m49']:c['countryId'] for c in country_rows if c['m49']}
    sources=read(raw/'country-sources.json')
    rankings, evidence, items = [], {}, []
    unmatched={}

    def emit(meta, table, members, additive):
        result=calculate(meta,table,members,additive)
        coverage={key:meta[key] for key in ('datasetId','category','itemId','itemNameJa','metric','definition','sourceIds')}
        if result:
            dataset, order=result
            assert dataset['datasetId'] not in evidence, dataset['datasetId']
            rankings.append(dataset)
            evidence[dataset['datasetId']]=dict(year=dataset['year'],unit=dataset['unit'],rows=order,
                                              world=table[dataset['year']].get('WLD'))
            coverage.update(status='verified' if dataset['rankQuiz'] else 'partial',year=dataset['year'],reason=dataset['coverageNote'],
                            sourceIds=dataset['sourceIds'],
                            reporters=len(order))
        else:
            coverage.update(status='unavailable',year=None,reason='比較可能な国別原表がありません。')
        items.append(coverage)
    for key,url in FAO_FILES.items():
        if (raw/key).exists():
            sources.append(source(f'faostat-{key}','FAO',FAO_TITLES[key],
                                  FAO+url,args.date,'CC BY 4.0（FAOデータベース利用条件）',
                                  sha256=fingerprint(raw/key),notes='住民・地域集計を除外。FAOSTAT Franceなどの原表対象範囲に従う。'))
            if key=='food-balance':
                cereal_self_sufficiency(raw,codes,eligible,emit)
            else:
                unmatched[key]=faostat(raw,key,codes,eligible,emit)
    worldbank(raw,args.date,eligible,emit,sources)
    trade(raw,args.date,eligible,codes,emit,items,sources,add,missing)
    electricity(raw,args.date,eligible,emit,sources,add)
    steel(raw,args.date,eligible,country_rows,emit,sources,add)
    oica_production(raw,args.date,country_rows,eligible,emit,sources,add)
    fishstat(raw,args.date,eligible,codes,emit,sources,add)
    development_aid(raw,args.date,eligible,emit,sources,add)
    japan_imports(raw,args.date,eligible,codes,emit,sources,add)
    eia(raw,args.date,eligible,emit,items,sources,add,missing)
    ei_trade(raw,args.date,country_rows,eligible,emit,sources,add)
    usgs(raw,args.date,country_rows,eligible,emit,sources,add,source_years)
    for category, table in [('agriculture',AGRICULTURE),('livestock',LIVESTOCK),('forestry',FORESTRY)]:
        for code,(item,name) in table.items():
            requested=[METRICS['Production'],METRICS['Import quantity'],METRICS['Export quantity']]
            if code in {'1034','866','1057','976','1016'}:
                requested[0]=METRICS['Stocks']
            for metric in requested:
                if not any(row['itemId']==item and row['metric']==metric for row in items):
                    items.append(missing(category,item,name,metric,'対応する同定義のFAOSTAT系列未収録。'))
    for code,(category,item,name,*_) in WDI.items():
        if not any(row['datasetId']=='wdi-'+code for row in items):
            items.append(missing(category,item,name,WB_LABELS[code],'原表または第三者の再配布条件を確認できていません。'))
    for category,names in COVERAGE.items():
        for name in names:
            existing_item = {
                '錫':'tin', 'マンガン':'manganese', 'クロム':'chromium', 'カリ鉱石':'potash',
                '銅（採掘量）':'copper-metal', '鉄鉱石（採掘量）':'iron-ore', 'ボーキサイト（採掘量）':'bauxite',
                '銑鉄（生産）':'pig-iron', 'アルミニウム地金（生産）':'aluminium-smelter', '精製銅（生産）':'refined-copper',
                '自動車（生産）':'motor-vehicles', 'セメント（生産）':'cement',
            }.get(name)
            if existing_item and any(r['itemId']==existing_item and r['datasetId'].startswith(('usgs-mcs','oica-'))
                                     for r in rankings):
                continue
            if not any(row['category']==category and name in {row['itemNameJa'],row['metric']} and row['status'] in {'verified','partial'} for row in items):
                items.append(missing(category,None,name,None,'比較可能な原表または再配布条件の確認が未完了。'))
    write(DATA/'rankings/catalog.json',dict(schemaVersion=1,rankings=rankings))
    write(DATA/'coverage.json',dict(schemaVersion=1,updatedAt=args.date,indicators=items,
          countryFields={key:sum(bool(c[key]) for c in country_rows) for key in
                         ('capitals','languages','ethnicGroups','religions','industries','facts')},
          countryTotal=len(country_rows)))
    years_by_source = defaultdict(set)
    for dataset in rankings:
        for sid in dataset['sourceIds']:
            years_by_source[sid].add(dataset['year'])
    for entry in sources:
        years = sorted(years_by_source[entry['sourceId']])
        if years:
            entry['dataYears'] = years
            entry['dataYear'] = years[0] if len(years)==1 else None
    write(DATA/'sources.json',dict(schemaVersion=1,sources=sources))
    write(raw/'ranking-evidence.json',evidence)
    write(raw/'unmatched.json',unmatched)


def missing(category,item,name,metric,reason):
    return dict(datasetId=None,category=category,itemId=item,itemNameJa=name,metric=metric,
                definition=None,sourceIds=[],status='unavailable',year=None,reason=reason)


if __name__=='__main__':
    main()
