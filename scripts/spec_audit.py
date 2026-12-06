"""Build an explicit statistical checklist for SPEC §3 and the later requests."""
from collections import Counter

from common import DATA, ROOT, read
from indicators import AGRICULTURE, FORESTRY, LIVESTOCK, WDI
from eia import FUELS
from usgs import SPECS

QUANTITY = ('輸入量','輸出量')
TRADE = (*QUANTITY,'輸入額','輸出額')
COUNT = ('輸入台数','輸出台数','輸入額','輸出額')
PROD = ('生産量',*QUANTITY)
POWER = ('発電量','発電割合','設備容量')
ORES = {'copper-metal': 'copper-ore'}


def requested_rows():
    for group,items in [('農業',AGRICULTURE),('畜産',LIVESTOCK),('林業',FORESTRY)]:
        for code,(item,name) in items.items():
            metric='飼育頭羽数' if code in {'1034','866','1057','976','1016'} else '生産量'
            yield group,name,(item,),(metric,*QUANTITY)
    for item,name in [('true-tuna','マグロ属'),('tuna-family','マグロ類'),('pacific-salmon','太平洋サケ類'),
                      ('atlantic-salmon-production','タイセイヨウサケ'),('shrimp','エビ類'),('crab','カニ類'),
                      ('cephalopods','頭足類')]:
        yield '水産',name,(item,),('漁獲量','養殖生産量',*QUANTITY)
    yield '水産','タイセイヨウサケ等（HS 030214）',('atlantic-salmon',),TRADE
    yield '水産','水産物全体',('fish','fish-animals','fish-trade'),('漁獲量','養殖生産量',*TRADE)
    for _,(item,name,*_) in FUELS.items():
        yield '鉱産資源・燃料',name,(item,),(*PROD,'埋蔵量',*TRADE[2:])
    for item,name in [('lng','LNG'),('pipeline-gas','天然ガス（気体）')]:
        yield '鉱産資源・燃料',name,(item,),TRADE
    minerals={}
    for item,name,_,metric,_,category in SPECS.values():
        if category=='mining':
            minerals.setdefault((item,name),set()).add(metric)
    minerals['uranium','ウラン']={'採掘量','埋蔵量','確認回収可能資源量'}
    for (item,name),metrics in sorted(minerals.items()):
        if item=='platinum':
            metrics.add('埋蔵量')
        ids=(item,ORES[item]) if item in ORES else (item,)
        yield '鉱産資源・燃料',name,ids,(*sorted(metrics),*TRADE)
    for name,ids,metrics in [
        ('粗鋼',('crude-steel',),('生産量',)),
        ('銑鉄',('pig-iron',),('生産量',*TRADE)),
        ('一次アルミニウム／塊状アルミニウム',('aluminium-smelter','aluminium'),('一次製錬生産量',*TRADE)),
        ('アルミナ',('alumina',),('精製生産量',*TRADE)),
        ('精製銅／精製銅・銅合金（塊）',('refined-copper',),('精製生産量',*TRADE)),
        ('その他の鉱種別精錬量',(),('精錬量',)),
        ('自動車（全車種）',('motor-vehicles',),('生産台数',*COUNT)),
        ('乗用車／HS 8703',('passenger-cars',),('生産台数',*COUNT)),
        ('商用車',('commercial-vehicle-production',),('生産台数',*COUNT)),
        ('貨物自動車（HS 8704）',('commercial-cars',),COUNT),
        ('造船・船舶',('merchant-ships',),('建造量（総トン数）',*TRADE)),
        ('半導体・集積回路',('integrated-circuits',),('製造量',*TRADE)),
        ('電子機器全体',(),('生産量',*TRADE)),
        ('化学工業（基礎化学品）',(),PROD),
        ('化学繊維全体',(),('生産量',*TRADE)),
        ('合成短繊維（HS 5503）',('synthetic-staple-fibre',),TRADE),
        ('セメント／クリンカーを含む貿易',('cement',),('生産量',*TRADE)),
        ('石油製品（原油を除くHS 2710）',('petroleum-products',),('生産量',*TRADE)),
        ('精製石油製品（Energy Institute）',('refined-oil-ei',),QUANTITY),
        ('肥料全体',(),('生産量',*TRADE)),
        ('複合肥料等（HS 3105）',('fertilizer',),TRADE),
        ('繊維全体',(),('生産量',*TRADE)),
        ('衣類全体',(),('生産量',*TRADE)),
        ('ニット・クロセ編み衣類（HS 61）',('knit-apparel',),TRADE),
        ('その他の衣類（HS 62）',('nonknit-apparel',),TRADE),
    ]:
        yield '工業',name,ids,metrics
    for item,name in [('urea','尿素'),('ammonium-sulphate','硫酸アンモニウム'),('potassium-chloride','塩化カリウム'),
                      ('npk','NPK肥料'),('dap','リン酸二アンモニウム'),('map','リン酸一アンモニウム')]:
        yield '工業',name,('fertilizer-'+item,),PROD
    for item,name in [
        ('electricity','電力全体'),('electricity-fossil','化石燃料火力'),
        ('electricity-coal','石炭火力'),('electricity-gas','天然ガス火力'),('petroleum-power','石油火力'),
        ('electricity-nuclear','原子力'),('electricity-hydro','水力'),('electricity-solar','太陽光'),
        ('electricity-wind','風力'),('geothermal-power','地熱'),('renewable-power','再生可能電力全体'),
    ]:
        metrics=POWER if item!='electricity' else (POWER[0],POWER[2])
        yield 'エネルギー',name,(item,'fossil-power') if item=='electricity-fossil' else (item,),metrics
    for code,(group,_,name,*_) in WDI.items():
        if group in {'population','society','economy','trade'}:
            yield '人口・社会・経済・貿易',name,('wdi-'+code,),('WDI '+code,)
    for item,name,metrics in [
        ('oda','政府開発援助',('ODA供与額','ODA対GNI比')),
        ('cereal-ssr','穀類自給率',('穀類自給率',)),
        ('food-ssr','食料全体の自給率',('カロリーベース',)),
        ('comtrade-japan-import','日本の主要輸入相手国',('輸入額',)),
    ]:
        yield '人口・社会・経済・貿易',name,(item,),metrics


def matching_metric(row, metric):
    compatible = {
        '飼育頭羽数':{'飼育頭数','飼育羽数','飼育頭羽数'},
        '発電量':{'発電量','純発電量','総発電量'},
        '設備容量':{'設備容量','総発電設備容量'},
    }
    if metric.startswith('WDI '):
        return row['datasetId']=='wdi-'+metric.removeprefix('WDI ')
    return row['metric'] in compatible.get(metric,{metric})


def main():
    coverage=read(DATA/'coverage.json')
    indicators=coverage['indicators']
    rankings={r['datasetId']:r for r in read(DATA/'rankings/catalog.json')['rankings']}
    counts=Counter()
    lines=[]
    current=None
    for group,name,ids,metrics in requested_rows():
        if group!=current:
            current=group
            lines.extend(['',f'## {group}','',
                '| 品目 | 指標 | 判定 | 年度・単位・系列ID |','| --- | --- | --- | --- |'])
        for metric in metrics:
            matches=[row for row in indicators if (row['itemId'] in ids or row['datasetId'] in ids)
                     and matching_metric(row,metric)]
            known=[row for row in matches if row['datasetId'] in rankings]
            status='検証済み' if any(row['status']=='verified' for row in known) else '一部収録' if known else '未収録'
            counts[status]+=1
            matched_ids={row['datasetId'] for row in known}
            if metric.startswith('WDI '):
                metric=next((row['metric'] for row in matches if row['metric']),metric)
            detail=' / '.join(
                f"{rankings[sid]['year']}年 {rankings[sid]['unit']} `{sid}`"
                +('（一部）' if not rankings[sid]['rankQuiz'] else '') for sid in sorted(matched_ids))
            if not detail:
                related=next((row['reason'] for row in matches if row['status']=='unavailable'),None)
                detail=related or '同じ定義の比較可能な原表が未収録。'
            lines.append(f'| {name} | {metric} | {status} | {detail.replace("|","／")} |')
    total=sum(counts.values())
    included=counts['検証済み']+counts['一部収録']
    output=[
        '# SPEC §3 統計網羅性の照合',
        '',
        f"集計日 {coverage['updatedAt']}。必須調査および追加依頼の対象を品目と指標の組み合わせに展開。",
        f"全{total}項目のうち検証済み{counts['検証済み']}件、一部収録{counts['一部収録']}件、未収録{counts['未収録']}件。",
        f"収録率 {included}/{total}（{100*included/total:.1f}%）。検証済みの割合 {counts['検証済み']}/{total}（{100*counts['検証済み']/total:.1f}%）。",
        '検証済みは現行の集計で出題条件を満たした系列が少なくとも一つある項目です。一部収録は対象範囲などに制約があります。年次・定義・制約は系列別に参照できます。',
        '同じ対象でも採掘・精製・埋蔵・資源量、製品の生産・貿易、物量・金額を別記。集計対象の違うHS品目は行名または系列に明記しています。',
        '',
        '原表と報告範囲は [出典](DATA_SOURCES.md)、収録した全指標と未取得理由は [coverage.json](docs/data/coverage.json) を参照。',
    ]
    text='\n'.join(output+lines)+'\n'
    (ROOT/'SPEC_COVERAGE.md').write_text(text)
    print(dict(counts))


if __name__=='__main__':
    main()
