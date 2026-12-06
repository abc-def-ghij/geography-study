"""Check all published joins and tables; optionally compare with the actual input."""
import argparse
import collections
import csv
import io
import json
import math
import re
import subprocess
import zipfile
from pathlib import Path

from common import DATA, DOCS, fingerprint, read
from energy_institute import WORKBOOK_JSON as EI_WORKBOOK_JSON


def verify(countries,rankings,sources,features,coverage,raw):
    country_ids={row['countryId'] for row in countries}
    source_by_id={row['sourceId']:row for row in sources}
    source_ids=set(source_by_id)
    shape_ids={row['id'] for row in features}
    assert len(country_ids)==len(countries)==197
    assert len(shape_ids)==len(features)
    assert len(source_ids)==len(sources)
    assert collections.Counter(c['status'] for c in countries)==dict(member=193,observer=2,region=2)
    assert len({c['m49'] for c in countries if c['m49']})==sum(bool(c['m49']) for c in countries)
    for country in countries:
        assert country['mapId'] in shape_ids and country['sourceId'] in source_ids
        assert country['nameJa'] and country['nameEn']
        if country['capitalQuiz']:
            assert len(country['capitals'])==1
        for capital in country['capitals'] or []:
            assert capital['sourceId'] in source_ids
            if capital.get('labelSourceId'):
                assert capital['labelSourceId'] in source_ids
            if capital['coordinates']:
                x,y=capital['coordinates']
                assert -180<=x<=180 and -90<=y<=90
        for key in ('languages','religions','ethnicGroups','facts','industries'):
            for entry in country[key] or []:
                assert set(entry['sourceIds'])<=source_ids
        for key in ('ethnicityNote','ethnicityGap'):
            if country.get(key):
                assert set(country[key]['sourceIds']) <= source_ids
    for key,total in coverage['countryFields'].items():
        assert total==sum(bool(row[key]) for row in countries)
    for row in sources:
        assert row['url'].startswith('https://') and re.fullmatch(r'\d{4}-\d{2}-\d{2}',row['retrievedAt'])
        assert row['publisher'] and row['license']
    ranking_ids={r['datasetId'] for r in rankings}
    assert len(ranking_ids)==len(rankings)
    assert ranking_ids=={entry['datasetId'] for entry in coverage['indicators'] if entry['status'] in {'verified','partial'}}
    if raw:
        source_paths = {
            'faostat-fao':'fao', 'faostat-trade':'trade', 'faostat-forest':'forest',
            'faostat-fertilizer':'fertilizer', 'faostat-food-balance':'food-balance',
            'eia-international':'eia-archive',
            'usgs-mcs-2026':'mcs', 'usgs-mcs-2026-rare-earths-v1-3':'mcs-rare-pdf',
            'oica-production-2025':'oica-2025', 'oica-production-types-2025':'oica-breakdown',
            'jpn-ainu':'jpn-ainu', 'swe-minorities':'swe-minorities',
        }
        for sid,path in source_paths.items():
            if sid in source_by_id and 'sha256' in source_by_id[sid]:
                assert fingerprint(raw/path)==source_by_id[sid]['sha256'],sid
        if 'usgs-mcs-2026' in source_ids:
            assert fingerprint(raw/'mcs-xml')==source_by_id['usgs-mcs-2026']['metadataSha256']
        energy_sources=[row for row in sources if row.get('archiveUrl')==EI_WORKBOOK_JSON]
        if energy_sources:
            checksum=fingerprint(raw/'ei-data')
            assert all(row['sha256']==checksum for row in energy_sources)
    evidence=read(raw/'ranking-evidence.json') if raw else {}
    for r in rankings:
        assert isinstance(r['year'],int) and 2019<=r['year']<=2026, r
        assert r['unit'] and r['definition'] and r['tableOrIndicatorCode']
        assert r['sourceIds'] and set(r['sourceIds'])<=source_ids
        assert all(r['year'] in source_by_id[sid]['dataYears'] for sid in r['sourceIds'])
        entries=r['entries']
        assert 1<=len(entries)<=10 and len(entries)==min(10,r['eligibleCount'])
        assert len({e['countryId'] for e in entries})==len(entries)
        assert {e['countryId'] for e in entries}<=country_ids
        assert r['rankQuiz']==(r['eligibleCount']>=10 and not bool(r.get('quizExclusionReason')))
        if r['worldTotal'] is not None:
            assert r['worldTotal']>0
        previous=math.inf
        rank=0
        for index,e in enumerate(entries,1):
            assert math.isfinite(e['value']) and e['value']<=previous
            if e['value']!=previous:
                rank=index
            assert rank==e['rank']
            if r['worldTotal'] is None:
                assert e['share'] is None
            else:
                assert e['share']==round(e['value']/r['worldTotal']*100,6)
            previous=e['value']
        if raw:
            original=evidence[r['datasetId']]
            assert original['year']==r['year'] and original['unit']==r['unit']
            original_rows=original['rows']
            recomputed=sorted(original_rows,key=lambda v:(-v[0],v[1]))
            assert len(recomputed)==r['eligibleCount']
            assert [[e['value'],e['countryId'],e['flag']] for e in entries]==[
                [value,cid,flag or None] for value,cid,flag in recomputed[:10]],r['datasetId']
            if r['worldTotal'] is not None:
                assert r['worldTotal']==original['world'][0]
            assert r['boundaryTie']==(len(recomputed)>10 and recomputed[9][0]==recomputed[10][0])
    checksums=json.loads((DOCS/'sw-assets.js').read_text().split('=',1)[1].strip().rstrip(';'))
    expected_files={p.relative_to(DOCS).as_posix() for p in DOCS.rglob('*')
                    if p.is_file() and p.name not in {'.nojekyll','sw-assets.js'}}
    assert expected_files=={item['path'][2:] for item in checksums['files']}
    for item in checksums['files']:
        assert fingerprint(DOCS/item['path'])==item['sha256']
    return len(checksums['files'])


def spot_check(raw, rankings):
    by_id={x['datasetId']:x for x in rankings}
    sample=[]
    fao_checks={
        'fao':[('faostat-fao-1034-5111','1034','5111','China, mainland'),
               ('faostat-fao-1035-5510','1035','5510','China, mainland')],
        'trade':[('faostat-trade-1035-5610','1035','5610','Mexico'),
                 ('faostat-trade-1035-5910','1035','5910','Spain')],
        'forest':[('faostat-forest-1865-5516','1865','5516','United States of America')],
    }
    for file,rows in fao_checks.items():
        active=[(by_id[i],item,element,area) for i,item,element,area in rows if i in by_id]
        with zipfile.ZipFile(raw/file) as z:
            main=next(name for name in z.namelist() if name.endswith('(Normalized).csv'))
            with z.open(main) as f:
                header=next(f).decode().strip().split(',')
                for dataset,item,element,area in active:
                    assert dataset['entries']
                for line in f:
                    if not active:
                        break
                    found=next((spec for spec in active if
                                f'"{spec[3]}","{spec[1]}"'.encode() in line and
                                f'"{spec[2]}"'.encode() in line and
                                f'"{spec[0]["year"]}","{spec[0]["year"]}"'.encode() in line),None)
                    if not found:
                        continue
                    row=dict(zip(header,next(csv.reader([line.decode('latin-1')]))))
                    dataset,item,element,area=found
                    if row['Element Code']!=element or row['Unit']!=dataset['originalUnit']:
                        continue
                    value=float(row['Value'])
                    cid={'China, mainland':'CHN','Mexico':'MEX','Spain':'ESP','United States of America':'USA'}[area]
                    assert any(e['countryId']==cid and e['value']==value for e in dataset['entries']), (dataset['datasetId'],area,value)
                    sample.append(f"{dataset['datasetId']} · {area} · {dataset['year']} · {value:g} {row['Unit']}")
                    active.remove(found)
        assert not active,active
    dataset=by_id['wdi-SP.POP.TOTL']
    leader=dataset['entries'][0]
    raw_row=next(row for row in read(raw/'wb/SP.POP.TOTL')[1] if
                 row['countryiso3code']==leader['countryId'] and int(row['date'])==dataset['year'])
    assert raw_row['value']==leader['value']
    sample.append(f"WDI population · {leader['countryId']} · {dataset['year']} · {leader['value']} 人")
    steel=by_id['worldsteel-crude-steel']
    line=re.search(r'>China</td>\s*<td[^>]*>1</td>\s*<td[^>]*>([\d.]+)</td>',(raw/'steel2026').read_text())
    assert line and steel['entries'][0]['countryId']=='CHN' and float(line[1])==steel['entries'][0]['value']
    sample.append(f"worldsteel · CHN · {steel['year']} · {line[1]} 100万t")
    solar=by_id['ember-electricity-solar-generation_twh']
    with (raw/'emberofficial').open() as stream:
        row=next(row for row in csv.DictReader(stream) if row['variable']=='Solar' and
                 row['country_code']==solar['entries'][0]['countryId'] and int(row['year'])==solar['year'])
    assert float(row['generation_twh'])==solar['entries'][0]['value']
    sample.append(f"Ember solar · {row['country_code']} · {solar['year']} · {row['generation_twh']} TWh")
    com_id='comtrade-0203-X-netwgt'
    if com_id in by_id:
        dataset=by_id[com_id]
        first=dataset['entries'][0]
        raw_reporter=842 if first['countryId']=='USA' else None
        assert raw_reporter is not None
        com=next(row for row in read(raw/'com/0203-X')['data'] if row['reporterCode']==raw_reporter)
        assert com['classificationCode']=='H6' and com['netWgt']/1000==first['value']
        sample.append(f"Comtrade HS 0203 · {first['countryId']} · {com['refYear']} · {first['value']} t")
    fish=by_id['fishstat-shrimp-aquaculture']
    first=fish['entries'][0]
    assert first['countryId']=='CHN'
    with zipfile.ZipFile(raw/'Aquaculture_2026.1.0.zip') as z:
        with z.open('CL_FI_SPECIES_GROUPS.csv') as f:
            shrimp={r['3A_Code'] for r in csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig'))
                    if r['ISSCAAP_Group_En']=='Shrimps, prawns'}
        with z.open('Aquaculture_Quantity.csv') as f:
            total=sum(float(r['VALUE']) for r in csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig'))
                      if r['SPECIES.ALPHA_3_CODE'] in shrimp and r['COUNTRY.UN_CODE']=='156'
                      and r['MEASURE']=='Q_tlw' and int(r['PERIOD'])==fish['year'] and r['VALUE'] and r['STATUS']!='M')
    assert math.isclose(total,first['value'])
    sample.append(f"FishStat shrimp aquaculture · CHN · {fish['year']} · {total:g} t（養殖専用原表と照合）")
    oda=by_id.get('oecd-dac1-amount')
    if oda:
        first=oda['entries'][0]
        with (raw/'dac').open() as stream:
            row=next(row for row in csv.DictReader(stream) if row['MEASURE']=='11010' and row['UNIT_MEASURE']=='USD'
                     and row['DONOR']==first['countryId'] and int(row['TIME_PERIOD'])==oda['year'])
        assert float(row['OBS_VALUE'])==first['value'] and row['UNIT_MULT']=='6'
        sample.append(f"OECD DAC1 · {row['DONOR']} · {oda['year']} · {row['OBS_VALUE']} 100万米ドル")
    m49={x['countryId']:x['m49'] for x in read(DATA/'countries.json')['countries']}
    for dataset_id,filename,archive_entry in [
        ('faostat-fertilizer-4001-5510','fertilizer','Inputs_FertilizersProduct_E_All_Data_(Normalized).csv'),
        ('faostat-food-balance-cereal-ssr','food-balance','FoodBalanceSheets_E_All_Data_(Normalized).csv'),
    ]:
        if dataset_id not in by_id:
            continue
        dataset=by_id[dataset_id]
        first=dataset['entries'][0]
        elements={'5510'} if filename=='fertilizer' else {'5511','5611','5911'}
        found={}
        with zipfile.ZipFile(raw/filename) as archive, archive.open(archive_entry) as f:
            header=next(f).decode('utf-8-sig').strip().split(',')
            code=(chr(39)+m49[first['countryId']]).encode()
            for line in f:
                if code not in line or str(dataset['year']).encode() not in line:
                    continue
                row=dict(zip(header,next(csv.reader([line.decode('latin-1')]))))
                if (row['Area']!='China' and row['Area Code (M49)'].encode()==code and row['Year']==str(dataset['year'])
                    and row['Item Code']==dataset['commodityCode'] and row['Element Code'] in elements
                    and row['Unit']==('t' if filename=='fertilizer' else '1000 t')
                    and row['Value'] and row['Flag'] not in {'M','L'}):
                    found[row['Element Code']]=float(row['Value'])
                    if found.keys()==elements:
                        break
        value=found['5510'] if filename=='fertilizer' else round(
            100*found['5511']/(found['5511']+found['5611']-found['5911']),6)
        assert first['value']==value
        sample.append(f"{dataset_id} · {first['countryId']} · {dataset['year']} · {value} {dataset['unit']}")
    japan=by_id.get('comtrade-japan-import')
    if japan:
        data=read(raw/f"japan-import-{japan['year']}")['data']
        china=next(row for row in data if row['partnerCode']==156)
        assert japan['entries'][0]['countryId']=='CHN'
        assert japan['entries'][0]['value']==china['primaryValue'] and china['reporterCode']==392
        assert not japan['rankQuiz'] and 490 in {row['partnerCode'] for row in data}
        sample.append(f"UN Comtrade Japan TOTAL imports · CHN · {japan['year']} · {china['primaryValue']} 米ドル")
    eia_checks = {
        'eia-57-1-tbpd': ('57-1', 'TBPD'),
        'eia-26-1-bcm': ('26-1', 'BCM'),
        'eia-7-1-mt': ('7-1', 'MT'),
        'eia-35-12-bkwh': ('35-12', 'BKWH'),
    }
    requested={}
    for dataset_id,(code,unit) in eia_checks.items():
        if dataset_id in by_id:
            dataset=by_id[dataset_id]
            leader=dataset['entries'][0]
            requested[f"INTL.{code}-{leader['countryId']}-{unit}.A"]=(dataset,leader)
    if requested:
        with zipfile.ZipFile(raw/'eia-archive') as archive, archive.open('INTL.txt') as f:
            for line in f:
                original=json.loads(line)
                item=requested.pop(original.get('series_id'),None)
                if item:
                    dataset,leader=item
                    assert dict(original['data'])[str(dataset['year'])]==leader['value']
                    assert original['geography']==leader['countryId'] and original['units']==dataset['originalUnit']
                    sample.append(f"EIA {original['series_id']} · {dataset['year']} · {leader['value']} {dataset['unit']}")
                if not requested:
                    break
        assert not requested,requested
    salmon=by_id.get('fishstat-atlantic-salmon-production-aquaculture')
    if salmon:
        leader=salmon['entries'][0]
        with zipfile.ZipFile(raw/'Aquaculture_2026.1.0.zip') as archive, archive.open('Aquaculture_Quantity.csv') as f:
            value=sum(float(r['VALUE']) for r in csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig'))
                      if r['SPECIES.ALPHA_3_CODE']=='SAL' and r['COUNTRY.UN_CODE']==m49[leader['countryId']]
                      and r['MEASURE']=='Q_tlw' and int(r['PERIOD'])==salmon['year'] and r['VALUE'] and r['STATUS']!='M')
        assert math.isclose(value,leader['value'])
        sample.append(f"FishStat Atlantic salmon aquaculture · {leader['countryId']} · {salmon['year']} · {value:g} t")
    if 'usgs-mcs-rare-earths-reserves' in by_id:
        pdf=subprocess.check_output(['pdftotext','-layout',str(raw/'mcs-rare-pdf'),'-'],text=True)
        for dataset_id,cid,pattern in [
            ('usgs-mcs-rare-earths-mine','CHN',r'^China\s+[\d,]+\s+([\d,]+)\s+44,000,000\b'),
            ('usgs-mcs-rare-earths-reserves','BRA',r'^Brazil\s+[\d,]+\s+[\d,]+\s+([\d,]+)\s*$'),
        ]:
            table=by_id[dataset_id]
            row=next(e for e in table['entries'] if e['countryId']==cid)
            assert row['value']==int(re.search(pattern,pdf,re.M)[1].replace(',','')) and table['year']==2025
            sample.append(f"{dataset_id} · {cid} · 2025 · {row['value']:g} {table['unit']}（改訂版PDFと照合）")
        assert by_id['usgs-mcs-rare-earths-reserves']['worldTotal'] is None
    if 'usgs-mcs-iron-ore-usable-ore' in by_id:
        with (raw/'mcs').open(encoding='cp1252',newline='') as f:
            targets={'Mine production: Usable ore':'usgs-mcs-iron-ore-usable-ore',
                     'Mine production: Iron content':'usgs-mcs-iron-ore-iron-content'}
            for raw_row in csv.DictReader(f):
                detail=raw_row['Statistics_detail']
                if raw_row['Country']=='Australia' and raw_row['Commodity']=='Iron Ore' and detail in targets:
                    table=by_id[targets[detail]]
                    if raw_row['Year']==str(table['year']):
                        row=next(e for e in table['entries'] if e['countryId']=='AUS')
                        assert raw_row['Unit']=='thousand metric tons' and row['value']==int(raw_row['Value'].replace(',',''))
                        sample.append(f"{table['datasetId']} · AUS · {table['year']} · {row['value']:g} {table['unit']}")
                        del targets[detail]
            assert not targets
    if 'oica-production-2025' in by_id:
        pdf=subprocess.check_output(['pdftotext','-layout','-f','1','-l','1',str(raw/'oica-2025'),'-'],text=True)
        total=by_id['oica-production-2025']
        for cid,label in [('CHN','CHINA'),('USA','USA')]:
            row=next(e for e in total['entries'] if e['countryId']==cid)
            source_row=re.search(rf'^\s*{label}\s+(?:[\d,]+\s+){{5}}([\d,]+)',pdf,re.M)
            assert row['value']==int(source_row[1].replace(',','')) and not total['rankQuiz']
            sample.append(f"OICA Total · {cid} · 2025 · {row['value']} 台")
        passenger=by_id['oica-production-types-2025-passenger-cars']
        commercial=by_id['oica-production-types-2025-commercial-vehicle-production']
        for table in (passenger, commercial):
            assert not table['rankQuiz']
        for cid in ('CHN','JPN','IND'):
            counts=[next(e['value'] for e in t['entries'] if e['countryId']==cid)
                    for t in (total,passenger,commercial)]
            assert counts[0]==sum(counts[1:]),cid
            sample.append(f"OICA 車種合計 · {cid} · 2025 · {counts[0]} 台")
    for dataset_id,code,flow in [('comtrade-271111-M-primaryvalue','271111','M'),
                                 ('comtrade-8901-X-primaryvalue','8901','X')]:
        if dataset_id not in by_id:
            continue
        table=by_id[dataset_id]
        lookup={int(k):v for v,k in m49.items() if k}
        lookup.update({842:'USA',251:'FRA',757:'CHE',699:'IND',579:'NOR'})
        originals={lookup.get(e['reporterCode']):e for e in read(raw/f'com/{code}-{flow}')['data']}
        for e in table['entries']:
            row=originals[e['countryId']]
            assert row['primaryValue']==e['value'] and row['classificationCode']=='H6' and row['refYear']==table['year']
        sample.append(f"{dataset_id} · {len(table['entries'])} 行 · {table['year']} · 米ドル")
    # Published Energy Institute PDF pages 43 and 53, at printed precision.
    for sid,cid,value,unit in [
        ('ei-2026-oil-trade-5','CHN',581.2,'百万t'),('ei-2026-oil-trade-7','USA',202.8,'百万t'),
        ('ei-2026-oil-trade-6','IND',61.1,'百万t'),('ei-2026-oil-trade-8','IND',81.5,'百万t'),
        ('ei-2026-lng-imports','CHN',90.8,'十億m³'),('ei-2026-lng-imports','JPN',88.5,'十億m³'),
        ('ei-2026-lng-exports','USA',147.0,'十億m³'),('ei-2026-lng-exports','RUS',42.6,'十億m³'),
    ]:
        if sid in by_id:
            table=by_id[sid]
            assert table['year']==2025 and table['unit']==unit and not table['rankQuiz']
            assert next(row['value'] for row in table['entries'] if row['countryId']==cid)==value
            sample.append(f"{sid} · {cid} · 2025 · {value:g} {unit}（報告書PDFの掲載精度で照合）")
    return sample


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--raw',type=Path,help='Also compare all normalized rows and representative original observations')
    args=parser.parse_args()
    rankings=read(DATA/'rankings/catalog.json')['rankings']
    count=verify(read(DATA/'countries.json')['countries'],rankings,read(DATA/'sources.json')['sources'],
                 read(DOCS/'maps/world.json')['features'],read(DATA/'coverage.json'),args.raw)
    if args.raw:
        for sample in spot_check(args.raw,rankings):
            print(sample)
    print(f'PASS: 197 国・地域、{len(rankings)} ランキング、{sum(len(r["entries"]) for r in rankings)} 行、{count} ファイル')


if __name__=='__main__':
    main()
