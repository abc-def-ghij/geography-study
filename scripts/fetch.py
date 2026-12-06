"""Fetch public inputs for countries.py and rankings.py; raw files stay out of docs/."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import subprocess
from threading import Lock
from urllib.parse import urlencode

from common import FAO, MOFA, NATURAL, WB
from extra_statistics import DAC, EMBER, STEEL, japan_import_url, trade_url
from fishstat import BASE, PRODUCTION, TRADE
from eia import EIA_ARCHIVE, EIA_REUSE
from usgs import RARE_PDF, RAW_CSV, RAW_XML
from oica import DETAIL as OICA_DETAIL, FAQ as OICA_FAQ, TOTAL as OICA_TOTAL
from demographics import REFERENCES as DEMOGRAPHIC_REFERENCES
from energy_institute import WORKBOOK_JSON as EI_WORKBOOK_JSON
from indicators import HS, WDI
from rankings import FAO_FILES

INPUTS = {
    'ne': NATURAL+'ne_10m_admin_0_countries.geojson',
    'ne50': NATURAL+'ne_50m_admin_0_countries.geojson',
    'citiesfull': NATURAL+'ne_10m_populated_places.geojson',
    'ned':'https://www.naturalearthdata.com/about/terms-of-use/',
    'factbook':'https://codeload.github.com/factbook/factbook.json/zip/refs/heads/master',
    'factlic':'https://raw.githubusercontent.com/factbook/factbook.json/master/LICENSE.md',
    'mofa':MOFA+'index.html',
    'mofaterms':'https://www.mofa.go.jp/mofaj/annai/legalmatters/index.html',
    'un':'https://unstats.un.org/unsd/methodology/m49/overview/',
    'world':MOFA+'world.html',
    'faoterms':'https://www.fao.org/contact-us/terms/db-terms-of-use/en/',
    'faolist':FAO+'datasets_E.json',
    'wblic':'https://data.worldbank.org/summary-terms-of-use',
    'wdiic':'https://data.worldbank.org/restricted-data',
    'comterms':'https://uncomtrade.org/docs/re-dissemination-of-data/',
    'emberofficial':EMBER,
    'eia-archive':EIA_ARCHIVE,
    'mcs':RAW_CSV,
    'mcs-xml':RAW_XML,
    'mcs-rare-pdf':RARE_PDF,
    'oica-2025':OICA_TOTAL,
    'oica-breakdown':OICA_DETAIL,
    'oica-faq':OICA_FAQ,
    'ei-data':EI_WORKBOOK_JSON,
    'eia-rights':EIA_REUSE,
    'dac':DAC,
    'oecdterms':'https://www.oecd.org/en/about/terms-conditions.html',
    'steel2026':STEEL,
    'steelrights':'https://worldsteel.org/global/copyright/',
    **{row[0]:row[3] for row in DEMOGRAPHIC_REFERENCES.values()},
    PRODUCTION:BASE+PRODUCTION,
    TRADE:BASE+TRADE,
    'Aquaculture_2026.1.0.zip':BASE+'Aquaculture_2026.1.0.zip',
    **{key:FAO+file for key,file in FAO_FILES.items()},
}
LOCK = Lock()


def fetch(root,key,url,reuse):
    path=root/key
    path.parent.mkdir(parents=True,exist_ok=True)
    if reuse and path.is_file():
        return True
    tmp=path.with_name(path.name+'.download')
    result=subprocess.run(['curl','--silent','--show-error','--location','--retry','2','--retry-max-time','25',
                           '--max-time','240','--header', 'Accept: text/csv' if key=='dac' else 'Accept: */*','--output',str(tmp),'--write-out','%{http_code} %{url_effective}',url],
                          capture_output=True,text=True)
    status=result.stdout.strip()
    with LOCK:
        with (root/'fetch.log').open('a') as log:
            log.write(f'{key}\t{status}\t{url}\t{result.stderr.strip()}\n')
    if result.returncode==0 and status.startswith('200 '):
        tmp.replace(path)
        return True
    tmp.unlink(missing_ok=True)
    print(f'{key}: {status or result.stderr.strip()}')
    return False


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('raw',type=Path)
    parser.add_argument('--reuse',action='store_true',help='Keep previously downloaded inputs')
    args=parser.parse_args()
    params=urlencode(dict(format='json',source=2,date='2020:2025',per_page=20000))
    jobs=list(INPUTS.items())
    for indicator in WDI:
        jobs.extend([
            ('wb/'+indicator,WB+f'country/all/indicator/{indicator}?{params}'),
            ('wb/'+indicator+'.meta',WB+f'indicator/{indicator}?format=json&source=2'),
        ])
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(lambda job:fetch(args.raw,*job,args.reuse),jobs))
    index=args.raw/'mofa'
    if index.is_file():
        relative=re.findall(r'href="(?:/mofaj/area/)?([a-z0-9_]+)/index\.html"',index.read_text())
        slugs=sorted(set(relative))
        def country(slug):
            key='mofa-pages/'+slug
            url=MOFA+slug+'/data.html'
            if not fetch(args.raw,key,url,args.reuse):
                fetch(args.raw,key,url+'?newwindow=true',args.reuse)
        with ThreadPoolExecutor(max_workers=5) as pool:
            list(pool.map(country,slugs))
    for year in (2024,2025):
        fetch(args.raw,f'japan-import-{year}',japan_import_url(year),args.reuse)
    for code in HS:
        for flow in ('M','X'):
            # Sequential requests respect the public preview rate limits.
            fetch(args.raw,f'com/{code}-{flow}',trade_url(code,flow),args.reuse)


if __name__=='__main__':
    main()
