# GitHub Copilot 設定ファイル（GUARDING-PF Agent①②③ 連動版）

このセットは、GUARDING-PF プロジェクトの **Agent① (xml-converter) → Agent② (diff-extractor) → Agent③ (config-rule-validator)** を実装するための設定ファイル群です。アップロードいただいた `GUARDING-PF_実装手順書_初心者向け.docx` の手順とディレクトリ構造に準拠しています。

## 📦 含まれるファイル

```
.
├── AGENTS.md                                          # 全体ルール（GUARDING-PF パイプライン規約）
├── .github/
│   ├── skills/
│   │   └── office-file-reader/
│   │       └── SKILL.md                              # 🔄 複数ファイル対応版に修正済み
│   └── agents/
│       ├── diff-extractor.agent.md                   # ✨ 新規: 複数ファイル差分抽出
│       └── config-rule-validator.agent.md            # ✨ 新規: ルール化判定 + コード生成
├── docs/
│   ├── excel-input/                                  # 入力 Excel/Word/PPT
│   ├── xml-output/                                   # Agent① 出力
│   ├── diff-reports/                                 # Agent② 出力
│   └── rule-validation/                              # Agent③ 出力
└── README_v2.md                                      # このファイル
```

## 🎯 今回の修正内容（4点）

ご依頼いただいた4項目すべて対応しました。

### 1️⃣ SKILL を複数ファイル対応に修正

`office-file-reader/SKILL.md` を全面改訂しました。主な変更点:

- **入力パターン3種類対応**: 単一ファイル / ディレクトリ / グロブパターン
- **個別エラーハンドリング**: 1ファイル失敗で全体が落ちない構造
- **マニフェスト出力**: 処理対象一覧を `manifest.json` として残し、Agent② が利用可能に
- **処理サマリの必須化**: 成功/失敗/スキップ件数を必ず報告

### 2️⃣ 差分抽出 → 表アウトプットエージェントを作成

`diff-extractor.agent.md` を新規作成。GUARDING-PF の Agent② に該当します。

- **入力**: Agent① 出力の XML/JSON、または manifest.json、または直接 Excel/PPT/DOCX
- **比較方針の選択**: ペア比較 / ベース比較 / 全ペア比較
- **差分種別**: ADDED / REMOVED / MODIFIED の3分類
- **出力**: Markdown 表（人間用）+ JSON（Agent③ 用）
- **重要度の自動推定**: 高 / 中 / 低（最終判定は Agent③ に委ねる）

### 3️⃣ 抽出結果を手順書のフローに繋げる

`AGENTS.md` で **エージェント間データ受け渡しの規約** を明文化しました。

```
Agent② 出力: docs/diff-reports/diff_<タイムスタンプ>.json
              ↓ 自動的に Agent③ の入力になる規約
Agent③ 出力: docs/rule-validation/rules_<タイムスタンプ>.json
              ↓ Agent④/⑤ への入力（手順書のパイプラインに合流）
```

GUARDING-PF 標準のディレクトリ構造（`docs/diff-reports/`, `docs/rule-validation/`）に出力先を統一したので、手順書記載の Agent④ 以降にそのまま繋がります。

### 4️⃣ ルール化判定に「コード生成」or「項目毎の確認」工程を追加

`config-rule-validator.agent.md` を新規作成。GUARDING-PF の Agent③ に該当します。

**2つのモードを実装:**

| モード | デフォルト | 動作 |
|---|---|---|
| **確認モード** (`--interactive`) | ✅ デフォルト | 差分を1件ずつ提示、ユーザーが r/s/m/q で判定 |
| **自動モード** (`--auto`) | 明示指定時のみ | 全項目を一括判定、ルール化対象はコード自動生成 |

**コード生成機能:**

ルール化対象と判定された項目について、GUARDING-PF Lambda Check 関数の標準フォーマット（`evaluate_compliance` 関数 + `RULE_METADATA`）に従った Python コードを `tools/generated/` に出力します。生成コードは必ず `needs_review: True` フラグ付きで、Agent⑥ (code-checker) によるレビュー前提です。

**スキップ理由の構造化:**

ルール化しないと判断した項目も、理由を5カテゴリに分類:
- `ORGANIZATIONAL` / `MANUAL_PROCESS` / `TYPO_OR_FORMAT` / `OUT_OF_SCOPE` / `NEEDS_DESIGN`

これにより、コード化対象外の項目も後続作業（教育資料作成、運用手順書改訂等）に活かせます。

## 🔄 全体フロー（手順書との対応）

アップロードいただいた手順書の STEP 5 で配置する .agent.md ファイルのうち、3つを今回作成しました。

```
[手順書 STEP1〜4 で環境構築] (前提)
        ↓
[docs/excel-input/ に Excel ファイル群を配置]
        ↓
@xml-converter  (← office-file-reader Skill を呼び出し)
   → docs/xml-output/<filename>.xml + .json
   → docs/xml-output/manifest.json
        ↓
@diff-extractor docs/xml-output/manifest.json
   → docs/diff-reports/diff_<TS>.md (人間用の表)
   → docs/diff-reports/diff_<TS>.json (Agent③ 用)
        ↓
@config-rule-validator docs/diff-reports/diff_<TS>.json
   ※デフォルトは確認モード、--auto で自動モード
   → docs/rule-validation/rules_<TS>.md (判定サマリ)
   → docs/rule-validation/rules_<TS>.json (Agent④/⑤ 用)
   → tools/generated/<RuleName>Check.py (生成コード)
        ↓
[Agent④ code-modifier / Agent⑤ code-creator]  (手順書記載の後続)
```

## 🚀 セットアップ手順

手順書の STEP3〜5 に該当する作業です。

### ステップ1: 既存の GUARDING-PF プロジェクトに統合する場合

```bash
# プロジェクトフォルダに移動
cd C:\workspace\guarding-pf-ss-check

# このZIPを展開
# AGENTS.md は手順書の指示通りプロジェクトルートへ
# .github/skills/ と .github/agents/ の中身を該当箇所へコピー
```

### ステップ2: 新規プロジェクトとして使う場合

手順書の STEP1〜STEP4 を最初に実施してから、本ZIPを展開してください。手順書 STEP4 の `docs/` ディレクトリ作成と本ZIPの構造は完全に互換です。

### ステップ3: 動作確認

VS Code で Copilot Chat を開き、以下を実行:

```
# Skill 一覧を確認
/skills

# Agent 一覧を確認
@
```

`office-file-reader`、`@diff-extractor`、`@config-rule-validator` が表示されれば成功です。

## 💡 実際の使い方（典型ワークフロー）

### ワークフロー例: チェックリスト改訂版の差分をルール化

**前提**: `docs/excel-input/` に `checklist_v1.xlsx` と `checklist_v2.xlsx` を配置済み

```
[ステップ1] Excel を XML 化
> docs/excel-input/ 内の Excel ファイルを XML 化してください

  Copilot が office-file-reader skill を自動ロード
  → docs/xml-output/ に2ファイルの XML/JSON + manifest.json 生成

[ステップ2] 差分抽出
> @diff-extractor docs/xml-output/manifest.json を比較

  → 12件の差分を抽出
  → docs/diff-reports/diff_20260430_100000.md に表として出力

[ステップ3] ルール化判定（確認モード）
> @config-rule-validator docs/diff-reports/diff_20260430_100000.json

  Copilot が差分を1件ずつ提示
  ユーザーが各項目について [r/s/m/q] を選択
  → ルール化したものはコード自動生成
  → スキップしたものは理由分類付きで記録

[ステップ4] 後続エージェントへ
> @code-modifier tools/generated/PortCheckV2.py を lambda_source/ に統合
```

### 自動モード使用例（要注意）

```
> @config-rule-validator docs/diff-reports/diff_20260430_100000.json --auto

⚠️ 自動モードは差分を一括判定します。重要な項目を見落とすリスクがあるため、
   必ず最後の判定サマリをレビューしてください。
```

## 📝 補足: 各ファイルの役割再整理

| ファイル | 種類 | 役割 |
|---|---|---|
| `AGENTS.md` | 全体ルール | 常時適用される技術スタック・ファイル配置・規約 |
| `office-file-reader/SKILL.md` | 共通スキル | Office ファイル読み込みの "やり方" を提供 |
| `diff-extractor.agent.md` | 専門エージェント | 複数ファイル比較の "判断と実行" を担当 |
| `config-rule-validator.agent.md` | 専門エージェント | ルール化判定の "意思決定と生成" を担当 |

**Skill と Agent の役割分担再確認:**

- **Skill** = 「どうやるか」の手順書。複数の Agent から呼ばれる共通基盤
- **Agent** = 「何を成し遂げるか」のペルソナ。判断・対話・他エージェント呼び出しを行う

今回、Office ファイル読み込みを Skill に集約したので、新しい Agent（例えば「議事録要約 Agent」など）を後から追加しても、同じ Skill を再利用できます。

## 🔍 トラブルシューティング

| 症状 | 対処 |
|---|---|
| Skill が認識されない | VS Code で `/skills reload` を実行 |
| Agent が `@` メニューに出ない | ファイル名が `<name>.agent.md` 形式か確認、VS Code 再起動 |
| 確認モードで対話が進まない | Copilot Chat の「エージェントモード」が有効か確認 |
| 自動モードで全件スキップになる | 差分の重要度推定が低判定すぎる可能性。手動モードに切り替え |
| 文字化け | 手順書 2.5 節の `chcp 65001` を実行 |

## 📚 関連ドキュメント

- アップロードいただいた `GUARDING-PF_実装手順書_初心者向け.docx`
- (手順書記載) `GUARDING-PF_7エージェント連携手順書_v3.docx`（仕様編）
- [GitHub Copilot Agent Skills 公式ドキュメント](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills)
