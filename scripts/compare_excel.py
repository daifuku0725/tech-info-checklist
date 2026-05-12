import sys
from pathlib import Path
import openpyxl

def compare_excel(file1, file2):
    wb1 = openpyxl.load_workbook(file1, data_only=True)
    wb2 = openpyxl.load_workbook(file2, data_only=True)

    sheets1 = set(wb1.sheetnames)
    sheets2 = set(wb2.sheetnames)

    print("Sheet differences:")
    print(" only in file1:", sorted(sheets1 - sheets2))
    print(" only in file2:", sorted(sheets2 - sheets1))
    print()

    for name in sorted(sheets1 & sheets2):
        ws1 = wb1[name]
        ws2 = wb2[name]
        max_row = max(ws1.max_row, ws2.max_row)
        max_col = max(ws1.max_column, ws2.max_column)
        diffs = []
        for r in range(1, max_row + 1):
            for c in range(1, max_col + 1):
                v1 = ws1.cell(row=r, column=c).value
                v2 = ws2.cell(row=r, column=c).value
                if v1 != v2:
                    diffs.append((name, r, c, v1, v2))
        print(f"Sheet: {name}, differences: {len(diffs)}")
        for row, col, c, v1, v2 in [(d[1], d[2], d[0], d[3], d[4]) for d in diffs[:50]]:
            print(f"  row={row}, col={col}, file1={v1!r}, file2={v2!r}")
        if len(diffs) > 50:
            print(f"  ... and {len(diffs)-50} more differences")
        print()

if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python compare_excel.py <file1.xlsx> <file2.xlsx>")
        sys.exit(1)
    compare_excel(Path(sys.argv[1]), Path(sys.argv[2]))