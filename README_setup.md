# GitHub Copilot 設定ファイル一式 - セットアップガイド（初心者向け）

このセットでは、技術情報管理チェックリスト（Excel）を GitHub Copilot に解析させるための設定ファイルを提供しています。

## 📦 含まれるファイル

```
.
├── AGENTS.md                                        # 全体ルール（常時適用）
├── .github/
│   ├── skills/
│   │   └── office-file-reader/
│   │       └── SKILL.md                            # Office ファイル読み込み手順
│   └── agents/
│       └── checklist-reviewer.agent.md             # チェックリスト評価専門家
└── README_setup.md                                 # このファイル
```

## 🚀 セットアップ手順（GitHub 初心者向け）

### ステップ 1: GitHub アカウントとリポジトリを準備

1. [github.com](https://github.com) でアカウント作成（既にあればスキップ）
2. **New repository** をクリックして新しいリポジトリを作成
   - リポジトリ名: `tech-info-checklist`（任意）
   - Public / Private はお好みで
   - Add a README file にチェック

### ステップ 2: GitHub Copilot を有効化

1. [github.com/settings/copilot](https://github.com/settings/copilot) にアクセス
2. プランを選択（個人なら Pro $10/月、学生は無料）
3. VS Code に GitHub Copilot 拡張機能をインストール

### ステップ 3: ローカルにリポジトリをクローン

VS Code でターミナルを開いて以下を実行：

```bash
git clone https://github.com/<あなたのユーザー名>/tech-info-checklist.git
cd tech-info-checklist
```

### ステップ 4: ファイルを配置

このセットの中身をリポジトリにコピー：

```bash
# AGENTS.md をルート直下に
cp /path/to/AGENTS.md ./

# Skills と Agents を配置
mkdir -p .github/skills/office-file-reader
mkdir -p .github/agents
cp /path/to/SKILL.md .github/skills/office-file-reader/
cp /path/to/checklist-reviewer.agent.md .github/agents/

# データ用ディレクトリを作成
mkdir -p data output tmp scripts
```

### ステップ 5: Excel ファイルを配置

解析したい `checklist_kaitei.xlsx` を `data/` ディレクトリに配置します。

### ステップ 6: GitHub にコミット & プッシュ

```bash
git add .
git commit -m "GitHub Copilot 設定を追加"
git push
```

### ステップ 7: 動作確認

VS Code で GitHub Copilot Chat を開き（`Ctrl+Alt+I` または `Cmd+Ctrl+I`）、以下を試します：

```
@checklist-reviewer data/checklist_kaitei.xlsx を評価してください
```

または明示的にスキルを呼ぶ場合：

```
/office-file-reader data/checklist_kaitei.xlsx の構造を確認してください
```

## 🎯 動作の仕組み

1. **AGENTS.md** はあらゆる Copilot の応答に常時組み込まれる「全体ルール」
2. **Skill** はプロンプトの内容と description のマッチングで自動ロードされる
3. **Agent** は `@<エージェント名>` で明示的に呼び出す

## 🛠 よくあるトラブル

### Copilot が Skill を認識しない

- VS Code の Copilot 拡張が最新版か確認
- Copilot Chat で `/skills` と入力して、登録されているスキル一覧を表示
- `SKILL.md` の YAML frontmatter（`---` で囲まれた部分）が正しいか確認

### Agent が反応しない

- `.github/agents/` ディレクトリにファイルがあるか確認
- ファイル名が `<name>.agent.md` 形式になっているか確認
- VS Code を一度再起動

### 日本語のファイル名でエラーが出る

- ターミナルの文字コード設定が UTF-8 になっているか確認
- Windows の場合: `chcp 65001` を実行
- Python スクリプトでは必ず `encoding='utf-8'` を明示

## 📚 参考リンク

- [GitHub Copilot 公式ドキュメント](https://docs.github.com/copilot)
- [Agent Skills 仕様](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills)
- [Custom Instructions](https://docs.github.com/copilot/customizing-copilot/adding-custom-instructions-for-github-copilot)
- [awesome-copilot コミュニティ集](https://github.com/github/awesome-copilot)

## 🔄 拡張の方向性

慣れてきたら、以下のような拡張を検討してください。

- **新しい Skill 追加**: PDF レポート生成、グラフ作成など
- **新しい Agent 追加**: GDPR コンプライアンスレビュアー、ISO 27001 監査人など
- **MCP サーバー連携**: 社内ナレッジベースや Confluence と接続
- **GitHub Actions 連携**: PR 作成時に自動でチェックリスト評価
