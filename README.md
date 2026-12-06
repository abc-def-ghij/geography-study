# 地理ノート

高校地理の資料集と暗記をまとめた静的PWAです。地図、統計、暗記、復習の4タブで使えます。国・地域カードと統計表は相互に移動できます。統計の年度、単位、定義、出典、集計対象の制約は各表で確認できます。

## GitHub Pagesで公開する

1. `docs/` を含む変更をリポジトリの `main` ブランチに反映します。
2. GitHubのリポジトリで **Settings → Pages → Build and deployment** を開きます。
3. **Deploy from a branch** を選び、ブランチを **main**、フォルダーを **/docs** にして保存します。
4. デプロイ後、Pages画面に表示されるHTTPS URLを開きます。プロジェクトサイトは通常 `https://<所有者>.github.io/<リポジトリ>/` です。

Service Worker、マニフェスト、データの参照は公開フォルダーからの相対URLです。ローカルでもHTTPサーバーを起動して確認できます。

```sh
python3 -m http.server 3000 --directory docs
```

## iPhoneに追加してオフラインで使う

1. Safariで公開URLをオンラインで開きます。
2. 共有メニューから **ホーム画面に追加** を選びます。表示される場合は **Webアプリとして開く** を有効にします。
3. ホーム画面のアイコンからオンラインで起動し、画面上部の **オフライン利用準備完了** を待ちます。保存したファイル数が表示されます。
4. 以降は通信を切った状態で起動しても、地図・検索・統計・暗記・復習を利用できます。保存が止まった場合はオンラインに戻し、設定の **オフライン保存を再確認** を選びます。

学習履歴は端末と起動元のブラウザに保存されます。ブラウザのサイトデータを消去すると、キャッシュと履歴が失われます。設定からJSONを書き出せます。復元時には保存済み履歴を上書きする前に確認が表示されます。端末や公開URLを変更するときは書き出したJSONを使って移行します。

## データとオフラインキャッシュの更新

Python 3、curl、Popplerの `pdftotext` を使います。元データのダウンロード先 `.raw/` はGitの追跡対象外です。FAOSTATの貿易原表などは数百MBあります。各原表の取得日を以下の `YYYY-MM-DD` に指定します。

```sh
python3 scripts/fetch.py .raw
python3 scripts/countries.py .raw --date YYYY-MM-DD
python3 scripts/rankings.py .raw --date YYYY-MM-DD
python3 scripts/package_offline.py
python3 scripts/spec_audit.py
python3 scripts/audit.py --raw .raw
node tests/unit.mjs
python3 tests/browser.py
```

- 取得を中断した場合は `fetch.py .raw --reuse` で既存の原表を再利用できます。異なる取得日の原表を再利用した場合は、公開前に出典メタデータの取得日を照合してください。
- 取得ログは `.raw/fetch.log`、国コード結合から除外されたFAOSTAT行の対象名は `.raw/unmatched.json`、監査用の正規化値は `.raw/ranking-evidence.json` に出力します。
- 生成後に `docs/data/coverage.json` と `docs/data/sources.json` を確認します。定義や単位が変わった系列には新しいIDを使います。比較可能性、利用条件、表の上位値を確認してからデプロイします。
- `docs/` のファイルを編集した場合は `package_offline.py` を再実行します。キャッシュのバージョンはファイルの内容から決まります。学習履歴は別に保持されます。
- ブラウザテストの開発依存は Python Playwright、Chromium、OpenSSL です。Chromiumのパスは `CHROMIUM` 環境変数で指定できます。
- WebKitの試験は `python3 -m playwright install webkit` の後に `python3 tests/browser.py --webkit` を実行します。端末での試験項目は [iPhoneチェックリスト](IPHONE_CHECKLIST.md) にあります。

## 収録範囲と検証

国連加盟193か国、オブザーバー2、台湾とコソボを収録します。地図の線はNatural Earthの既定境界を用い、国・地域の地位が争われている場合は国カードに注記を添えています。国別資料の一部は英語で、統計や民族・宗教の未確認項目は未取得として表示します。

- [データ収録状況](DATA_COVERAGE.md)
- [SPECの品目・指標別の網羅性監査](SPEC_COVERAGE.md)
- [データの出典と再利用条件](DATA_SOURCES.md)
- [検証結果](VALIDATION.md)
- [実装記録](PROGRESS.md)
- [残作業](TODO.md)
