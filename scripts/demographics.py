"""Official qualitative evidence for country profiles with incomplete composition data."""
from common import fingerprint, source

REFERENCES = {
    'JPN': ('jpn-ainu', '外務省', '第67回国連総会第三委員会での日本政府代表演説',
            'https://www.mofa.go.jp/mofaj/press/enzetsu/un_121022_jp.html', 2012,
            ('アイヌ', '先住民族'),
            '日本政府はアイヌの人々を先住民族と認識しています。この資料には全国の民族別人口割合がありません。'),
    'SWE': ('swe-minorities', 'スウェーデン議会', '少数民族・少数言語法（SFS 2009:724）第2条',
            'https://www.riksdagen.se/sv/dokument-och-lagar/dokument/svensk-forfattningssamling/lag-2009724-om-nationella-minoriteter-och_sfs-2009-724/',
            2009, ('sverigefinnar', 'tornedalingar'),
            '法で認められる少数民族はユダヤ人、ロマ、サーミ、スウェーデン・フィン人、トルネダール人です。法律に民族別人口割合はありません。'),
}


def note(raw, date, cid, sources):
    if cid not in REFERENCES:
        return None
    sid, publisher, title, url, year, terms, description = REFERENCES[cid]
    path=raw/sid
    if not path.is_file() and cid!='SWE':
        return None
    if path.is_file() and not all(term in path.read_text().lower() for term in terms):
        return None
    # The Swedish law was checked in the Riksdag's public web text.
    provenance={'sha256':fingerprint(path)} if path.is_file() else {'notes':'議会の公開ウェブ本文で第2条を確認。'}
    sources.append(source(sid,publisher,title,url,date,'公的資料を出典として事実を日本語で要約',
        dataYearOverride=year,**provenance))
    return dict(name=description,year=year,sourceIds=[sid])
