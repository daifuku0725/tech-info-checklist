---
name: office-file-reader
description: Microsoft Office 形式のファイル (.xlsx, .xlsm, .docx, .pptx) を読み込んで構造化データを抽出する。単一ファイルでも、ディレクトリ内の複数ファイルでも一括処理可能。Excel の複数シート・結合セル・複雑な見出し構造、Word の段落/テーブル、PowerPoint のスライド/テキストフレームに対応。Agent① (xml-converter) や Agent② (diff-extractor) から呼び出される基盤スキル。
license: MIT
---

# Office ファイル読み込みスキル（複数ファイル対応版）

Microsoft Office 形式ファイル（Excel/Word/PowerPoint）を読み込み、構造化データとして抽出する作業手順です。**単一ファイル、複数ファイル、ディレクトリ一括** のいずれにも対応しています。

## いつ使うか

- ユーザーが Office ファイルを `docs/excel-input/` に配置して内容について質問した時
- Agent① (xml-converter) が Excel→XML 変換を行う時
- Agent② (diff-extractor) が複数ファイルを比較する前段としてデータを取り出す時
- ファイル形式変換が必要な時（Excel → CSV/JSON/XML、Word → Markdown など）

## 事前準備

```bash
pip install pandas openpyxl python-docx python-pptx lxml xmltodict
```

## 共通の処理フロー（重要）

入力ファイル数に関わらず、必ず以下の3段階で処理してください。

```
1. 入力解析: 単一ファイル or ディレクトリ or 複数指定 を判別
        ↓
2. 構造把握: 各ファイルのシート/段落/スライド構造を先に確認
        ↓
3. データ抽出: 構造に応じた抽出ロジックを適用
```

## 1. 入力パターンの判別ロジック

ユーザーが指定するパスは、以下の3パターンのいずれかです。スキルは自動的に判別してください。

```python
from pathlib import Path

def resolve_input_files(input_path: str) -> list[Path]:
    """
    入力パスから処理対象ファイル一覧を返す。
    - 単一ファイルパス → そのファイル1件
    - ディレクトリパス → 配下の .xlsx/.xlsm/.docx/.pptx すべて
    - グロブパターン → マッチするファイルすべて
    """
    p = Path(input_path)
    extensions = {".xlsx", ".xlsm", ".docx", ".pptx"}

    if p.is_file():
        return [p] if p.suffix.lower() in extensions else []

    if p.is_dir():
        return sorted([
            f for f in p.iterdir()
            if f.is_file() and f.suffix.lower() in extensions
        ])

    # グロブ表現
    parent = p.parent if p.parent.exists() else Path(".")
    return sorted([
        f for f in parent.glob(p.name)
        if f.suffix.lower() in extensions
    ])
```

## 2. 複数ファイル処理時の必須ルール

### ルールA: ファイル単位で完結させる

1ファイルの処理失敗が他のファイルに波及しないよう、必ず try-except で個別に囲んでください。

```python
results = {"success": [], "failed": [], "skipped": []}

for file_path in resolve_input_files(input_path):
    try:
        result = process_single_file(file_path)
        results["success"].append({"file": str(file_path), "data": result})
    except Exception as e:
        results["failed"].append({"file": str(file_path), "error": str(e)})

# 最後に必ずサマリを表示
print(f"成功: {len(results['success'])} / 失敗: {len(results['failed'])} / スキップ: {len(results['skipped'])}")
```

### ルールB: 出力ファイル名は元ファイル名をベースに

複数ファイルを処理した場合、出力ファイル名がぶつからないよう **元ファイル名 + 拡張子変更** を基本にします。

```python
# 入力: docs/excel-input/checklist_v1.xlsx
# 出力: docs/xml-output/checklist_v1.xml, docs/xml-output/checklist_v1.json
output_xml = Path("docs/xml-output") / f"{input_file.stem}.xml"
output_json = Path("docs/xml-output") / f"{input_file.stem}.json"
```

### ルールC: 全ファイルのメタ情報をマニフェストに記録する

複数ファイルを処理した時は、**処理対象一覧をマニフェストファイル** として残します。後続の Agent② が「どのファイル群を比較すべきか」を知るために必要です。

```python
import json
from datetime import datetime

manifest = {
    "processed_at": datetime.now().isoformat(),
    "input_pattern": input_path,
    "files": [
        {
            "source": str(f["file"]),
            "output_xml": str(Path("docs/xml-output") / f"{Path(f['file']).stem}.xml"),
            "output_json": str(Path("docs/xml-output") / f"{Path(f['file']).stem}.json"),
            "rows": f["data"].get("row_count"),
            "sheets": f["data"].get("sheet_names"),
        }
        for f in results["success"]
    ],
    "failed": results["failed"],
}

manifest_path = Path("docs/xml-output/manifest.json")
manifest_path.write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2),
    encoding="utf-8"
)
```

## 3. Excel ファイル (.xlsx, .xlsm) の処理手順

### ステップ1: 構造把握（必ず最初に実施）

```python
from openpyxl import load_workbook

def inspect_excel(file_path: Path) -> dict:
    """データ抽出前に必ず実行。シート・見出し・結合セルの状況を返す"""
    wb = load_workbook(file_path, data_only=True)
    info = {"file": str(file_path), "sheets": []}

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        # 先頭5行をプレビュー
        preview = []
        for row in ws.iter_rows(min_row=1, max_row=5, values_only=True):
            preview.append(row)

        info["sheets"].append({
            "name": sheet_name,
            "max_row": ws.max_row,
            "max_col": ws.max_column,
            "merged_cells": [str(rng) for rng in ws.merged_cells.ranges],
            "preview": preview,
        })
    return info
```

### ステップ2: パターン別の抽出方法

| 構造パターン | 識別方法 | 抽出方法 |
|---|---|---|
| 単純な表（見出し1行+データ） | 1行目に列名らしき文字列 | `pd.read_excel()` |
| タイトル+空行+見出し+データ | 上部に NaN 多数 | `pd.read_excel(header=N, skiprows=...)` |
| フォーム形式（縦書きラベル） | 1〜2列目に項目名、右が値 | openpyxl で個別セル読み |
| チェックリスト（番号+説明+チェック欄） | 列が "番号|説明|チェック" 構造 | header 行を特定して読み込み |

### よくある落とし穴

| 症状 | 原因 | 対策 |
|---|---|---|
| 列名が `Unnamed: 0` ばかり | 見出しが1行目ではない | `header=N` で指定 |
| データが NaN だらけ | 結合セルで値が左上だけ | openpyxl で `merged_cells` 展開 |
| 数式の結果が None | `data_only=False` で開いた | `data_only=True` を必ず指定 |
| 改行コードが文字列に混入 | セル内改行 (`\n`) | `.str.replace('\n', ' ')` |
| 文字化け | 文字コード未指定 | `encoding='utf-8'` 明示 |

## 4. Word ファイル (.docx) の処理手順

```python
from docx import Document

def extract_docx(file_path: Path) -> dict:
    doc = Document(file_path)
    return {
        "paragraphs": [
            {"style": p.style.name, "text": p.text}
            for p in doc.paragraphs if p.text.strip()
        ],
        "tables": [
            [[cell.text for cell in row.cells] for row in table.rows]
            for table in doc.tables
        ],
    }
```

## 5. PowerPoint ファイル (.pptx) の処理手順

```python
from pptx import Presentation

def extract_pptx(file_path: Path) -> dict:
    prs = Presentation(file_path)
    slides = []
    for i, slide in enumerate(prs.slides, 1):
        texts = []
        tables = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    text = "".join(run.text for run in para.runs)
                    if text.strip():
                        texts.append(text)
            if shape.has_table:
                tables.append([
                    [cell.text for cell in row.cells]
                    for row in shape.table.rows
                ])
        slides.append({"index": i, "texts": texts, "tables": tables})
    return {"slides": slides}
```

## 6. 出力規約（GUARDING-PF パイプライン準拠）

| 用途 | 出力先 | 形式 |
|---|---|---|
| 構造化データ | `docs/xml-output/<元ファイル名>.json` | JSON, UTF-8, `ensure_ascii=False` |
| XML 形式 | `docs/xml-output/<元ファイル名>.xml` | UTF-8, インデント整形 |
| 処理対象一覧 | `docs/xml-output/manifest.json` | JSON |
| 処理ログ | `docs/xml-output/conversion-log.md` | Markdown |

## 7. 報告フォーマット（必須）

処理完了後、ユーザーに以下のサマリを必ず提示してください。

```markdown
## 処理サマリ

- 処理対象: 〇件
- 成功: 〇件
- 失敗: 〇件
- スキップ: 〇件（対応外形式）

### 成功ファイル
| ファイル | 形式 | サイズ | シート/段落数 |
|---|---|---|---|

### 失敗ファイル
| ファイル | エラー内容 |
|---|---|

### 次の作業の提案
- Agent② (diff-extractor) で差分抽出する場合: `@diff-extractor` を呼び出す
- 単一ファイルを更に詳しく見る場合: 具体的なファイルを指定して質問する
```
