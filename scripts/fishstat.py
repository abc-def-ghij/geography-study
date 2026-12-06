"""Aggregate mutually exclusive FishStat country/species/area observations."""
import csv
import io
import zipfile
from collections import defaultdict

from common import fingerprint, source

BASE='https://www.fao.org/fishery/static/Data/'
PRODUCTION='GlobalProduction_2026.1.0.zip'
TRADE='FI_Trade_2026.1.0.zip'
GROUPS={
 'Tunas, bonitos, billfishes':('tuna-family','マグロ・カツオ・カジキ類'),
 'Salmons, trouts, smelts':('salmon-family','サケ・マス・キュウリウオ類'),
 'Shrimps, prawns':('shrimp','エビ類'),
 'Crabs, sea-spiders':('crab','カニ類'),
 'Squids, cuttlefishes, octopuses':('cephalopods','イカ・タコ類'),
}
SPECIES_SERIES = {
    'true-tuna': ('マグロ属', frozenset('LOT ALB YFT BET TUS BFT BLF SBF PBF'.split())),
    'atlantic-salmon-production': ('タイセイヨウサケ', frozenset({'SAL'})),
    'pacific-salmon': ('太平洋サケ類（対象7コード）', frozenset('PIN SOC COH ORC CHU CHE CHI'.split())),
}
FISH_SERIES={
 'Q_tpw':('量','t','製品重量'),
 'V_USD_1000':('額','千米ドル','名目米ドル、千ドル単位'),
}


def reader(archive,name):
    with archive.open(name) as raw, io.TextIOWrapper(raw,encoding='utf-8-sig') as text:
        yield from csv.DictReader(text)


def aggregate(table, keys, amount, flag):
    value,flags=table.get(keys,(0,set()))
    if flag and flag!='A':
        flags.add(flag)
    table[keys]=(value+amount,flags)


def materialize(table,add):
    grouped=defaultdict(lambda:defaultdict(dict))
    for (item,metric,year,cid),(amount,flags) in table.items():
        add(grouped[(item,metric)],year,cid,round(amount,6),'/'.join(sorted(flags)) or 'A')
    return grouped


def fishstat(raw,date,eligible,codes,emit,sources,add):
    path=raw/PRODUCTION
    if path.exists():
        production(path,date,eligible,codes,emit,sources,add)
    path=raw/TRADE
    if path.exists():
        seafood_trade(path,date,eligible,codes,emit,sources,add)


def production(path,date,eligible,codes,emit,sources,add):
    totals={}
    visited=set()
    with zipfile.ZipFile(path) as archive:
        species={row['3A_Code']:row for row in reader(archive,'CL_FI_SPECIES_GROUPS.csv')}
        by_species = defaultdict(list)
        for item,(_,members) in SPECIES_SERIES.items():
            if not members <= species.keys():
                raise ValueError(f'Unknown FishStat species codes: {members - species.keys()}')
            for code in members:
                by_species[code].append(item)
        for row in reader(archive,'Global_production_quantity.csv'):
            year=int(row['PERIOD'])
            if year<2019 or row['MEASURE']!='Q_tlw' or not row['VALUE'].strip() or row['STATUS']=='M':
                continue
            cid=codes.get(row['COUNTRY.UN_CODE'])
            sp=row['SPECIES.ALPHA_3_CODE']
            method=row['PRODUCTION_SOURCE_DET.CODE']
            if cid not in eligible or sp not in species:
                continue
            dimensions=(year,cid,sp,row['AREA.CODE'],method)
            if dimensions in visited:
                raise ValueError(f'Duplicate FishStat production row: {dimensions}')
            visited.add(dimensions)
            kind='capture' if method=='CAPTURE' else 'aquaculture'
            details=species[sp]
            if details['Yearbook_Group_En'].startswith('Aquatic animals'):
                aggregate(totals,('fish-animals',kind,year,cid),float(row['VALUE']),row['STATUS'])
            for item in by_species[sp]:
                aggregate(totals,(item,kind,year,cid),float(row['VALUE']),row['STATUS'])
            group=GROUPS.get(details['ISSCAAP_Group_En'])
            if group:
                aggregate(totals,(group[0],kind,year,cid),float(row['VALUE']),row['STATUS'])
    sid='fishstat-production'
    sources.append(source(sid,'FAO','FishStat Global Production 2026.1.0',BASE+PRODUCTION,date,
        'CC BY 4.0（FAOデータベース利用条件）',sha256=fingerprint(path)))
    labels=dict(GROUPS.values())
    labels['fish-animals']='水生動物（魚介類等）'
    for (item,kind),table in sorted(materialize(totals,add).items()):
        species_series=SPECIES_SERIES.get(item)
        label=species_series[0] if species_series else labels[item]
        metric='漁獲量' if kind=='capture' else '養殖生産量'
        group=next((name for name,(identifier,_) in GROUPS.items() if identifier==item),'Aquatic animals')
        code=','.join(sorted(species_series[1])) if species_series else group
        classification='FAO ASFIS 3-alpha' if species_series else 'ISSCAAP'
        definition=f'FishStat {code} の{metric}。生体重量換算。'
        if item=='pacific-salmon':
            definition+='太平洋サケ類の分類不詳（ORC）を含む。ニジマス・その他のマスの個別コードとタイセイヨウサケは含まない。'
        if item=='true-tuna':
            definition+='Thunnus属のみ。カツオとカジキ類は含まない。'
        emit(dict(datasetId=f'fishstat-{item}-{kind}',category='fisheries',itemId=item,itemNameJa=label,
             metricKey=kind,metric=metric,definition=definition+
             '魚種・水域別の元データを国別に合計。報告された部分の合計で、欠損を補完しない。',
             unit='t',commodityCode=code,classificationVersion=classification,basis='FAO FishStat live weight',
             sourceIds=[sid],tableOrIndicatorCode='Global_production_quantity/Q_tlw'),
             table,eligible,False)


def seafood_trade(path,date,eligible,codes,emit,sources,add):
    totals={}
    visited=set()
    with zipfile.ZipFile(path) as archive:
        catalog={row['Code']:row for row in reader(archive,'CL_FI_COMMODITY_ISSCFC.csv')}
        parent={row['ISSCFC_Parent'] for row in catalog.values()}
        for name in ('TRADE_QUANTITY.csv','TRADE_VALUE.csv'):
            for row in reader(archive,name):
                code=row['COMMODITY.FAO_CODE']
                year=int(row['PERIOD'])
                cid=codes.get(row['COUNTRY_REPORTER.UN_CODE'])
                flow=row['TRADE_FLOW.ALPHA_CODE']
                measure=row['MEASURE']
                if year<2019 or cid not in eligible or flow not in {'I','E'} or measure not in FISH_SERIES:
                    continue
                if not code.startswith('03') or code in parent or code not in catalog:
                    continue
                if not row['VALUE'].strip() or row['STATUS']=='M':
                    continue
                dimensions=(year,cid,code,flow,measure)
                if dimensions in visited:
                    raise ValueError(f'Duplicate FishStat trade row: {dimensions}')
                visited.add(dimensions)
                aggregate(totals,('fish-trade',f'{flow}:{measure}',year,cid),float(row['VALUE']),row['STATUS'])
    sid='fishstat-trade'
    sources.append(source(sid,'FAO','FishStat trade of aquatic products 2026.1.0',BASE+TRADE,date,
                          'CC BY 4.0（FAOデータベース利用条件）',sha256=fingerprint(path)))
    for (item,kind),table in sorted(materialize(totals,add).items()):
        flow,measure=kind.split(':')
        suffix,unit,label=FISH_SERIES[measure]
        metric=('輸入' if flow=='I' else '輸出')+suffix
        emit(dict(datasetId=f'fishstat-{item}-{flow}-{measure}',category='fisheries',itemId=item,
                  itemNameJa='水産物・水産調製品（ISSCFC 03）',metricKey=kind,metric=metric,
                  definition=f'ISSCFC 03（魚類・甲殻類・軟体動物等と調製品）の報告済み最下位品目を国別に集計。{label}。'
                  '再輸出の別系列は加算せず、報告されていない品目を補完しない。',
                  unit=unit,commodityCode='03',classificationVersion='ISSCFC',basis='FAO FishStat product weight and nominal USD',
                  sourceIds=[sid],tableOrIndicatorCode=f'{flow}/{measure}'),table,eligible,False)
