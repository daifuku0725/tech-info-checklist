# プロジェクト概要

このリポジトリは、GUARDING-PF プロジェクトの一部として、技術情報管理チェックリスト等の Office ファイル（Excel/Word/PowerPoint）を解析し、差分抽出 → ルール化判定 → コード反映までを自動化するパイプラインです。

## 7エージェント連携パイプラインにおける位置付け

本設定は、GUARDING-PF 7エージェント連携の **Agent① ～ Agent③** に該当します。

```
[Excel/Word/PPT複数ファイル]
        ↓
   Agent① xml-converter  (Excel→XML変換)              ← office-file-reader Skill 使用
        ↓
   Agent② diff-extractor (差分抽出 → 表出力)          ← この設定で定義
        ↓
   Agent③ config-rule-validator (ルール化判定 / 確認)  ← この設定で定義
        ↓
[Agent④ code-modifier 以降に連携]
```

## 基本ルール

- 応答は日本語で行う
- 入力ファイルは `docs/excel-input/` に配置される
- 中間成果物（XML/JSON）は `docs/xml-output/` に出力する
- 差分レポートは `docs/diff-reports/` に出力する
- ルール化判定結果は `docs/rule-validation/` に出力する
- 一時ファイルは `tmp/` に作成し不要になったら削除する

## 技術スタック

- **言語**: Python 3.11
- **Excel 読み込み**: `openpyxl`, `pandas`
- **Word 読み込み**: `python-docx`
- **PowerPoint 読み込み**: `python-pptx`
- **XML 処理**: `lxml`, `xmltodict`
- **環境**: Windows 11 / PowerShell（GUARDING-PF 標準環境）

依存ライブラリは `requirements-dev.txt` を参照。

## コーディング規約

- 関数・変数名は英語のスネークケース
- コメント・docstring は日本語可
- 文字列処理時は必ず `encoding='utf-8'` を明示
- ファイルパスは `pathlib.Path` を使用
- 複数ファイル処理時は必ず処理結果のサマリ（成功件数 / 失敗件数 / スキップ件数）を出力する

## ファイル配置（GUARDING-PF 標準準拠）

```
.
├── AGENTS.md
├── .github/
│   ├── skills/
│   │   └── office-file-reader/
│   │       └── SKILL.md                    # 複数ファイル対応の読み込み手順
│   └── agents/
│       ├── diff-extractor.agent.md         # Agent② 複数ファイル差分抽出
│       └── config-rule-validator.agent.md  # Agent③ ルール化判定/コード生成
├── tools/
│   ├── excel_to_xml.py                     # Skill から呼び出される変換スクリプト
│   └── xml_diff.py                         # Agent② が呼び出す差分抽出スクリプト
├── docs/
│   ├── excel-input/                        # 入力 Excel/Word/PPT
│   ├── xml-output/                         # XML/JSON 中間成果物
│   ├── diff-reports/                       # 差分表
│   └── rule-validation/                    # ルール化判定結果
└── requirements-dev.txt
```

## エージェント間データ受け渡しの規約

各エージェントの出力は **次のエージェントの入力** として確実に読み取れるよう、以下のファイル名規約に従うこと。

| 出力エージェント | 出力先 | ファイル名規約 |
|---|---|---|
| Agent① (xml-converter) | `docs/xml-output/` | `<元ファイル名>.xml`, `<元ファイル名>.json` |
| Agent② (diff-extractor) | `docs/diff-reports/` | `diff_<タイムスタンプ>.md`, `diff_<タイムスタンプ>.json` |
| Agent③ (config-rule-validator) | `docs/rule-validation/` | `rules_<タイムスタンプ>.md`, `rules_<タイムスタンプ>.json` |

タイムスタンプ形式は `YYYYMMDD_HHMMSS`。

## 重要な注意事項

- **個人情報・機密情報注意**: チェックリストには取引先情報や担当者名が含まれる可能性があるため、外部に内容を送信するコードを生成しない
- **差分の判定根拠を明示**: 「変更あり」と判定した項目は、必ず変更前後の値とセル参照（または段落番号）を併記する
- **ルール化判定は人間の確認を尊重**: Agent③ は **デフォルトで全項目をユーザー確認モード** で動作する。一括自動化したい場合のみユーザーが明示的に `--auto` オプションを指定する
