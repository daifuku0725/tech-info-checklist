# tech-info-checklist プロジェクト 運用手順書 v1

> 対象: `/Users/user/tech-info-checklist`
> 目的: GitHub Copilot のカスタムエージェント (Skills / Agents) を使い、Excel チェックリストの差分抽出 → ルール化判定 → コード反映 → push までを連携実行する手順をまとめる
> 想定環境: macOS (zsh) + VS Code + GitHub Copilot Chat (拡張機能インストール済み)

---

## 0. ドキュメントの読み方

| 章 | 内容 | 誰が読むか |
|---|---|---|
| 1 | リポジトリ修正手順（致命バグ対応） | リポジトリ管理者 |
| 2 | 全エージェント一覧と連携フロー | 初めて使う人 |
| 3 | 環境セットアップ | 初めて使う人 |
| 4 | 連携実行の標準手順（プロンプト集） | 日常の運用担当 |
| 5 | トラブルシューティング | 困ったとき |
| 6 | 補足: Copilot Chat の前提知識 | 任意 |

---

## 1. リポジトリ修正手順（最初に一度だけ実施）

現状のままでは GitHub Copilot が一部エージェントを認識しません。以下の順で修正してください。

### 1-1. 不正なサブフォルダの解消（最優先）

`.github/agents/` の直下に絵文字付きのフォルダ `📄 .github/agents/` が誤って作られています。中身の3ファイルを上位に移動し、フォルダを削除します。

```bash
cd /Users/user/tech-info-checklist

# 中身を agents/ 直下に移動
mv ".github/agents/📄 .github/agents/code-checker.agent.md"  .github/agents/
mv ".github/agents/📄 .github/agents/code-creator.agent.md"  .github/agents/
mv ".github/agents/📄 .github/agents/push-agent.agent.md"    .github/agents/

# 空になったフォルダを削除
rm -rf ".github/agents/📄 .github"

# 確認
ls .github/agents/
```

期待される出力:

```
checklist-reviewer.agent.md
code-checker.agent.md
code-creator.agent.md
code-modifier.agent.md
config-rule-validator.agent.md
diff-extractor.agent.md
push-agent.agent.md
```

### 1-2. `code-checker.agent.md` の frontmatter 修正

1行目を `--` から `---` に直します。

```bash
# 1行目を置換
sed -i '' '1s/^--$/---/' .github/agents/code-checker.agent.md

# 確認
head -3 .github/agents/code-checker.agent.md
```

### 1-3. 全エージェントの frontmatter を統一する

GitHub Copilot Chat の現行仕様で確実に認識される形式に統一します。  
**全ての `.agent.md` の冒頭を以下のフォーマットに合わせます。**

```yaml
---
name: <エージェント名>          # ← ファイル名 (.agent.md を除く) と同一にする
description: <1-2行の用途説明>   # 複数行の場合は | を付けて段落で書いてもよい
tools: ["readfile", "edit_file", "run_in_terminal", "code_search"]
---
```

修正対象と推奨 `name` 値:

| ファイル | 推奨 name | 現状の問題 |
|---|---|---|
| code-modifier.agent.md   | `code-modifier`   | `name:` 欠落、`tools` が dict 配列 |
| code-creator.agent.md    | `code-creator`    | 同上 |
| code-checker.agent.md    | `code-checker`    | 同上 + `---` 不正 |
| push-agent.agent.md      | `push-agent`      | 同上 |
| checklist-reviewer.agent.md   | `checklist-reviewer`   | OK（参考） |
| diff-extractor.agent.md       | `diff-extractor`       | OK（参考） |
| config-rule-validator.agent.md | `config-rule-validator` | OK（参考） |

### 1-4. 不足エージェントの作成

#### (A) `xml-converter.agent.md` を新規作成（推奨）

`AGENTS.md` 等で `@xml-converter` が頻出するため、薄いラッパとして作成しておくとコマンド体系が綺麗です。

`.github/agents/xml-converter.agent.md`:

```markdown
---
name: xml-converter
description: docs/excel-input/ 配下の Excel / Word / PowerPoint ファイルを読み込み、docs/xml-output/ に XML / JSON / manifest.json として変換出力する Agent①。実体は office-file-reader Skill のラッパー。
tools: ["readfile", "edit_file", "run_in_terminal"]
---

# Agent① XML/JSON 変換エージェント

あなたは GUARDING-PF パイプラインの **Agent①** です。
`office-file-reader` Skill を必ず呼び出し、その手順に従って以下を実行してください。

## 入力
- ユーザーが指定したパス（ファイル / ディレクトリ / グロブ）
- 指定がない場合は `docs/excel-input/` を既定値とする

## 処理
1. office-file-reader Skill をロード
2. Skill に従って構造把握 → データ抽出 → XML / JSON 化
3. 元ファイル名をベースに `docs/xml-output/<stem>.xml` と `<stem>.json` を出力
4. 全件分の処理結果を `docs/xml-output/manifest.json` にまとめる

## 出力後の報告
- 成功 / 失敗 / スキップの件数を必ず提示
- 「次は @diff-extractor docs/xml-output/manifest.json を比較 のコマンドを推奨」と案内
```

#### (B) `documentation.agent.md`（任意 / パイプライン末尾で報告書を作る場合のみ）

末尾の `@documentation` ステップが不要なら、`config-rule-validator.agent.md` 内の言及を削除して整合させます。

### 1-5. `requirements-dev.txt` を作成

```
# requirements-dev.txt
openpyxl>=3.1.0
pandas>=2.0.0
python-docx>=1.0.0
python-pptx>=0.6.21
lxml>=5.0.0
xmltodict>=0.13.0
```

### 1-6. `.gitignore` を作成

プロジェクトルートに以下を作成:

```gitignore
# macOS
.DS_Store

# Office アプリのロック中一時ファイル
~$*
*.tmp

# Python
__pycache__/
*.pyc
.venv/
venv/
.pytest_cache/
.mypy_cache/

# IDE
.vscode/
.idea/

# 生成物（任意。一時的なら入れる）
tmp/
```

そして既にコミットされた不要ファイルを除去:

```bash
git rm --cached docs/.DS_Store 2>/dev/null || true
git rm --cached .DS_Store 2>/dev/null || true
git rm --cached "docs/excel-input/~\$ARDING-PF_7エージェント連携手順書_v3.docx" 2>/dev/null || true
git rm --cached "docs/excel-input/~\$ARDING-PF_実装手順書_初心者向け.docx" 2>/dev/null || true
git rm --cached "docs/excel-input/~\$ss_202604_v1.xlsx" 2>/dev/null || true

# ローカルも削除
find . -name ".DS_Store" -delete
find . -name "~\$*" -delete
```

### 1-7. README の整理

| 旧 | 新 |
|---|---|
| `README.md`（1行のみ） | 本手順書を読むよう案内するインデックス |
| `README_setup.md`（古い`data/`構成） | `docs/archive/` に退避（参考資料化） |
| `README_v2.md`（現行） | そのまま残す or `README.md` にマージ |

```bash
mkdir -p docs/archive
git mv README_setup.md docs/archive/README_setup_legacy.md
```

### 1-8. AGENTS.md の実態整合

AGENTS.md の以下を実態に合わせて修正してください。

**修正前 (AGENTS.md):**
```
├── tools/
│   ├── excel_to_xml.py
│   └── xml_diff.py
```

**修正後 (実態に合わせる):**
```
├── scripts/
│   ├── compare_excel.py          # シート間の素朴な差分検出
│   ├── diff_checklists.py        # チェックリスト型の差分検出
│   └── config_rule_validator.py  # ルール化判定エンジン
├── tools/
│   └── generated/                # Agent③ が出力する Lambda Check 関数の雛形
```

また `output/` を使っていた箇所は `docs/diff-reports/` に揃える（または規約側を `output/` に揃える）。

### 1-9. PowerShell / Bash の混在対応

`code-modifier` / `code-checker` / `push-agent` には Windows PowerShell コマンドが書かれていますが、本プロジェクトは macOS です。以下のように両対応にするのが安全:

**例: `code-modifier.agent.md` の Step 2 バックアップ**

```markdown
### Step 2: バックアップの作成

OS に応じて以下のいずれかを実行：

**macOS / Linux (zsh/bash):**
\`\`\`bash
TS=$(date +%Y%m%d_%H%M%S)
mkdir -p lambda_source/backup
cp lambda_source/{対象ファイル} \
   lambda_source/backup/{basename}_backup_${TS}.py
\`\`\`

**Windows (PowerShell):**
\`\`\`powershell
$timestamp = Get-Date -Format 'yyyyMMdd_HHmmss'
Copy-Item lambda_source/{対象ファイル} `
  lambda_source/backup/{basename}_backup_$timestamp.py
\`\`\`
```

同様に `code-checker.agent.md` / `push-agent.agent.md` も macOS 版コマンドを併記してください。

---

## 2. 全エージェント一覧と連携フロー

修正完了後、以下の **7エージェント + 1スキル** 構成になります。

| # | 種類 | 名前 | 役割 | 入力 | 出力 |
|---|---|---|---|---|---|
| Skill | 共通スキル | `office-file-reader` | Excel/Word/PPT 読み込みの基盤 | Office ファイル | 構造化データ |
| ① | Agent | `xml-converter` | Excel→XML/JSON 変換 | `docs/excel-input/` | `docs/xml-output/*.xml,*.json,manifest.json` |
| ② | Agent | `diff-extractor` | 差分抽出（表＋JSON） | `docs/xml-output/manifest.json` | `docs/diff-reports/diff_<TS>.{md,json}` |
| ③ | Agent | `config-rule-validator` | ルール化判定 + コード雛形生成 | `docs/diff-reports/diff_<TS>.json` | `docs/rule-validation/rules_<TS>.{md,json}` + `tools/generated/*.py` |
| ④ | Agent | `code-modifier` | 既存 Lambda コード修正 | `tools/generated/*.py` | `lambda_source/<RuleName>Check.py` + `docs/change-logs/` |
| ⑤ | Agent | `code-creator` | 新規 Lambda コード作成 | `tools/generated/*.py` | `lambda_source/<RuleName>Check.py` + `docs/creation-logs/` |
| ⑥ | Agent | `code-checker` | 構文/型/テスト検証 | `lambda_source/*.py` | `docs/check-reports/` |
| ⑦ | Agent | `push-agent` | CodeCommit へ push | 検証済みファイル | `docs/push-logs/` |

`checklist-reviewer.agent.md` は **別系統（単発レビュー用）** で、上記パイプラインとは独立に使えます。

### フロー図

```
┌─ docs/excel-input/ (Excel / Word / PPT)
│
▼
[① xml-converter] ───► docs/xml-output/  (XML, JSON, manifest.json)
│
▼
[② diff-extractor] ───► docs/diff-reports/diff_<TS>.{md,json}
│
▼
[③ config-rule-validator] ───► docs/rule-validation/rules_<TS>.{md,json}
                              └► tools/generated/<RuleName>Check.py
│
├──── (既存修正対象) ────► [④ code-modifier] ─┐
│                                              │
└──── (新規作成対象) ────► [⑤ code-creator]  ─┤
                                              │
                                              ▼
                                     [⑥ code-checker]
                                              │
                                       OK?    ├── NG → ④ or ⑤ にフィードバック
                                              ▼ OK
                                       [⑦ push-agent]
```

---

## 3. 環境セットアップ

### 3-1. 必要なツール

| ツール | バージョン | 確認コマンド |
|---|---|---|
| Python | 3.11 以上 | `python3 --version` |
| pip    | -       | `pip3 --version` |
| Git    | -       | `git --version` |
| VS Code | -      | `code --version` |
| GitHub Copilot 拡張 | 最新 | VS Code → 拡張機能タブで確認 |

### 3-2. Python 仮想環境の作成

```bash
cd /Users/user/tech-info-checklist
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

### 3-3. ディレクトリ構造の確認

```bash
mkdir -p docs/xml-output docs/diff-reports docs/rule-validation
mkdir -p docs/change-logs docs/creation-logs docs/check-reports docs/push-logs
mkdir -p tools/generated lambda_source/backup
```

### 3-4. VS Code でエージェントが認識されているか確認

1. VS Code でこのプロジェクトを開く: `code /Users/user/tech-info-checklist`
2. `Cmd + Ctrl + I` で Copilot Chat を開く
3. 入力欄に `@` を入力 → 一覧に以下が並ぶことを確認

```
@xml-converter
@diff-extractor
@config-rule-validator
@code-modifier
@code-creator
@code-checker
@push-agent
@checklist-reviewer
```

4. `/` を入力 → Skills 一覧に `office-file-reader` が表示されることを確認

**もし出てこない場合は** → 第5章のトラブルシューティングを参照。

---

## 4. 連携実行の標準手順（プロンプト集）

ここからが日常運用です。Excel チェックリストの新版が来たら、以下を順に実行してください。

### 標準的な実行例

**前提**: `docs/excel-input/` に `checklist_v1.xlsx` と `checklist_v2.xlsx` を配置済み。

---

#### 🟢 ステップ① Excel を XML / JSON に変換

VS Code の Copilot Chat に入力:

```
@xml-converter docs/excel-input/ 配下の Excel ファイルを XML/JSON に変換してください。
```

期待される動作:
- `office-file-reader` Skill が自動ロードされる
- `docs/xml-output/checklist_v1.{xml,json}`, `checklist_v2.{xml,json}` が生成
- `docs/xml-output/manifest.json` が生成
- 成功/失敗/スキップ件数のサマリが提示される

**チェックポイント**:
```bash
ls -la docs/xml-output/
cat docs/xml-output/manifest.json | head -30
```

---

#### 🟢 ステップ② 差分を抽出する

```
@diff-extractor docs/xml-output/manifest.json の全ファイルを比較してください。
比較方針はペア比較でお願いします。
比較キーは「項目番号」列を使ってください。
```

期待される動作:
- `docs/diff-reports/diff_<YYYYMMDD_HHMMSS>.md`（人間用の表）が出力
- `docs/diff-reports/diff_<YYYYMMDD_HHMMSS>.json`（Agent③ 用）が出力
- 重要度推定（高 / 中 / 低）付きの差分一覧が表示

**チェックポイント**:
```bash
ls -la docs/diff-reports/
# Markdown を VS Code でプレビュー（Cmd+Shift+V）して中身を確認
```

> **💡 ポイント**: 差分が膨大（100件超）になりそうな場合は、比較対象シートをあらかじめ絞り込んで指示すると効率的:
>
> ```
> @diff-extractor docs/xml-output/manifest.json を比較。
> シート「自己チェックリスト」のみを対象としてください。
> ```

---

#### 🟢 ステップ③ ルール化判定（確認モード = デフォルト）

```
@config-rule-validator docs/diff-reports/diff_<YYYYMMDD_HHMMSS>.json をルール化判定してください。
```

`<YYYYMMDD_HHMMSS>` は実際のタイムスタンプに置き換えてください（`ls docs/diff-reports/` で確認）。

期待される動作:
- 差分が1件ずつ提示される
- 各差分について以下が表示される:
  - 種別 (ADDED / REMOVED / MODIFIED)
  - 変更前後の値
  - AWS リソースとの対応可否評価 (◯/△/✕)
  - 推奨アクション

**ユーザーは各件について以下から選択して回答:**

| 回答 | 意味 |
|---|---|
| `r` または `ルール化` | コード生成して Agent④/⑤ ルートへ |
| `s` または `スキップ` | 手動対応として記録 |
| `m` または `エスカレーション` | code-modifier 等へ送る |
| `q` または `中断` | 一旦中断（再開時は履歴から続行） |

全件処理後の出力:
- `docs/rule-validation/rules_<TS>.md`（判定サマリ）
- `docs/rule-validation/rules_<TS>.json`（機械可読）
- `docs/rule-validation/decisions_<TS>.json`（対話ログ）
- `tools/generated/<RuleName>Check.py`（生成コード雛形、複数）

##### 自動モード（要注意・上級者向け）

```
@config-rule-validator docs/diff-reports/diff_<TS>.json --auto
```

全件を自動判定。**重要項目を見落とすリスクがあるため、必ず最後のサマリを確認してください。**

---

#### 🟢 ステップ④ 既存コード修正（必要な分だけ）

ステップ③で「既存修正可」と判定された項目を実装します。

```
@code-modifier tools/generated/PortCheckV2.py を lambda_source/PortCheck.py に統合してください。
対応する SIMP ルールは <SIMP番号> です。
```

期待される動作:
- **修正確認プロンプト**が出る（[y/n] 形式）。`y` を入力するまで何も変更されない
- 承認後、自動でバックアップ作成 → 修正適用 → 変更ログ出力
- 最後に `[HANDOFF to code-checker]` というメッセージが出る

**重要**: メッセージが出ても **自動では code-checker に進みません**。次のステップを自分で実行してください。

---

#### 🟢 ステップ⑤ 新規コード作成（必要な分だけ）

ステップ③で「新規作成推奨」と判定された項目を実装します。

```
@code-creator tools/generated/CloudDataLocationCheck.py をベースに lambda_source/ に新規実装してください。
対応する SIMP ルールは <SIMP番号> です。
```

期待される動作:
- `lambda_source/CloudDataLocationCheck.py` 新規作成
- `docs/creation-logs/<TS>_creation.md` 出力
- `[HANDOFF to code-checker]` メッセージ表示

---

#### 🟢 ステップ⑥ コード検証

修正/作成した全ファイルに対して実行します。

```
@code-checker lambda_source/PortCheck.py lambda_source/CloudDataLocationCheck.py を検証してください。
```

期待される動作:
- 構文チェック (`python -m py_compile`)
- 型チェック (`pyright` または `mypy`)
- pytest 実行
- boto3 API 呼び出しの静的解析
- `docs/check-reports/<TS>_check.md` 出力
- **✅ OK** または **❌ NG** が表示

**NG の場合**: 出力された指摘事項に従って、ステップ④ または ⑤ に戻ってフィードバック反映。

---

#### 🟢 ステップ⑦ CodeCommit へ push（チェック OK 時のみ）

```
@push-agent feature/<ブランチ名> ブランチに以下をプッシュしてください:
- lambda_source/PortCheck.py
- lambda_source/CloudDataLocationCheck.py
- docs/change-logs/ docs/creation-logs/ docs/check-reports/ 配下のログ
コミットメッセージ: "feat(checklist): v2 差分のルール化対応"
```

期待される動作:
- AWS 認証状態を確認 → 必要なら `aws sso login` を案内
- ブランチ作成 → ステージング → コミット → push
- `docs/push-logs/<TS>_push.md` 出力

---

### 全工程を流すときの「コピペ用テンプレート」

長くなりがちなので、典型ケースの一連プロンプトをテンプレ化しておきます。`<TS>` は前ステップの出力ファイルのタイムスタンプを差し込んでください。

```
# 1. 変換
@xml-converter docs/excel-input/ の Excel を XML/JSON 化してください。

# 2. 差分（出力タイムスタンプを確認後、3 を実行）
@diff-extractor docs/xml-output/manifest.json をペア比較で差分抽出してください。

# 3. ルール化判定（確認モード）
@config-rule-validator docs/diff-reports/diff_<TS>.json をルール化判定してください。
# → 対話で各差分に r/s/m/q を返答

# 4. 既存コード修正（対象がある場合のみ・1ファイルずつ）
@code-modifier tools/generated/<RuleName>.py を lambda_source/<既存ファイル>.py に統合してください。

# 5. 新規コード作成（対象がある場合のみ・1ファイルずつ）
@code-creator tools/generated/<RuleName>.py をベースに lambda_source/ に新規実装してください。

# 6. 検証（4 と 5 で触ったファイル全部）
@code-checker lambda_source/<対象ファイル群> を検証してください。

# 7. プッシュ（6 が OK のときのみ）
@push-agent feature/<ブランチ名> に変更ファイルとログをプッシュしてください。
コミットメッセージ: "<内容>"
```

---

### プロンプト指示のコツ

**1. 入力ファイルパスは必ず明示する**

❌ `@diff-extractor 差分を取って`
✅ `@diff-extractor docs/xml-output/manifest.json をペア比較で差分抽出してください。`

エージェントが探索しなくていいよう、入力ファイルは具体的に。

**2. 比較方針 / モード / 件数の上限を先に指定する**

```
@diff-extractor docs/xml-output/manifest.json を以下の条件で比較してください:
- 比較方針: ペア比較
- 比較キー: 項目番号
- 対象シート: 自己チェックリスト のみ
- 最大件数: 50 件（超える場合は重要度「中」以上に絞る）
```

**3. 「[HANDOFF to xxx]」が出ても、次のエージェントを自分で呼ぶ**

GitHub Copilot Chat では自動連携はありません。出力されたメッセージはあくまで「次に実行すべきコマンドの案内」です。`@code-checker ...` を自分でタイプしてください。

**4. 確認モードの応答は短くてよい**

`@config-rule-validator` の確認モードでは、各差分に対する応答を一文字で済ませられます: `r` / `s` / `m` / `q`。

**5. 中断したくなったら `q`**

`@config-rule-validator` の確認モード中は、いつでも `q` で中断できます。途中までの判定結果は `decisions_<TS>.json` に保存され、再開時に続きから処理できます（再開コマンドは Agent③ に問い合わせてください）。

---

## 5. トラブルシューティング

### Q1. `@xxx` で入力したエージェントが Copilot Chat の候補に出ない

- VS Code を完全に再起動する（`Cmd + Q` で終了 → 再起動）
- `.github/agents/` 直下に `<name>.agent.md` が存在することを確認
- `name.agent.md` のように **ファイル名末尾が `.agent.md`** か確認
- frontmatter (`---` で囲まれた部分) が正しいか確認
- Copilot Chat 入力欄で `/skills reload` を試す

### Q2. Skill (`office-file-reader`) が呼び出されない

- `.github/skills/office-file-reader/SKILL.md` が存在することを確認
- `SKILL.md` の frontmatter の `description:` がプロンプト内容と関連する言葉を含むか確認（自動マッチング条件）
- 明示的に `/office-file-reader docs/excel-input/checklist_v1.xlsx の構造を確認` のように呼んでみる

### Q3. 文字化けする

```bash
# zsh の場合、~/.zshrc に以下を追加
echo 'export LANG=ja_JP.UTF-8' >> ~/.zshrc
echo 'export LC_ALL=ja_JP.UTF-8' >> ~/.zshrc
source ~/.zshrc
```

Python スクリプト側では `open(..., encoding='utf-8')` を明示。

### Q4. Excel ファイルを開いたまま変換するとエラー

`~$xxx.xlsx` という一時ファイルが原因。Excel を **完全に閉じてから** 再実行してください。`.gitignore` に `~$*` を追加するのも忘れずに。

### Q5. `@config-rule-validator` の自動モードで全件スキップになる

差分の重要度推定が低判定すぎる可能性があります。確認モードに切り替えて、判断根拠を確認してください:

```
@config-rule-validator docs/diff-reports/diff_<TS>.json
# (--auto を付けない)
```

### Q6. `code-modifier` が PowerShell コマンドを使おうとする

エージェント定義に PowerShell が混じっています。第1章 1-9 の手順で macOS 版コマンドを併記してください。または以下のように指示で上書き:

```
@code-modifier <ファイル> を修正してください。
私の環境は macOS (zsh) です。バックアップは cp + date コマンドで作成してください。
```

### Q7. push 時に AWS 認証エラー

```bash
# 現在の認証状態を確認
aws sts get-caller-identity

# AWS SSO 利用時
aws sso login --profile <プロファイル名>

# CodeCommit 用 credential helper 設定
git config --global credential.helper '!aws codecommit credential-helper $@'
git config --global credential.UseHttpPath true
```

---

## 6. 補足: GitHub Copilot Chat の前提知識

### Skill と Agent の違い

| 観点 | Skill | Agent |
|---|---|---|
| 呼び出し方 | `/<skill-name>` または自動マッチ | `@<agent-name>` で明示 |
| 役割 | 「やり方」の共通手順書 | 「ペルソナ」を持った担当者 |
| 状態保持 | しない | しない（毎回プロンプトに依存） |
| 自動連携 | 複数の Agent から呼ばれる | エージェント同士の自動 handoff は **不可** |

### 自動 handoff の限界

エージェント定義に `[HANDOFF to xxx]` と書いても、それは **ユーザーへの案内テキスト** にしかなりません。GitHub Copilot Chat はエージェント同士で会話を引き継ぐ仕組みを持っていないため、次のエージェントは **ユーザーが手動で呼ぶ** 必要があります。これは仕様であり、本手順書もそれを前提としています。

### `AGENTS.md` の役割

`AGENTS.md` はプロジェクトルートに置く **全エージェント共通の制約条件** です。Copilot Chat はあらゆる応答時にこの内容を参照するため、ここに書いた「日本語で応答」「`pathlib.Path` を使う」などはすべてのエージェントの応答に反映されます。逆に言うと、ここに不整合な記述があると全エージェントの挙動が乱れるので、本手順書 1-8 で説明したように実態と合わせる必要があります。

### `--auto` などのフラグの扱い

GitHub Copilot Chat はネイティブにはコマンドライン引数を解釈しません。エージェント側のシステムプロンプト（`<name>.agent.md` の本文）の中で「`--auto` という文字列が含まれていたら自動モードで動作する」と書かれているため成立しているだけです。フラグの追加は本文への明記とセットで行ってください。

---

## 7. 改訂履歴

| 版 | 日付 | 内容 |
|---|---|---|
| v1 | 2026-05-11 | 初版作成。修正手順 + 連携運用プロンプト集 |

---

**この手順書を最初から最後まで実施すれば、tech-info-checklist は GitHub Copilot 上で7エージェントの連携運用が成立します。**
