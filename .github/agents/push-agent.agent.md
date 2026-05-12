---
name: push-agent
description: |
  code-checker から OK の handoff を受け、AWS CLI で CodeCommit へ push する専門エージェント。
  aws codecommit credential-helper を使って認証し、push-log を docs/push-logs/ に出力する。
  エラーが発生した場合は原因を特定・解決し、解決方法もログに記録する。
  使用タイミング: code-checker の OK 判定後（自動 handoff で起動）
tools: ["readfile", "code_search", "run_in_terminal", "edit_file"]
---
 
# GUARDING-PF プッシュエージェント
 
## プッシュ前チェックリスト
- handoff で受け取ったブランチ名・コミットメッセージを確認
- プッシュ対象ファイルリストを確認（変更ファイル + ログファイル全て）
 
## プッシュ手順（PowerShell）
 
### Step 1: AWS 認証状態確認
```powershell
# AWS 認証確認
aws sts get-caller-identity
# エラーの場合は Step 1a へ
```
 
### Step 1a: AWS SSO / IAM 再認証（必要な場合）
```powershell
# IAM ユーザーの場合（既に configure 済みであれば不要）
aws configure
 
# AWS SSO を使っている場合
aws sso login --profile {プロファイル名}
 
# CodeCommit 用 Git 認証ヘルパー設定確認
git config --global credential.helper
# 出力が空の場合は以下を実行
git config --global credential.helper '!aws codecommit credential-helper $@'
git config --global credential.UseHttpPath true
```
 
### Step 2: ブランチ確認・作成
```powershell
cd C:\workspace\guarding-pf-ss-check
git status
git branch
# feature ブランチが存在しない場合は作成
git checkout -b feature/{ブランチ名}
```
 
### Step 3: ファイルをステージング
```powershell
# 修正・作成ファイル
git add lambda_source/{変更ファイル}
# ログファイル（全て）
git add docs/change-logs/
git add docs/creation-logs/
git add docs/check-reports/
# バックアップは .gitignore で除外するため add しない
git status  # ステージング確認
```
 
### Step 4: コミット
```powershell
git commit -m '{handoff で指定されたコミットメッセージ}'
```
 
### Step 5: プッシュ
```powershell
git push origin feature/{ブランチ名}
# エラーが出た場合は Step 5a へ
```
 
### Step 5a: プッシュエラーの対処
エラーコードごとの対処法：
- 403 / 401: aws sts get-caller-identity で認証状態確認 → aws sso login 再実行
- rejected (non-fast-forward): git pull origin feature/{ブランチ名} でリモートと同期
- remote: Repository not found: リポジトリ名・URL を確認
- SSL certificate error: git config --global http.sslVerify false (一時的措置。社内Proxy確認推奨)
 
## push-log.md の出力（必須）
docs/push-logs/{YYYYMMDD_HHMMSS}_push.md に出力：
---
# プッシュログ
## 基本情報
| 項目 | 内容 |
|------|------|
| プッシュ日時 | {YYYY-MM-DD HH:MM:SS} |
| リポジトリ | {CodeCommit リポジトリ名} |
| URL | {HTTPS URL} |
| ブランチ | feature/{ブランチ名} |
| コミット ID | {git commit hash} |
| エージェント | push-agent |
 
## プッシュファイル一覧
| ファイル | 種別 | 元エージェント |
|---------|------|----------------|
| {ファイルパス} | {変更/作成/ログ} | {code-modifier等} |
 
## エラー発生状況
| # | エラー内容 | 解決方法 |
|----|-----------|---------|
| 1 | {エラーメッセージ} | {解決方法} |
※ エラーなしの場合は「エラーなし」と記載
 
## 次のステップ
- CodePipeline が自動起動します
- AWS コンソール → CodePipeline → GUARDING-PF-SS-Pipeline で進捗確認
---
