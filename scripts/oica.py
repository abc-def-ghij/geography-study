"""Extract units from OICA, retaining each table's vehicle and reporting scope."""
import html
import json
import re
import subprocess
from collections import defaultdict

from common import fingerprint, source

TOTAL = 'https://oica.net/wp-content/uploads/2025/11/prod-total-2025.pdf'
DETAIL = 'https://oica.net/production%20statistics/?jet_blog_ajax=1&nocache=1776041359'
FAQ = 'https://oica.net/faq/'


def production(raw, date, countries, eligible, emit, sources, add):
    pdf, html_path, terms = (raw/key for key in ('oica-2025','oica-breakdown','oica-faq'))
    if not terms.is_file() or 'free for non-commercial use' not in html.unescape(terms.read_text()).lower():
        return
    names = {row['nameEn'].upper():row['countryId'] for row in countries}
    names.update(CHINA='CHN', USA='USA', CZECHIA='CZE', RUSSIA='RUS', TURKEY='TUR')
    names['SOUTH KOREA']='KOR'
    license_info = dict(licenseUrl=FAQ,notes='Source: OICA – www.oica.net。非商用利用。')
    if pdf.is_file():
        text=subprocess.check_output(['pdftotext','-layout','-f','1','-l','1',str(pdf),'-'],text=True)
        if 'ALL VEHICLES' not in text or not re.search(r'YTD 2024\s+YTD 2025',text):
            raise ValueError('Unrecognized OICA annual PDF table')
        values=defaultdict(dict)
        omitted={}
        for line in text.splitlines():
            row=re.split(r'\s{2,}',line.strip())
            if len(row)<7:
                continue
            label=row[0]
            if label=='TOTAL':
                break
            country=names.get(label.split(',')[0].strip())
            if country not in eligible:
                continue
            value=row[6].replace(',','')
            if not value.isdigit() or 'only' in label and 'yearly only' not in label:
                omitted[country]=label
                continue
            add(values,2025,country,int(value),None)
        if len(values[2025])<20 or 'DEU' not in omitted:
            raise ValueError('OICA all-vehicle country coverage changed')
        sid='oica-production-2025'
        sources.append(source(sid,'OICA','World Motor Vehicle Production 2025 · All Vehicles',TOTAL,date,
            'OICA 非商用利用条件',sha256=fingerprint(pdf),**license_info))
        emit(dict(datasetId=sid,category='industry',itemId='motor-vehicles',itemNameJa='自動車（全車種）',
            metricKey='production',metric='生産台数',definition='2025年第1〜第4四半期の自動車生産台数。'
            '原表で車種の範囲が限定された報告国を除外。',unit='台',basis='OICA all vehicles',
            sourceIds=[sid],tableOrIndicatorCode='All vehicles / YTD 2025',
            sourceOmissions=omitted,quizExclusionReason='ドイツ等の行が乗用車などに限定されるため、表は全車種を比較できた報告国に限ります。'),
            values,eligible,False)
    if html_path.is_file():
        heading=''
        result=None
        for match in re.finditer(r'<h2[^>]*>([^<]+)</h2>|data-data="([^"]+)"',html_path.read_text()):
            if match[1]:
                heading=html.unescape(match[1]).replace('–','-')
            elif heading=='World Motor Vehicle - Production - 2025':
                chart=json.loads(html.unescape(match[2]))
                if chart[0]==['Country','Cars','Commercial Vehicles']:
                    if result is not None:
                        raise ValueError('Duplicate OICA annual vehicle chart')
                    result=chart[1:]
        if result is None:
            raise ValueError('OICA annual vehicle chart not found')
        sid='oica-production-types-2025'
        sources.append(source(sid,'OICA','World Motor Vehicle Production 2025 · Cars and Commercial Vehicles',
            DETAIL,date,'OICA 非商用利用条件',sha256=fingerprint(html_path),**license_info))
        for index,(item,name,field) in enumerate([
            ('passenger-cars','乗用車','Cars'),('commercial-vehicle-production','商用車','Commercial Vehicles')
        ],1):
            values=defaultdict(dict)
            missing=[]
            for label,*counts in result:
                cid=names[label.upper()]
                if cid not in eligible:
                    raise ValueError(f'OICA reporting country not mapped: {label}')
                value=counts[index-1]
                if type(value) is not int or value<0:
                    missing.append(cid)
                else:
                    add(values,2025,cid,value,None)
            emit(dict(datasetId=f'{sid}-{item}',category='industry',itemId=item,itemNameJa=name,
                metricKey='production',metric='生産台数',definition=f'2025年のOICA車種別図表 {field} 列の年産台数。'
                '商用車と貨物自動車のHS分類は別の範囲。',unit='台',basis='OICA production chart',
                sourceIds=[sid],tableOrIndicatorCode=f'2025 / {field}',sourceOmissions=missing,
                quizExclusionReason='原表の図に掲載された国に限ります。車種別の全報告国を確認できていません。'),
                values,eligible,False)
