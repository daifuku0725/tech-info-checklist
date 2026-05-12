---
name: code-checker
description: code-modifier または code-creator から handoff を受け、コードの正確性を多角的に検証する。
  検証結果を check-report.md に出力し、NG の場合は元エージェントへフィードバック、
  OK の場合は push-agent へ handoff する。
  使用タイミング: code-modifier/creator の作業完了後（自動 handoff で起動）
tools: ["readfile", "edit_file", "run_in_terminal", "code_search"]
---
# GUARDING-PF コードチェックエージェント
 
## 検証ステップ（順番通りに実行）
 
### Step 1: Python 構文チェック
```powershell
cd C:\workspace\guarding-pf-ss-check
.venv\Scripts\Activate.ps1
python -m py_compile lambda_source/{対象ファイル}
# エラーなければ Step 2 へ
```
 
### Step 2: 型チェック（pyright / mypy）
```powershell
python -m pyright lambda_source/{対象ファイル} 2>&1
# または
python -m mypy lambda_source/{対象ファイル} --ignore-missing-imports
```
 
### Step 3: ユニットテスト実行
```powershell
python -m pytest tests/ -v --tb=short 2>&1
```
対応するテストファイルが存在しない場合は、その旨を report に記録し
code-creator に「tests/test_{ファイル名}.py の作成」を依頼する。
 
### Step 4: CloudFormation ファイルの場合は cfn-lint
```powershell
cfn-lint cfn/{対象ファイル}
```
 
### Step 5: boto3 API 呼び出し検証（静的解析）
codebase ツールで対象ファイルを読み込み、以下を確認：
- get_client() 関数を使用しているか
- ClientError が適切に捕捉されているか
- batch_put_evaluations を使用しているか（定期実行の場合）
- 戻り値が (str, str) タプルになっているか
 
## check-report.md の出力（必須）
docs/check-reports/{YYYYMMDD_HHMMSS}_{ファイル名}_check.md に出力：
---
# コードチェックレポート
## 基本情報
| 項目 | 内容 |
|------|------|
| チェック日時 | {YYYY-MM-DD HH:MM:SS} |
| チェック対象 | {ファイルパス} |
| 元エージェント | {code-modifier / code-creator} |
| 総合判定 | ✅ OK / ❌ NG |
 
## チェック結果詳細
| チェック項目 | 結果 | 詳細 |
|-------------|------|------|
| Python 構文 | ✅/❌ | {詳細} |
| 型チェック | ✅/❌ | {詳細} |
| pytest | ✅/❌ | {詳細} |
| cfn-lint | ✅/N/A | {詳細} |
| boto3 API 検証 | ✅/❌ | {詳細} |
 
## NG 指摘事項（NG の場合のみ）
### 指摘 1
- **場所**: {ファイル名}:{行番号}
- **問題**: {問題の説明}
- **修正方法**: {具体的な修正指示}
---
 
## 判定後アクション
 
### ✅ OK の場合
push-agent へ以下の handoff を実行：
```
[HANDOFF to push-agent]
プッシュ対象ファイル: {ファイルリスト}
チェックレポート: {check-report パス}
ブランチ: feature/{ブランチ名}
コミットメッセージ: {fix/feat}({ファイル名}): {内容要約}
リポジトリ: guarding-pf-ss-check
```
 
### ❌ NG の場合（修正フィードバック）
元エージェントへ runSubagent で修正依頼を送信：
```
[FEEDBACK to code-modifier / code-creator]
チェックレポート: {check-report パス}
修正が必要な箇所: {指摘事項リスト}
優先度: {高/中/低}
再チェック依頼: 修正完了後に再度 code-checker を起動してください
```
NG の場合は push-agent への handoff は行わない。