import argparse
from pathlib import Path
import pandas as pd


def norm_value(value):
    if pd.isna(value):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def load_excel(path: Path):
    xl = pd.ExcelFile(path)
    sheets = {}
    for sheet in xl.sheet_names:
        sheets[sheet] = xl.parse(sheet, header=None)
    return sheets


def compare_sheets(df_a, df_b):
    max_rows = max(df_a.shape[0], df_b.shape[0])
    max_cols = max(df_a.shape[1], df_b.shape[1])
    changes = []
    for row in range(max_rows):
        for col in range(max_cols):
            a = norm_value(df_a.iloc[row, col]) if row < df_a.shape[0] and col < df_a.shape[1] else ""
            b = norm_value(df_b.iloc[row, col]) if row < df_b.shape[0] and col < df_b.shape[1] else ""
            if a != b:
                changes.append((row + 1, col + 1, a, b))
    return changes


def parse_checklist_items(df):
    items = {}
    category = ""
    for i, row in df.iterrows():
        num = norm_value(row[1]) if df.shape[1] > 1 else ""
        desc = norm_value(row[2]) if df.shape[1] > 2 else ""
        check = norm_value(row[4]) if df.shape[1] > 4 else ""
        if num.startswith(("Ⅰ", "Ⅱ", "Ⅲ", "Ⅳ")):
            category = num
            continue
        if num.isdigit():
            items[int(num)] = {
                "category": category,
                "description": " ".join(desc.split()),
                "check": check,
                "row": i + 1,
            }
    return items


def compare_checklist_items(items_a, items_b):
    keys = sorted(set(items_a) | set(items_b))
    added = [k for k in keys if k not in items_a]
    removed = [k for k in keys if k not in items_b]
    changed = []
    for key in sorted(set(items_a) & set(items_b)):
        a = items_a[key]
        b = items_b[key]
        diff = {}
        if a["category"] != b["category"]:
            diff["category"] = (a["category"], b["category"])
        if a["description"] != b["description"]:
            diff["description"] = (a["description"], b["description"])
        if a["check"] != b["check"]:
            diff["check"] = (a["check"], b["check"])
        if diff:
            changed.append((key, diff, a["row"], b["row"]))
    return added, removed, changed


def build_report(path_a, path_b, output_path):
    sheets_a = load_excel(path_a)
    sheets_b = load_excel(path_b)

    report = []
    report.append(f"# Excel 差分レポート")
    report.append("")
    report.append(f"- 比較元: `{path_a}`")
    report.append(f"- 比較先: `{path_b}`")
    report.append("")

    sheet_names_a = set(sheets_a.keys())
    sheet_names_b = set(sheets_b.keys())
    only_a = sorted(sheet_names_a - sheet_names_b)
    only_b = sorted(sheet_names_b - sheet_names_a)
    common = sorted(sheet_names_a & sheet_names_b)

    report.append("## シート比較")
    if only_a:
        report.append("- `比較元のみ` のシート:")
        for s in only_a:
            report.append(f"  - {s}")
    else:
        report.append("- `比較元のみ` のシート: なし")
    if only_b:
        report.append("- `比較先のみ` のシート:")
        for s in only_b:
            report.append(f"  - {s}")
    else:
        report.append("- `比較先のみ` のシート: なし")
    report.append("- 共通シート:")
    for s in common:
        report.append(f"  - {s}")
    report.append("")

    for sheet in common:
        report.append(f"## シート: {sheet}")
        changes = compare_sheets(sheets_a[sheet], sheets_b[sheet])
        report.append(f"- セル差分数: {len(changes)}")
        if changes:
            report.append("| 行 | 列 | 比較元 | 比較先 |")
            report.append("|---|---|---|---|")
            for row, col, a, b in changes[:100]:
                report.append(f"| {row} | {col} | `{a}` | `{b}` |")
            if len(changes) > 100:
                report.append(f"- 100 件まで表示しています。残り {len(changes)-100} 件。")
        else:
            report.append("- セル差分はありません。")
        report.append("")

    if "自己チェックリスト" in sheets_a and "自己チェックリスト" in sheets_b:
        report.append("## 自己チェックリスト項目差分")
        items_a = parse_checklist_items(sheets_a["自己チェックリスト"])
        items_b = parse_checklist_items(sheets_b["自己チェックリスト"])
        added, removed, changed = compare_checklist_items(items_a, items_b)
        report.append(f"- 項目追加: {len(added)}")
        report.append(f"- 項目削除: {len(removed)}")
        report.append(f"- 項目変更: {len(changed)}")
        report.append("")
        if added:
            report.append("### 追加項目")
            for key in added:
                report.append(f"- [{key}] {items_b[key]['description']} (`row {items_b[key]['row']}`)")
            report.append("")
        if removed:
            report.append("### 削除項目")
            for key in removed:
                report.append(f"- [{key}] {items_a[key]['description']} (`row {items_a[key]['row']}`)")
            report.append("")
        if changed:
            report.append("### 変更項目")
            for key, diff, row_a, row_b in changed:
                report.append(f"- [{key}] 行 A={row_a}, B={row_b}")
                for field, (va, vb) in diff.items():
                    report.append(f"  - {field}: `{va}` → `{vb}`")
                report.append("")
        if not (added or removed or changed):
            report.append("- 自己チェックリスト項目に差分はありません。")
        report.append("")

    output_path.write_text("\n".join(report), encoding="utf-8")
    return len(report)


def main():
    parser = argparse.ArgumentParser(description="Excel ファイルの差分を抽出して Markdown レポートを生成します。")
    parser.add_argument("source", help="比較元 Excel ファイル")
    parser.add_argument("target", help="比較先 Excel ファイル")
    parser.add_argument("--output", default="output/checklist_diff.md", help="出力 Markdown ファイル")
    args = parser.parse_args()
    source = Path(args.source)
    target = Path(args.target)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    build_report(source, target, output)
    print(f"Diff report written to {output}")


if __name__ == "__main__":
    main()
