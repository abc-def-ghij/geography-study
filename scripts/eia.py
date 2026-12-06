"""Extract annual EIA international series without mapping aggregate geographies to countries."""
import json
import math
import re
import zipfile
from collections import defaultdict

from common import fingerprint, source

EIA_ARCHIVE = 'https://www.eia.gov/opendata/bulk/INTL.zip'
EIA_REUSE = 'https://www.eia.gov/about/copyrights_reuse.php'
FUELS = {
    '57': ('oil', '原油（リースコンデンセートを含む）', 'TBPD', '千バレル/日'),
    '26': ('dry-natural-gas', '乾性天然ガス', 'BCM', '十億m³'),
    '7': ('coal', '石炭', 'MT', '千t'),
    '12': ('bituminous-coal', '瀝青炭', 'MT', '千t'),
    '119': ('subbituminous-coal', '亜瀝青炭', 'MT', '千t'),
    '14': ('lignite', '褐炭', 'MT', '千t'),
    '130': ('metallurgical-coal', '冶金用石炭', 'MT', '千t'),
}
FLOWS = {'1': ('production', '生産量'), '3': ('imports', '輸入量'), '4': ('exports', '輸出量')}
POWER = {
    ('2','12','BKWH'): ('electricity', '電力（純発電）', '純発電量', 'TWh'),
    ('2','7','MK'): ('electricity', '電力', '総発電設備容量', 'GW'),
    ('28','12','BKWH'): ('fossil-power', '化石燃料火力', '純発電量', 'TWh'),
    ('32','12','BKWH'): ('petroleum-power', '石油火力', '純発電量', 'TWh'),
    ('29','12','BKWH'): ('renewable-power', '再生可能電力', '純発電量', 'TWh'),
    ('35','12','BKWH'): ('geothermal-power', '地熱', '純発電量', 'TWh'),
    ('35','7','MK'): ('geothermal-power', '地熱', '設備容量', 'GW'),
}
UNIT_TEXT = {
    'TBPD':'thousand barrels per day', 'BCM':'billion cubic meters',
    'MT':'1000 metric tons', 'BKWH':'billion kilowatthours', 'MK':'million kilowatts',
}
SERIES = re.compile(r'INTL\.(\d+)-(\d+)-([A-Z]{3}|WORL)-([A-Z]+)\.A')


def eia(raw, date, eligible, emit, items, sources, add, missing):
    path = raw/'eia-archive'
    if not path.is_file():
        return
    specs = {}
    for product,(item,label,raw_unit,unit) in FUELS.items():
        for activity,(key,metric) in FLOWS.items():
            specs[product,activity,raw_unit] = ('mining',item,label,key,metric,unit)
    for dimensions,(item,label,metric,unit) in POWER.items():
        specs[dimensions] = ('energy',item,label,dimensions[1],metric,unit)

    values = defaultdict(lambda:defaultdict(dict))
    updated = defaultdict(set)
    with zipfile.ZipFile(path) as archive, archive.open('INTL.txt') as stream:
        for line in stream:
            row = json.loads(line)
            match = SERIES.fullmatch(row.get('series_id',''))
            if not match:
                continue
            product,activity,location,unit = match.groups()
            dimensions=(product,activity,unit)
            country='WLD' if location=='WORL' else location
            if dimensions not in specs or country not in eligible | {'WLD'}:
                continue
            if row.get('geography')!=country or row.get('units')!=UNIT_TEXT[unit] or row.get('copyright')!='None':
                continue
            for period,value in row['data']:
                if re.fullmatch(r'20(?:19|2[0-9])',period) and type(value) in (int,float) and math.isfinite(value):
                    add(values[dimensions],int(period),country,value,None)
                    updated[dimensions].add(row['last_updated'][:10])

    sid='eia-international'
    if not values:
        return
    sources.append(source(sid,'U.S. Energy Information Administration (EIA)','International Energy Statistics – bulk data',
        EIA_ARCHIVE,date,'Public domain（EIA Copyrights and Reuse）',licenseUrl=EIA_REUSE,
        sha256=fingerprint(path),notes='EIA INTL 一括ファイル。copyright が None の系列を使用。日本語の指標名は本アプリで付与。'))
    # The legacy crude trade tables lack key partners in all recent years.
    # Keep any alternative HS series separate from these narrower EIA series.
    required_crude = {'3': {'CHN','IND'}, '4': {'SAU','RUS'}}
    for dimensions,table in sorted(values.items()):
        product,activity,raw_unit=dimensions
        category,item,label,key,metric,unit=specs[dimensions]
        if product=='57' and activity in required_crude:
            table={year:rows for year,rows in table.items() if required_crude[activity] <= rows.keys()}
            if not table:
                items.append(missing(category,item,label,metric,
                    'EIA旧系列の近年値は主要報告国が欠落。異なる定義のHS系列は別に収録。'))
                continue
        revision=', '.join(sorted(updated[dimensions]))
        definition=f'EIA国際エネルギー統計の{label}の年間{metric}。'
        if raw_unit=='TBPD':
            definition+='年間平均の日量。'
        elif raw_unit in {'BKWH','MK'}:
            definition+='原表の10億kWhをTWh、100万kWをGWと表記。数値の倍率は同じ。'
        if activity in {'3','4'}:
            definition+='EIAの国別年次貿易系列。UN ComtradeのHS品目と範囲が異なる。'
        if item=='metallurgical-coal':
            definition+='用途別区分なので炭種別系列とは合算しない。'
        definition+='記号で示された欠損・秘匿・適用外は除外。個々の数値の暫定・確定の区分は原表にない。'
        emit(dict(datasetId=f'eia-{product}-{activity}-{raw_unit.lower()}',category=category,itemId=item,itemNameJa=label,
            metricKey=key,metric=metric,definition=definition,unit=unit,commodityCode=product,
            classificationVersion='EIA International Energy Statistics',basis='EIA INTL annual',
            sourceIds=[sid],tableOrIndicatorCode=f'INTL.{product}-{activity}-{{geo}}-{raw_unit}.A',
            originalUnit=UNIT_TEXT[raw_unit],sourceRevisionDates=revision),
            table,eligible,True)
