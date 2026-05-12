"""
AWS Config Rule化判定エンジン

Excel ファイルで記載されたセキュリティ要件を読み込み、
AWS Config Rules / Lambda チェック関数でのルール化適性を判定します。
"""

import pandas as pd
from pathlib import Path
from typing import Dict, List, Tuple


def load_rules(excel_path: Path) -> List[Dict]:
    """Excel ファイルからルール候補を読み込む"""
    xl = pd.ExcelFile(excel_path)
    df = xl.parse("差分", header=None)
    rules = []
    for i, row in df.iterrows():
        if i == 0:
            continue  # ヘッダー行をスキップ
        rule_no = str(row[0]).strip() if pd.notna(row[0]) else ""
        content = str(row[1]).strip() if pd.notna(row[1]) else ""
        if rule_no and content:
            # 複数行になった説明を1行に統合
            content = " ".join(content.split())
            rules.append({"rule_no": rule_no, "content": content})
    return rules


def judge_rulability(rule: Dict) -> Tuple[str, str, str]:
    """
    ルール化適性を判定

    Returns:
        (判定結果, 理由, ルール化方法)
        判定結果: ◯ (完全に可能), △ (部分的に可能), ✗ (不可能)
    """
    rule_no = rule["rule_no"]
    content = rule["content"].lower()

    # 判定ロジック
    if "アカウント管理者" in content or "アカウント" in content and "制限" in content:
        if "払い出し" in content:
            return (
                "◯",
                "AWS IAM で払い出されたアカウント以外の使用を制限できます。"
                "IAM Identity Center (AWS SSO) のアカウント設定を監視することで実装可能。",
                "カスタム Config Rule で IAM ユーザーの出所を確認し、"
                "非承認アカウント (個人アカウント等) による AWS リソースアクセスを検出。",
            )

    if ("認証" in content or "多要素認証" in content) and ("制限" in content or "enforce" in content):
        return (
            "◯",
            "AWS IAM Identity Center の MFA 設定を通じて判定可能。"
            "IAM ポリシー、コンソール MFA ログ、STS セッションから検出可能。",
            "AWS Config カスタムルールで、IAM ユーザー/ロールに対して "
            "MFA ガード付きの assume-role ポリシーが設定されているかチェック。"
            "AWS CLI: aws iam get-user-mfa-devices, AWS Config Rule.",
        )

    if "dns" in content or "レコード" in content and ("適正運用" in content or "管理" in content):
        return (
            "△",
            "Route 53 のリソースレコード設定で一部判定可能ですが、"
            "テイクオーバー攻撃対策（外部 DNS との同期確認等）は AWS リソースのみでは判定困難。",
            "AWS Config Rule で Route 53 レコードの存在確認と妥当性チェックは可能。"
            "ただしテイクオーバー攻撃検出には外部スキャン (Qualys等) との連携が必要。"
            "部分的には Config + Lambda で実装可能。",
        )

    if ("特権" in content or "特権権限" in content) and ("認証" in content or "公開" in content):
        return (
            "◯",
            "AWS Systems Manager Session Manager の設定、"
            "IAM ロール の権限設定，EC2 セキュリティグループで検出可能。",
            "カスタム Config Rule で、特権ロール (AdministratorAccess 等) に対する "
            "assume-role の IP/MFA 制限を確認。IAM ポリシー JSON の分析で実装。",
        )

    if "ハッシュ" in content or "パスワード" in content and "暗号化" in content:
        return (
            "✗",
            "パスワード/認証情報の暗号化ポリシーの設定は AWS リソース外での実装となります。"
            "アプリケーション層や認証サーバー側での実装が必要で、"
            "AWS リソースの状態検査では判定できません。",
            "AWS Secrets Manager や AWS KMS で認証情報保護は実装可能ですが、"
            "既存システムのハッシュ化要件とは別の対応。"
            "クラウド化して Secrets Manager を採用する場合は Config Rule で検出可。",
        )

    if "資産管理" in content or "resource" in content and "management" in content:
        return (
            "△",
            "AWS Systems Manager Fleet Manager で EC2 インスタンスの管理は可能。"
            "ただし社内システムへの登録（非 AWS） 要件は AWS リソースでは判定困難。",
            "カスタム Config Rule で、全 EC2/RDS リソースに Resource Tags "
            "(例: asset_id) が付与されているか確認。"
            "Tags が存在する = 資産管理システムに登録済み、とみなす実装。",
        )

    if "なりすまし防止" in content or "偽装" in content or "impersonation" in content:
        return (
            "◯",
            "AWS IAM の AssumeRole ポリシー、STS セッションリソースタグで判定可能。"
            "CloudTrail でセッション情報の追跡も可能。",
            "カスタム Config Rule で IAM ロールに対して、"
            "条件キー (aws:PrincipalTag, aws:SourceIp, aws:MultiFactorAuthPresent) "
            "による制限が設定されているかチェック。",
        )

    # デフォルト判定
    return (
        "△",
        "一般的なセキュリティ要件です。AWS Config での判定可否は、"
        "要件の詳細次第で部分的に対応可能な場合があります。",
        "AWS リソースの設定項目と要件をマッピングし、"
        "カスタム Config Rule の実装を検討してください。",
    )


def generate_report(excel_path: Path, output_path: Path):
    """判定レポートを生成"""
    rules = load_rules(excel_path)

    report_lines = []
    report_lines.append("# AWS Config ルール化適性判定レポート")
    report_lines.append("")
    report_lines.append(f"**入力ファイル**: `{excel_path}`")
    report_lines.append(f"**生成日時**: {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report_lines.append("")

    report_lines.append("## サマリー")
    judgments = {}
    for rule in rules:
        judgment, _, _ = judge_rulability(rule)
        judgments[judgment] = judgments.get(judgment, 0) + 1

    report_lines.append(
        f"- 総ルール数: {len(rules)}"
    )
    report_lines.append(f"- ◯ 完全にルール化可能: {judgments.get('◯', 0)}")
    report_lines.append(f"- △ 部分的にルール化可能: {judgments.get('△', 0)}")
    report_lines.append(f"- ✗ ルール化不可: {judgments.get('✗', 0)}")
    report_lines.append("")

    report_lines.append("## 詳細判定結果")
    report_lines.append("")

    for rule in rules:
        judgment, reason, method = judge_rulability(rule)
        report_lines.append(f"### [{rule['rule_no']}] {judgment}")
        report_lines.append("")
        report_lines.append(f"**要件**: {rule['content'][:100]}...")
        report_lines.append("")
        report_lines.append(f"**判定**: {judgment}")
        report_lines.append("")
        report_lines.append(f"**理由**: {reason}")
        report_lines.append("")
        report_lines.append(f"**実装方法**: {method}")
        report_lines.append("")

    report_lines.append("## 完全ルール化可能なもの向け実装方法表")
    report_lines.append("")
    report_lines.append("### 実装パターン別の推奨方法")
    report_lines.append("")

    rulable_rules = [rule for rule in rules if judge_rulability(rule)[0] == "◯"]
    if rulable_rules:
        report_lines.append("| Rule番号 | 要件 | 実装パターン | チェック対象リソース | 実装方法の詳細 |")
        report_lines.append("|---|---|---|---|---|")
        for rule in rulable_rules:
            _, _, method = judge_rulability(rule)
            if "認証" in rule["content"] or "MFA" in rule["content"]:
                resource = "IAM ユーザー/ロール"
                impl = (
                    "AWS Config Custom Rule で IAM ポリシーを分析し、"
                    "MFA 強制条件 (aws:MultiFactorAuthPresent) の存在を確認"
                )
            elif "特権" in rule["content"]:
                resource = "IAM ロール"
                impl = (
                    "CloudTrail ログと IAM ポリシーから特権ロールへのアクセス制御を検証、"
                    "CloudFront / ALB アクセスロググと組み合わせて IP 制限を確認"
                )
            else:
                resource = "リソース設定"
                impl = method[:80]
            
            report_lines.append(
                f"| {rule['rule_no']} | {rule['content'][:40]}... | "
                f"IAM Policy Check | {resource} | {impl} |"
            )
    else:
        report_lines.append("**完全にルール化可能なルールはありません。**")
    
    report_lines.append("")
    report_lines.append("### 実装サンプル")
    report_lines.append("")
    report_lines.append("#### 規則 7.3(2): MFA 強制ルール")
    report_lines.append("")
    report_lines.append("```python")
    report_lines.append("# Lambda Check 関数の骨組み")
    report_lines.append("def lambda_handler(event, context):")
    report_lines.append("    config_item = json.loads(event['configurationItem'])")
    report_lines.append("    policy = config_item.get('AssumeRolePolicyDocument', {})")
    report_lines.append("    ")
    report_lines.append("    # MFA 条件の有無をチェック")
    report_lines.append("    has_mfa_condition = 'aws:MultiFactorAuthPresent' in str(policy)")
    report_lines.append("    ")
    report_lines.append("    return {")
    report_lines.append("        'compliance_type': 'COMPLIANT' if has_mfa_condition else 'NON_COMPLIANT',")
    report_lines.append("        'annotation': 'MFA ガード付き assume-role policy がある' if has_mfa_condition")
    report_lines.append("                      else 'MFA ガード条件が見つかりません'")
    report_lines.append("    }")
    report_lines.append("```")
    report_lines.append("")
    report_lines.append("#### 規則 9.2(1): 特権ロールアクセス制限ルール")
    report_lines.append("")
    report_lines.append("```python")
    report_lines.append("# 特権ロール (AdministratorAccess) への assume-role に IP/MFA 制限があるか確認")
    report_lines.append("def lambda_handler(event, context):")
    report_lines.append("    config_item = json.loads(event['configurationItem'])")
    report_lines.append("    role_name = config_item['roleName']")
    report_lines.append("    assume_role_policy = config_item.get('AssumeRolePolicyDocument')")
    report_lines.append("    ")
    report_lines.append("    # AdministratorAccess 検出")
    report_lines.append("    is_admin = 'AdministratorAccess' in str(assume_role_policy)")
    report_lines.append("    if not is_admin:")
    report_lines.append("        return {'compliance_type': 'NOT_APPLICABLE'}")
    report_lines.append("    ")
    report_lines.append("    # IP 制限または MFA 条件の確認")
    report_lines.append("    has_restriction = ('aws:SourceIp' in str(assume_role_policy) or")
    report_lines.append("                       'aws:MultiFactorAuthPresent' in str(assume_role_policy))")
    report_lines.append("    ")
    report_lines.append("    return {")
    report_lines.append("        'compliance_type': 'COMPLIANT' if has_restriction else 'NON_COMPLIANT',")
    report_lines.append("        'annotation': 'Admin ロール: アクセス制限あり' if has_restriction")
    report_lines.append("                      else 'Admin ロール: 制限なし（非準拠）'")
    report_lines.append("    }")
    report_lines.append("```")
    report_lines.append("")
    report_lines.append("### CloudFormation テンプレート例")
    report_lines.append("")
    report_lines.append("#### config-rule-mfa-enforcement.yaml")
    report_lines.append("")
    report_lines.append("```yaml")
    report_lines.append("AWSTemplateFormatVersion: '2010-09-09'")
    report_lines.append("Description: 'Config Rule: IAM ロールに MFA 強制条件があるか確認'")
    report_lines.append("")
    report_lines.append("Resources:")
    report_lines.append("  MFAEnforcementRule:")
    report_lines.append("    Type: AWS::Config::ConfigRule")
    report_lines.append("    Properties:")
    report_lines.append("      ConfigRuleName: iam-role-mfa-enforcement")
    report_lines.append("      Description: 'Check if IAM roles have MFA enforcement in policy'")
    report_lines.append("      Source:")
    report_lines.append("        Owner: LAMBDA")
    report_lines.append("        SourceIdentifier: !GetAtt CheckMFAEnforcement.Arn")
    report_lines.append("        SourceDetails:")
    report_lines.append("          - EventSource: aws.config")
    report_lines.append("            MessageType: ConfigurationItemChangeNotification")
    report_lines.append("")
    report_lines.append("  CheckMFAEnforcement:")
    report_lines.append("    Type: AWS::Lambda::Function")
    report_lines.append("    Properties:")
    report_lines.append("      FunctionName: config-check-iam-mfa-enforcement")
    report_lines.append("      Runtime: python3.11")
    report_lines.append("      Role: !GetAtt LambdaExecutionRole.Arn")
    report_lines.append("      Handler: index.lambda_handler")
    report_lines.append("      Code:")
    report_lines.append("        ZipFile: | # ← 上記の Lambda Check 関数を挿入")
    report_lines.append("          (Insert lambda function code here)")
    report_lines.append("")
    report_lines.append("  LambdaExecutionRole:")
    report_lines.append("    Type: AWS::IAM::Role")
    report_lines.append("    Properties:")
    report_lines.append("      AssumeRolePolicyDocument:")
    report_lines.append("        Version: '2012-10-17'")
    report_lines.append("        Statement:")
    report_lines.append("          - Effect: Allow")
    report_lines.append("            Principal:")
    report_lines.append("              Service: lambda.amazonaws.com")
    report_lines.append("            Action: 'sts:AssumeRole'")
    report_lines.append("      ManagedPolicyArns:")
    report_lines.append("        - arn:aws:iam::aws:policy/service-role/config-rules-for-lambda")
    report_lines.append("```")
    report_lines.append("")

    output_path.write_text("\n".join(report_lines), encoding="utf-8")
    print(f"✓ レポート生成完了: {output_path}")
    return len(rules)


if __name__ == "__main__":
    excel = Path("docs/excel-input/ss_202604_v1.xlsx")
    output = Path("output/config_rule_validation_report.md")
    output.parent.mkdir(parents=True, exist_ok=True)
    generate_report(excel, output)
