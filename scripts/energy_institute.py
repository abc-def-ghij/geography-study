"""Calculate country-only views of the published annual Energy Institute tables."""
from collections import defaultdict
import math

from common import fingerprint, read, source

REVIEW = 'https://www.energyinst.org/statistical-review/resources-and-data-downloads'
PUBLISHED = 'https://gegenwind-straubenhardt.de/rc_images/2026_07_28_statistical_review_of_world_energy_2026.pdf'
WORKBOOK_JSON = 'https://raw.githubusercontent.com/hall-brad/energy-statistical-review-dashboard/main/ei_data.json'
TITLE = 'Energy Institute Statistical Review of World Energy 2026'


def trade_tables(raw,date,countries,eligible,emit,sources,add):
    path=raw/'ei-data'
    if not path.is_file():
        return
    data=read(path)
    if '2026' not in data['meta']['title']:
        raise ValueError('Unexpected Energy Institute edition')
    names={c['nameEn']:c['countryId'] for c in countries}
    names.update({'US':'USA','China':'CHN','South Korea':'KOR','Russian Federation':'RUS','Türkiye':'TUR',
                  'Brunei':'BRN','Trinidad & Tobago':'TTO'})
    sheets=data['sheets']

    def record(sid, category, item, name, metric, unit, basis, values, countries_only, qualifier, page):
        sources.append(source(sid,'Energy Institute',TITLE,REVIEW,date,
            'Energy Institute © 2026。出典明記で報告書の引用可。',archiveUrl=WORKBOOK_JSON,
            referenceUrl=f'{PUBLISHED}#page={page}',licenseUrl=f'{PUBLISHED}#page=85',sha256=fingerprint(path),
            notes='公表Excelから変換されたJSONを取得し、報告書PDF掲載の代表値・単位を照合。'))
        emit(dict(datasetId=sid,category=category,itemId=item,itemNameJa=name,metricKey=metric,
            metric=metric+'量',definition=basis,unit=unit,basis=TITLE,sourceIds=[sid],tableOrIndicatorCode=basis,
            quizExclusionReason=qualifier,sourceOmissions=countries_only,classificationVersion='2026'),values,eligible,True)

    oil=sheets['Oil - Trade movements in 24-25']['grid']
    if oil[3]!=['Million tonnes','Imports','Imports','Exports','Exports','Imports','Imports','Exports','Exports']:
        raise ValueError('Unrecognized Energy Institute oil columns')
    area_blocks={'S. & Cent. America','Europe','Other CIS','Other Middle East','North Africa','West Africa',
                 'East & S. Africa','Australasia','Other Asia Pacific'}
    for index,item,name,metric in [
        (5,'oil','原油','輸入'),(7,'oil','原油','輸出'),
        (6,'refined-oil-ei','精製石油製品','輸入'),(8,'refined-oil-ei','精製石油製品','輸出')
    ]:
        values=defaultdict(dict)
        omitted={}
        for row in oil[4:]:
            label=row[0]
            if not label:
                break
            value=float(row[index])
            if label in area_blocks:
                omitted[label]=round(value,1)
                continue
            cid='WLD' if label=='Total World' else names.get(label)
            if cid not in eligible and cid!='WLD':
                raise ValueError(f'Unrecognized Energy Institute oil reporter {label}')
            # The printed publication uses a dash for no reported movement.
            if value>0:
                add(values,2025,cid,round(value,1),None)
        if 'WLD' not in values[2025] or len(values[2025])<10:
            raise ValueError('Energy Institute oil totals incomplete')
        record(f'ei-2026-oil-trade-{index}','mining' if item=='oil' else 'industry',item,name,metric,'百万t',
            'Oil trade in 2024 and 2025 / '+('Crude' if item=='oil' else 'Product')+' / '+oil[3][index]
            +'。2025年の年量を報告書と同じ小数第1位で表示。国内と地域内の動きの扱いは原表の範囲。',
            values,omitted,'欧州などの地域集計が国単位で分かれていないため、個別掲載国のみを比較。',44)

    for direction,key,world,large_reporters,matrix_indices in [
        ('輸入','imports','Total World',{'CHN','JPN','KOR','IND'},[('China',90.8),('Japan',88.5)]),
        ('輸出','exports','Total LNG exports',{'USA','QAT','AUS','RUS'},[('US',147.0),('Russian Federation',42.6)]),
    ]:
        sheet=sheets[f'Gas - LNG {key} bcm']
        if sheet['unit']!='Billion cubic metres' or sheet['years'][-1]!=2025:
            raise ValueError('Unrecognized Energy Institute LNG year or unit')
        values=defaultdict(dict)
        omitted={}
        for entry in sheet['entities']:
            label=entry['name']
            value=entry['values'][-1]
            if type(value) not in (float,int) or not math.isfinite(value):
                raise ValueError(f'Unknown 2025 LNG value for {label}: {value}')
            if label==world or label in names:
                if value>0:
                    add(values,2025,'WLD' if label==world else names[label],round(value,1),None)
            elif label.startswith(('Other ','Rest of ')):
                omitted[label]=round(value,1)
            elif not label.startswith('Total '):
                raise ValueError(f'Unrecognized 2025 RNG reporter {label}')
        if not large_reporters<=values[2025].keys() or not values[2025].keys()<=eligible | {'WLD'}:
            raise ValueError('Missing major Energy Institute LNG reporters')
        for label,published in matrix_indices:
            if values[2025][names[label]][0]!=published:
                raise ValueError(f'Energy Institute LNG PDF and workbook differ for {label}')
        record(f'ei-2026-lng-{key}','mining','lng','液化天然ガス（LNG）',direction,'十億m³',
            f'Natural gas: LNG {key}。再輸出を含む。標準状態のガス体積に換算した値を報告書と同じ小数第1位で表示。',
            values,omitted,'「その他」の地域に10位相当を上回る集計があり、国別順位は個別掲載国に限ります。',54)
