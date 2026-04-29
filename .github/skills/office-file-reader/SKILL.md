---
name: office-file-reader
description: Microsoft Office 形式のファイル (.xlsx, .xlsm, .docx, .pptx) を読み込んでテキストや構造化データを抽出する。Excel の複数シート・結合セル・複雑な見出し構造にも対応。ユーザーが Office ファイルの中身を確認・解析・変換したい時に使用する。
license: MIT
---

# Office ファイル読み込みスキル

Microsoft Office 形式のファイル（Excel、Word、PowerPoint）を読み込み、内容を構造化データまたはテキストとして抽出するための作業手順です。

## いつ使うか

- ユーザーが `.xlsx`, `.xlsm`, `.docx`, `.pptx` ファイルを `data/` 配置して内容について質問した時
- ファイル間でデータを変換する時（Excel → CSV/JSON/XML、Word → Markdown など）
- レポート生成のためにファイル内容を読み取る必要がある時

## 事前準備

```bash
pip install pandas openpyxl python-docx python-pptx
```

## Excel ファイル (.xlsx, .xlsm) の読み込み手順

### ステップ1: まずファイル構造を把握する

データを処理する前に **必ず** 全シートの構造を確認してください。いきなり pandas で読み込むと、結合セルや見出し行のせいで列がずれることがあります。

```python
from openpyxl import load_workbook
from pathlib import Path

file_path = Path("data/checklist_kaitei.xlsx")
wb = load_workbook(file_path, data_only=True)

print(f"シート一覧: {wb.sheetnames}")
for sheet_name in wb.sheetnames:
    ws = wb[sheet_name]
    print(f"--- {sheet_name}: {ws.max_row} 行 x {ws.max_column} 列 ---")
    # 先頭 5 行をダンプして見出しを確認
    for row in ws.iter_rows(min_row=1, max_row=5, values_only=True):
        print(row)
```

### ステップ2: 構造を踏まえて読み込み方を決める

- **単純な表**（1行目が見出し、データが続く）→ `pandas.read_excel()` でOK
- **複雑な見出し**（タイトル行、空行、結合セルあり）→ `header=` と `skiprows=` を指定
- **完全に非定型**（フォーム形式など）→ openpyxl で直接セル参照

### ステップ3: pandas での読み込み例

```python
import pandas as pd

# 全シート一括読み込み
sheets = pd.read_excel(file_path, sheet_name=None)

# 特定シートだけ、見出し行を指定
df = pd.read_excel(file_path, sheet_name="自己チェックリスト",
                   header=7, usecols="B:E")
```

### よくある落とし穴

| 症状 | 原因 | 対策 |
|---|---|---|
| 列名が `Unnamed: 0` ばかりになる | 見出し行が1行目ではない | `header=N` を指定 |
| データが NaN だらけ | 結合セルで値が左上だけにある | openpyxl で merged_cells を展開 |
| 数式の結果が None | `data_only=False` で開いた | `data_only=True` を指定 |
| 改行コードが文字列に含まれる | セル内改行 (`\n`) | `.str.replace('\n', ' ')` で除去 |

## Word ファイル (.docx) の読み込み手順

```python
from docx import Document

doc = Document("data/example.docx")

# 段落をすべて取得
for para in doc.paragraphs:
    if para.text.strip():
        print(f"[{para.style.name}] {para.text}")

# テーブルを取得
for i, table in enumerate(doc.tables):
    print(f"--- Table {i} ---")
    for row in table.rows:
        cells = [cell.text for cell in row.cells]
        print(cells)
```

## PowerPoint ファイル (.pptx) の読み込み手順

```python
from pptx import Presentation

prs = Presentation("data/example.pptx")

for i, slide in enumerate(prs.slides, 1):
    print(f"--- Slide {i} ---")
    for shape in slide.shapes:
        if shape.has_text_frame:
            for para in shape.text_frame.paragraphs:
                text = "".join(run.text for run in para.runs)
                if text.strip():
                    print(text)
        if shape.has_table:
            for row in shape.table.rows:
                print([cell.text for cell in row.cells])
```

## 出力規約

抽出したデータを保存する場合、以下のいずれかの形式を使ってください。

- **構造化データ** → `output/<元ファイル名>.json`（UTF-8、`ensure_ascii=False`）
- **プレーンテキスト** → `output/<元ファイル名>.txt`
- **表形式** → `output/<元ファイル名>.csv`（UTF-8 BOM 付きで Excel 互換）

## 報告の仕方

ファイルを読み込んだ後、ユーザーに以下を報告してください。

1. ファイル種別とサイズ
2. シート/ページ数と各々の概要
3. 検出された特殊構造（結合セル、画像、数式など）
4. 抽出に成功したデータ件数
5. 次の作業の提案
