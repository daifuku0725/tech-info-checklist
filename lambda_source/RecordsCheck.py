import boto3
from botocore.config import Config
import json
import datetime
import logging

import global_value as g
from config_common import *

# ══════════════════════════════════════════════════════════════
# AWS クライアント設定（共通）
# ══════════════════════════════════════════════════════════════
config = Config(
    retries={
        "max_attempts": 10,
        "mode": "standard"
    }
)

AWS_ROUTE53_CLIENT = get_client('route53', config)
AWS_SES_CLIENT = get_client('ses', config)
AWS_CONFIG_CLIENT = get_client('config', config)


# ══════════════════════════════════════════════════════════════
# 共通ユーティリティ関数
# ══════════════════════════════════════════════════════════════

# ══════════════════════════════════════════════════════════════
# 共通：annationなどの文字数超過エラー対策関数
def safe_annotation(message, max_len=256):

    if not message:
        return message
    if len(message) <= max_len:
        return message
    return message[:max_len - 3] + "..."

# ══════════════════════════════════════════════════════════════
# 共通：専用評価PUT用関数
def second_build_evaluation(resource_id, compliance_state, ordering_timestamp,
                            resource_type='AWS::Route53::HostedZone', annotation=None):

    return {
        'ComplianceResourceType': resource_type,
        'ComplianceResourceId': resource_id,
        'ComplianceType': compliance_state,
        'OrderingTimestamp': ordering_timestamp,
        **({'Annotation': annotation} if annotation else {})
    }
# ══════════════════════════════════════════════════════════════
# 共通：前回の評価結果で、今回の評価に含まれないリソースをNOT_APPLICABLEして非表示
def clear_previous_evaluations(config_client, config_rule_name, current_evaluations, ordering_timestamp):

    try:
        # 今回の評価対象リソースIDのセットを作成
        current_resource_ids = set()
        for evaluation in current_evaluations:
            resource_id = evaluation.get('ComplianceResourceId')
            resource_type = evaluation.get('ComplianceResourceType')
            if resource_id and resource_type:
                # リソースタイプとIDの組み合わせをキーにする
                # 区切り文字は ::: を使わない文字列（|||）を使用
                current_resource_ids.add(f"{resource_type}|||{resource_id}")
        
        g.logger.info(f"[CLEAR] Current evaluation resource count: {len(current_resource_ids)}")
        
        # 前回の評価結果を取得
        previous_resources = set()
        paginator = config_client.get_paginator('get_compliance_details_by_config_rule')
        
        for page in paginator.paginate(
            ConfigRuleName=config_rule_name,
            ComplianceTypes=['COMPLIANT', 'NON_COMPLIANT']
        ):
            for result in page.get('EvaluationResults', []):
                eval_result_id = result.get('EvaluationResultIdentifier', {})
                resource_id = eval_result_id.get('EvaluationResultQualifier', {}).get('ResourceId')
                resource_type = eval_result_id.get('EvaluationResultQualifier', {}).get('ResourceType')
                
                if resource_id and resource_type:
                    previous_resources.add(f"{resource_type}|||{resource_id}")
        
        g.logger.info(f"[CLEAR] Previous evaluation resource count: {len(previous_resources)}")
        
        # 前回存在したが今回存在しないリソースを特定
        removed_resources = previous_resources - current_resource_ids
        g.logger.info(f"[CLEAR] Resources to clear: {len(removed_resources)}")
        
        # 削除対象リソースに対してNOT_APPLICABLE評価を作成
        clear_evaluations = []
        for resource_key in removed_resources:
            parts = resource_key.split('|||')
            if len(parts) == 2:
                resource_type, resource_id = parts
                clear_evaluations.append(second_build_evaluation(
                    resource_id=resource_id,
                    compliance_state='NOT_APPLICABLE',
                    ordering_timestamp=ordering_timestamp,
                    resource_type=resource_type,
                    annotation='評価対象外（削除または除外）'
                ))
                g.logger.info(f"[CLEAR] Clearing: {resource_type} :: {resource_id}")
        
        return clear_evaluations
        
    except Exception as e:
        g.logger.error(f"[CLEAR] Error clearing previous evaluations: {e}")
        return []

# ══════════════════════════════════════════════════════════════
# ホストゾーン一覧からレコード一覧を取得する関数
def get_record_sets(zone_id):

    record_sets = []
    paginator = AWS_ROUTE53_CLIENT.get_paginator('list_resource_record_sets')
    for page in paginator.paginate(HostedZoneId=zone_id):
        record_sets.extend(page['ResourceRecordSets'])
    return record_sets


# ══════════════════════════════════════════════════════════════
# SESドメイン取得関数
# ══════════════════════════════════════════════════════════════

def get_verified_ses_domains(with_details=False):

    identities = []
    paginator = AWS_SES_CLIENT.get_paginator('list_identities')

    # SESに登録されているドメインIdentity一覧取得
    try:
        for page in paginator.paginate(IdentityType='Domain'):
            identities.extend(page.get('Identities', []))
    except Exception as e:
        g.logger.error(f"Failed to fetch SES identities: {e}")
        return set() if not with_details else []

    if not identities:
        return set() if not with_details else []

    # DNS認証の検証状況を取得
    try:
        response = AWS_SES_CLIENT.get_identity_verification_attributes(Identities=identities)
        verification_attrs = response.get('VerificationAttributes', {})
    except Exception as e:
        g.logger.error(f"Failed to get verification attributes: {e}")
        return set() if not with_details else []

    # VerificationStatusが'Success'のドメインを抽出
    verified_domains_original = [
        domain
        for domain, attr in verification_attrs.items()
        if attr.get('VerificationStatus') == 'Success'
    ]

    if not verified_domains_original:
        return set() if not with_details else []

    # ── with_details=False の場合（SIMP10037用）──
    if not with_details:
        # 正規化（末尾ドット削除、小文字化）してset型で返す
        return {domain.rstrip('.').lower() for domain in verified_domains_original}

    # ── with_details=True の場合（SIMP10036用）──
    # カスタム MAIL FROM ドメイン情報を取得
    mail_from_attrs = {}
    try:
        response = AWS_SES_CLIENT.get_identity_mail_from_domain_attributes(
            Identities=verified_domains_original
        )
        mail_from_attrs = response.get('MailFromDomainAttributes', {})
    except Exception as e:
        g.logger.error(f"Failed to get mail from domain attributes: {e}")

    # DKIM属性を取得（トークン含む）
    dkim_attrs = {}
    try:
        response = AWS_SES_CLIENT.get_identity_dkim_attributes(
            Identities=verified_domains_original
        )
        dkim_attrs = response.get('DkimAttributes', {})
    except Exception as e:
        g.logger.error(f"Failed to get DKIM attributes: {e}")

    # 結果を整形
    result = []
    for original_domain in verified_domains_original:
        # 正規化（末尾ドット削除、小文字化）
        normalized_domain = original_domain.rstrip('.').lower()
        
        domain_info = {
            'domain': normalized_domain,
            'mail_from_domain': None,
            'dkim_tokens': []
        }

        # カスタム MAIL FROM ドメイン
        if original_domain in mail_from_attrs:
            mail_from_attr = mail_from_attrs[original_domain]
            mail_from_domain = mail_from_attr.get('MailFromDomain')
            mail_from_status = mail_from_attr.get('MailFromDomainStatus')
            # MailFromDomainStatusが存在する場合のみ有効
            if mail_from_domain and mail_from_status:
                domain_info['mail_from_domain'] = mail_from_domain.rstrip('.').lower()

        # DKIMトークン
        if original_domain in dkim_attrs:
            dkim_attr = dkim_attrs[original_domain]
            dkim_status = dkim_attr.get('DkimVerificationStatus', '').lower()
            if dkim_attr.get('DkimEnabled') and dkim_status == 'success':
                tokens = dkim_attr.get('DkimTokens', [])
                domain_info['dkim_tokens'] = [token.lower() for token in tokens]

        result.append(domain_info)

    return result


# ══════════════════════════════════════════════════════════════
# 共通SPFチェック関数（内部ロジック）
# ══════════════════════════════════════════════════════════════

def check_spf_txt_values(txt_values):

    for val in txt_values:
        val_l = val.lower() if isinstance(val, str) else str(val).lower()
        
        # v=spf1 が含まれているかチェック
        if 'v=spf1' in val_l:
            # -all が含まれているかチェック
            if '-all' in val_l:
                return True, None  # SPF設定済
            else:
                return False, 'SPF設定不備'
    
    # v=spf1 を含むTXTレコードが見つからない
    return False, 'SPFなし'

# ══════════════════════════════════════════════════════════════
# 共通DMARCチェック SIMP10036,37共通 strict_policy:  - False: p=quarantine または p=reject を許可（SIMP10036用）- True: p=reject のみを許可（SIMP10037用）
# ══════════════════════════════════════════════════════════════
def check_dmarc_txt_values(txt_values, strict_policy=False):

    has_dmarc_like_record = False
    
    for val in txt_values:
        val_l = val.lower() if isinstance(val, str) else str(val).lower()
        
        # DMARCらしきレコードを検出（'dmarc'または'p='を含む）
        if 'dmarc' in val_l or 'p=' in val_l:
            has_dmarc_like_record = True
        
        # v=DMARC1 が正しく含まれているかチェック
        if 'v=dmarc1' not in val_l:
            continue  # v=DMARC1が無い場合は次のレコードへ
        
        # ポリシーチェック
        if strict_policy:
            # SIMP10037: p=reject のみ許可
            if 'p=reject' in val_l:
                return True, None  # DMARC設定済
            else:
                return False, 'DMARC設定不備'
        else:
            # SIMP10036: p=quarantine または p=reject を許可
            if 'p=quarantine' in val_l or 'p=reject' in val_l:
                return True, None  # DMARC設定済
            else:
                return False, 'DMARC設定不備'
    
    # DMARCらしきレコードがあったが、v=DMARC1が正しくない
    if has_dmarc_like_record:
        return False, 'DMARC設定不備'
    
    # DMARCレコードが見つからない
    return False, 'DMARCなし'


#  ──────────────────────────────────────────────────────────────
# SIMP10036: 送信ドメイン認証設定チェック
#  ──────────────────────────────────────────────────────────────
def send_domains_check(configuration_item, rule_parameters, result_token, event):
    evaluations = []

    # イベント情報からタイムスタンプを取得（Config評価結果の順序付けに使用）
    invoking_event = json.loads(event['invokingEvent'])
    ordering_timestamp = invoking_event.get('notificationCreationTime', datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"))

    # ── ① SES で DNS 認証済みのドメイン一覧とカスタム MAIL FROM ドメイン情報を取得する ──
    ses_domain_info = get_verified_ses_domains(with_details=True)
    g.logger.info(f"ses_domain_info: {json.dumps(ses_domain_info, ensure_ascii=False)}")
    
    if not ses_domain_info:
        # 認証済みドメインが無ければ評価対象が存在しないため対象外で終了
        evaluations.append(second_build_evaluation(
            'AWS::::Account', 'NOT_APPLICABLE', ordering_timestamp,
            annotation='SESドメイン認証設定が検出されない'
        ))
        return evaluations

    # SESドメインとカスタム MAIL FROM ドメインを評価対象として収集
    domains_to_check = []
    for info in ses_domain_info:
        ses_domain = info['domain']
        mail_from_domain = info.get('mail_from_domain')
        dkim_tokens = info.get('dkim_tokens', [])
        
        # 元のSESドメイン
        domains_to_check.append({
            'domain': ses_domain,
            'type': 'ses_domain',
            'dkim_tokens': dkim_tokens
        })
        
        # カスタム MAIL FROM ドメイン（設定されている場合）
        if mail_from_domain:
            domains_to_check.append({
                'domain': mail_from_domain,
                'type': 'mail_from_domain',
                'dkim_tokens': dkim_tokens  # 同じDKIMトークンを使用
            })

    g.logger.info(f"domains_to_check: {len(domains_to_check)} domains")

    # ── ② Route53 の全ホストゾーン一覧を取得する ──
    hosted_zones = []
    paginator = AWS_ROUTE53_CLIENT.get_paginator('list_hosted_zones')
    for page in paginator.paginate():
        hosted_zones.extend(page['HostedZones'])

    if not hosted_zones:
        # ホストゾーンが無ければ評価対象が存在しないため対象外で終了
        evaluations.append(second_build_evaluation(
            'AWS::::Account', 'NOT_APPLICABLE', ordering_timestamp,
            annotation='ホストゾーンが検出されない'
        ))
        return evaluations

    # ── ③ 評価対象ドメインと紐づくホストゾーンを絞り込む ──
    # all_matched = { domain: [{ zone_name, zone_id, dkim_tokens }, ...] }
    all_matched = {}
    for zone in hosted_zones:
        zone_name = zone['Name'].rstrip('.').lower()
        zone_id = zone['Id']
        
        for domain_info in domains_to_check:
            domain = domain_info['domain'].lower()
            
            # ドメインがゾーンと同じか、ゾーンのサブドメインであればマッチ
            # 例: domain=mail.hagumi-sv.com, zone_name=hagumi-sv.com → マッチ
            if domain == zone_name or domain.endswith("." + zone_name):
                all_matched.setdefault(domain, []).append({
                    'zone_name': zone_name,
                    'zone_id': zone_id,
                    'dkim_tokens': domain_info['dkim_tokens'],
                    'domain_type': domain_info['type']
                })

    g.logger.info("all_matched=%s", json.dumps(all_matched, ensure_ascii=False))

    if not all_matched:
        # ドメインに紐づくゾーンが見つからなければ対象外で終了
        evaluations.append(second_build_evaluation(
            'AWS::::Account', 'NOT_APPLICABLE', ordering_timestamp,
            resource_type='AWS::Route53::HostedZone',
            annotation='SESドメインに紐づくホストゾーンが検出されない'
        ))
        return evaluations

    # ── ④ 各ドメインとそれに紐づく各ゾーンを順に処理する ──
    for domain, zone_list in all_matched.items():
        for zone_info in zone_list:
            try:
                zone_id = zone_info['zone_id']
                zone_name = zone_info['zone_name']
                dkim_tokens = zone_info['dkim_tokens']
                domain_type = zone_info['domain_type']

                # ── ⑤ 対象ゾーンのレコード一覧を取得する ──
                record_sets = get_record_sets(zone_id)

                # ── ⑥ レコード一覧から TXT・MX・CNAME・A を収集する ──
                txt_records = {}
                mx_records = {}
                cname_records = {}
                a_records = {}

                for recset in record_sets:
                    rec_name = recset['Name'].rstrip('.').lower()
                    rtype = recset['Type']

                    # ドメイン配下のレコードのみを対象
                    # ただし、以下は例外:
                    # - _dmarc.{zone_name} は常に含める（フォールバック用）
                    # - Aレコードはゾーン全体から取得（MXホスト名の検証用）
                    zone_dmarc = f"_dmarc.{zone_name}"
                    is_domain_record = (rec_name == domain or rec_name.endswith('.' + domain))
                    is_zone_dmarc = (rec_name == zone_dmarc)
                    is_a_record = (rtype == 'A')
                    
                    if not (is_domain_record or is_zone_dmarc or is_a_record):
                        continue

                    values = [rr['Value'].rstrip('.') for rr in recset.get('ResourceRecords', [])]

                    if rtype == 'TXT':
                        txt_records.setdefault(rec_name, []).extend([v.strip('"') for v in values])
                    elif rtype == 'MX':
                        mx_records.setdefault(rec_name, []).extend([rr['Value'] for rr in recset.get('ResourceRecords', [])])
                    elif rtype == 'CNAME':
                        cname_records.setdefault(rec_name, []).extend(values)
                    elif rtype == 'A':
                        if 'AliasTarget' in recset:
                            a_records.setdefault(rec_name, []).append(
                                "ALIAS:" + recset['AliasTarget']['DNSName'].rstrip('.')
                            )
                        else:
                            a_records.setdefault(rec_name, []).extend(values)

                g.logger.info(f"domain={domain}, zone_name={zone_name}, type={domain_type}, TXT={len(txt_records)}, MX={len(mx_records)}, CNAME={len(cname_records)}, A={len(a_records)}")
                # デバッグ用：各レコードの内容を確認
                if txt_records:
                    g.logger.info(f"txt_records keys: {list(txt_records.keys())}")
                else:
                    g.logger.info("txt_records is empty")
                
                if mx_records:
                    g.logger.info(f"mx_records keys: {list(mx_records.keys())}")
                    g.logger.info(f"mx_records values: {mx_records}")
                
                if a_records:
                    g.logger.info(f"a_records keys: {list(a_records.keys())}")


                # ── ⑦ 各種認証チェックを実施 ──
                annotations = []
                compliant = True

                # ドメイン配下のTXT/MXレコードの有無を確認
                # サブドメイン（_dmarc.mail.hagumi-sv.com など）も含む
                has_txt = len(txt_records) > 0
                has_mx = len(mx_records) > 0

                # TXTなしの場合は個別チェック（SPF/DKIM/DMARC）をスキップ
                if not has_txt:
                    annotations.append('TXTなし')
                    compliant = False
                    
                    # MXチェックのみ実行
                    if not has_mx:
                        annotations.append('MXなし')
                    else:
                        # MXレコードがある場合のみ、Aレコード確認などの詳細チェック
                        mx_ok, mx_msg = check_mx_for_send_domain_v2(domain, mx_records, a_records)
                        if mx_ok:
                            annotations.append('MX設定済')
                        else:
                            # mx_msgを使用（'MXなし' または 'MX設定不備'）
                            annotations.append(mx_msg if mx_msg else 'MXなし')
                
                elif not has_mx:
                    # TXTあり、MXなしの場合
                    annotations.append('MXなし')
                    compliant = False
                    
                    # SPF/DKIM/DMARCチェックを実行
                    # ── ⑦-1 SPFチェック ──
                    spf_ok, spf_msg = check_spf_for_send_domain_v2(domain, txt_records)
                    if spf_ok:
                        annotations.append('SPF設定済')
                    else:
                        compliant = False
                        annotations.append(spf_msg)

                    # ── ⑦-2 DKIMチェック（トークン照合版） ──
                    dkim_ok, dkim_msg = check_dkim_for_send_domain_v3(cname_records, txt_records, dkim_tokens)
                    if dkim_ok:
                        annotations.append('DKIM設定済')
                    else:
                        compliant = False
                        annotations.append(dkim_msg)

                    # ── ⑦-3 DMARCチェック ──
                    dmarc_ok, dmarc_msg = check_dmarc_for_send_domain_v2(domain, txt_records, zone_name)
                    if dmarc_ok:
                        annotations.append('DMARC設定済')
                    else:
                        compliant = False
                        annotations.append(dmarc_msg)
                
                else:
                    # TXTあり、MXありの場合
                    # すべてのチェックを実行
                    
                    # ── ⑦-1 SPFチェック ──
                    spf_ok, spf_msg = check_spf_for_send_domain_v2(domain, txt_records)
                    if spf_ok:
                        annotations.append('SPF設定済')
                    else:
                        compliant = False
                        annotations.append(spf_msg)

                    # ── ⑦-2 DKIMチェック（トークン照合版） ──
                    dkim_ok, dkim_msg = check_dkim_for_send_domain_v3(cname_records, txt_records, dkim_tokens)
                    if dkim_ok:
                        annotations.append('DKIM設定済')
                    else:
                        compliant = False
                        annotations.append(dkim_msg)

                    # ── ⑦-3 DMARCチェック ──
                    dmarc_ok, dmarc_msg = check_dmarc_for_send_domain_v2(domain, txt_records, zone_name)
                    if dmarc_ok:
                        annotations.append('DMARC設定済')
                    else:
                        compliant = False
                        annotations.append(dmarc_msg)

                    # ── ⑦-4 MXチェック ──
                    mx_ok, mx_msg = check_mx_for_send_domain_v2(domain, mx_records, a_records)
                    if mx_ok:
                        annotations.append('MX設定済')
                    else:
                        compliant = False
                        # mx_msgを使用（'MXなし' または 'MX設定不備'）
                        annotations.append(mx_msg if mx_msg else 'MXなし')

                # ── ⑧ 評価結果を生成 ──
                compliance_state = 'COMPLIANT' if compliant else 'NON_COMPLIANT'
                annotation ='【送信ドメイン認証】' +  '; '.join(annotations)

                # ドメインタイプを示すプレフィックスを追加
                domain_label = f"{domain} ({zone_name})"
                if domain_type == 'mail_from_domain':
                    domain_label = f"[MAIL FROM] {domain} ({zone_name})"

                evaluations.append(second_build_evaluation(
                    domain_label,
                    compliance_state,
                    ordering_timestamp,
                    resource_type='AWS::Route53::RecordSet',
                    annotation=annotation
                ))

            except Exception as e:
                g.logger.error(f"Error processing {domain} in {zone_name}: {str(e)}")
                evaluations.append(second_build_evaluation(
                    f"{domain} ({zone_name})",
                    'NON_COMPLIANT',
                    ordering_timestamp,
                    resource_type='AWS::Route53::HostedZone',
                    annotation='【送信ドメイン認証】' + safe_annotation(str(e))
                ))

    # ── ⑨ 前回の評価結果で今回含まれないリソースをクリア ──
    try:
        config_rule_name = event.get('configRuleName', '')
        if config_rule_name:
            clear_evals = clear_previous_evaluations(
                AWS_CONFIG_CLIENT,
                config_rule_name,
                evaluations,
                ordering_timestamp
            )
            evaluations.extend(clear_evals)
            g.logger.info(f"Added {len(clear_evals)} clear evaluations")
    except Exception as e:
        g.logger.error(f"Error in clear_previous_evaluations: {e}")

    return evaluations


# ──────────────────────────────────────────────────────────────
# SIMP10036専用チェック関数
# ──────────────────────────────────────────────────────────────
# SPFチェック（修正版）
# ──────────────────────────────────────────────────────────────
def check_spf_for_send_domain_v2(domain, txt_records):

    # ドメイン自身のTXTレコードのみをチェック
    if domain in txt_records:
        for val in txt_records[domain]:
            val_l = val.lower() if isinstance(val, str) else str(val).lower()
            if 'v=spf1' in val_l:
                return True, None  # SPF設定済
    
    # SPFレコードが見つからない
    return False, 'SPFなし'


# ──────────────────────────────────────────────────────────────
# SIMP10036用 DKIMチェック（トークン照合版v3）
# ──────────────────────────────────────────────────────────────
def check_dkim_for_send_domain_v3(cname_records, txt_records, dkim_tokens):

    # DKIMレコードの存在フラグ
    has_dkim_like_record = False
    
    # 優先1: CNAMEレコードで SES の DKIM トークンと照合
    if dkim_tokens:
        for rec_name, values in cname_records.items():
            # レコード名に _domainkey. が含まれているか
            if '_domainkey.' not in rec_name:
                continue
            
            # DKIMレコードらしきものが存在
            has_dkim_like_record = True
            
            # レコード名の先頭部分（トークン部分）を抽出
            # 例: abcd1234._domainkey.example.com → abcd1234
            name_parts = rec_name.split('._domainkey.')
            if len(name_parts) < 2:
                continue
            
            record_token = name_parts[0].split('.')[-1]  # 最後の要素がトークン
            
            # トークンと照合
            for token in dkim_tokens:
                if record_token.lower() == token.lower():
                    # CNAMEの値もチェック（{token}.dkim.amazonses.com）
                    for val in values:
                        val_l = val.lower()
                        expected_cname = f"{token.lower()}.dkim.amazonses.com"
                        if val_l == expected_cname:
                            g.logger.info(f"DKIM token matched: {token} -> {val}")
                            return True, None  # DKIM設定済（トークン照合成功）
    
    # TXTレコードで汎用 DKIM をチェック（フォールバック）
    for rec_name, values in txt_records.items():
        # レコード名に _domainkey. が含まれているか
        if '_domainkey.' in rec_name:
            # DKIMレコードらしきものが存在
            has_dkim_like_record = True
            
            for val in values:
                val_l = val.lower() if isinstance(val, str) else str(val).lower()
                # 値に v=DKIM1 が含まれているか
                if 'v=dkim1' in val_l:
                    return True, None  # DKIM設定済（TXT）
    
    # DKIMレコードらしきものは存在したが、すべて不正
    if has_dkim_like_record:
        return False, 'DKIM設定不備'
    
    # DKIMレコードが見つからない
    return False, 'DKIMなし'


# ──────────────────────────────────────────────────────────────
# SIMP10036用 DMARCチェック
# ──────────────────────────────────────────────────────────────
def check_dmarc_for_send_domain_v2(domain, txt_records, zone_name=None):

    # ── 優先1: ドメイン自身のTXTレコードをチェック ──
    if domain in txt_records:
        txt_values = txt_records[domain]
        g.logger.info(f"[DMARC DEBUG] Found {domain}, checking for DMARC in TXT values")
        # 共通チェック関数を呼び出し（strict_policy=False: p=quarantine or p=reject）
        has_dmarc = False
        for val in txt_values:
            val_l = val.lower() if isinstance(val, str) else str(val).lower()
            # DMARCらしきレコードを検出
            if 'dmarc' in val_l or 'p=' in val_l:
                has_dmarc = True
                g.logger.info(f"[DMARC DEBUG] Found DMARC-like record in {domain}")
                # DMARCレコードが存在するので、値をチェック
                result = check_dmarc_txt_values(txt_values, strict_policy=False)
                # 結果を返す（DMARC設定済、DMARC設定不備、DMARCなし）
                return result
        # ドメイン自身にTXTレコードはあるが、DMARCレコードではない
        # → 次のステップ（_dmarc.{domain}）へ進む
    
    # ── 優先2: _dmarc.{domain} レコードをチェック ──
    dmarc_fqdn = f"_dmarc.{domain}"
    
    if dmarc_fqdn in txt_records:
        txt_values = txt_records[dmarc_fqdn]
        g.logger.info(f"[DMARC DEBUG] Found {dmarc_fqdn}, checking values")
        # 共通チェック関数を呼び出し（strict_policy=False: p=quarantine or p=reject）
        return check_dmarc_txt_values(txt_values, strict_policy=False)
    
    # ── 優先3: zone_nameが指定されていれば、_dmarc.{zone_name} をチェック（ゾーンルートのDMARC） ──
    # g.logger.info(f"[DMARC DEBUG] Checking fallback: zone_name={zone_name}, domain={domain}, domain!=zone_name={domain != zone_name}")
    
    if zone_name and domain != zone_name:
        zone_dmarc_fqdn = f"_dmarc.{zone_name}"
        
        if zone_dmarc_fqdn in txt_records:
            txt_values = txt_records[zone_dmarc_fqdn]
            g.logger.info(f"[DMARC] Using zone-level DMARC: {zone_dmarc_fqdn} for {domain}")
            # 共通チェック関数を呼び出し（strict_policy=False: p=quarantine or p=reject）
            return check_dmarc_txt_values(txt_values, strict_policy=False)
        else:
            g.logger.info(f"[DMARC DEBUG] Zone-level DMARC not found: {zone_dmarc_fqdn}")
    else:
        g.logger.info(f"[DMARC DEBUG] Fallback skipped: zone_name={zone_name}, domain==zone_name={domain == zone_name}")
    
    # DMARCレコードが見つからない
    g.logger.info(f"[DMARC DEBUG] No DMARC found for {domain}")
    return False, 'DMARCなし'



# ──────────────────────────────────────────────────────────────
# SIMP10036用 MXチェック
# ──────────────────────────────────────────────────────────────
def check_mx_for_send_domain_v2(domain, mx_records, a_records):
    
    # ドメイン自身のMXレコードのみをチェック
    if domain not in mx_records:
        return False, 'MXなし'
    
    
    # MXレコードを検証
    for mx_value in mx_records[domain]:
        parts = mx_value.split()
        
        if len(parts) < 2:
            # 形式不正
            continue
        
        try:
            priority = int(parts[0])  # 優先度
            mx_host = parts[1].rstrip('.').lower()  # ホスト名
        except ValueError:
            # 優先度が数値でない
            continue
        
        # AWS SES の文字列チェック
        if 'inbound-smtp.' in mx_host or 'feedback-smtp.' in mx_host:
            g.logger.info(f"[MX CHECK] AWS SES MX detected: {mx_host}")
            return True, None  # MX設定済
        
        # ホスト名のAレコード存在確認
        if mx_host in a_records:
            return True, None  # MX設定済（Aレコードあり）
    
    # MXレコードは存在するが、どのレコードも条件を満たさない
    # → MX設定不備
    return False, 'MX設定不備'



# +++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
# SIMP10037: 送信ドメインでない設定チェック
# +++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
def not_send_domains_check(configuration_item, rule_parameters, result_token, event):
    evaluations = []

    # イベント情報からタイムスタンプを取得(Config評価結果の順序付けに使用)
    invoking_event = json.loads(event['invokingEvent'])
    ordering_timestamp = invoking_event.get('notificationCreationTime', datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"))

    # ── ① SES で DNS 認証済みのドメイン一覧を取得する ──
    # SESドメイン認証設定があるゾーンは対象外とする
    ses_identities = get_verified_ses_domains()
    g.logger.info(f"ses_identities: {ses_identities}")

    # ── ② Route53 の全ホストゾーン一覧を取得する ──
    # SESドメイン認証設定がないゾーンのみ評価対象とする
    hosted_zones = []
    paginator = AWS_ROUTE53_CLIENT.get_paginator('list_hosted_zones')
    for page in paginator.paginate():
        hosted_zones.extend(page['HostedZones'])

    if not hosted_zones:
        # ゾーンが無ければ評価対象が存在しないため対象外で終了
        evaluations.append(second_build_evaluation(
            'AWS::::Account', 'NOT_APPLICABLE', ordering_timestamp,
            annotation='対象リソースが検出されない'
        ))
        return evaluations

    # ruleID をパラメータから取得
    ruleID = rule_parameters.get("ruleID", "SIMP10037")

    # ── ③ ②で取得した全ゾーンを順に処理する ──
    for zone in hosted_zones:
        zone_name = zone['Name'].rstrip('.').lower()
        zone_id = zone['Id']

        # SESドメイン認証設定があれば対象外
        is_ses_domain = False
        if ses_identities:
            for ses_id in ses_identities:
                ses = ses_id.lower()
                if zone_name == ses or zone_name.endswith("." + ses):
                    is_ses_domain = True
                    evaluations.append(second_build_evaluation(
                        zone_name, 'NOT_APPLICABLE', ordering_timestamp,
                        resource_type='AWS::Route53::HostedZone',
                        annotation='SESドメイン認証設定済のため対象外'
                    ))
                    break
        
        if is_ses_domain:
            continue

        try:
            # ── ④ 対象ゾーンのレコード一覧を取得する ──
            record_sets = get_record_sets(zone_id)
            
            # ── ⑤ ④で取得したレコード一覧をFQDN単位でグルーピングする ──
            grouped_records = {}
            
            for recset in record_sets:
                rec_name = recset['Name'].rstrip('.').lower()
                rtype = recset['Type']
                
                # グループ初期化
                if rec_name not in grouped_records:
                    grouped_records[rec_name] = {}
                
                # レコードタイプごとに格納
                if rtype not in grouped_records[rec_name]:
                    grouped_records[rec_name][rtype] = []
                
                grouped_records[rec_name][rtype].append(recset)
            
            # g.logger.info(f"zone_name={zone_name}, grouped_records count={len(grouped_records)}")
            
            # ── ⑥ 各グループに対してチェックを実施 ──
            for fqdn, record_types in grouped_records.items():
                
                # 特殊なレコードはスキップ(_dmarc, _domainkey, SOA, NSなど)
                if should_skip_record(fqdn, record_types):
                    continue
                
                annotations = []
                compliant = True
                
                # ── ⑥-1 TXTレコード・MXレコードの存在確認(準備) ──
                has_txt = 'TXT' in record_types
                has_mx = 'MX' in record_types
                
                # ── ⑥-2 SPFチェック ──
                spf_ok, spf_msg = check_spf_for_group(fqdn, record_types)
                
                # ── ⑥-3 DMARCチェック ──
                dmarc_ok, dmarc_msg = check_dmarc_for_group(fqdn, grouped_records, zone_name)
                
                # ── ⑥-4 物理的なレコードの有無確認 ──
                # SPFレコードの存在確認: 'SPF設定不備'の場合もレコードは存在する
                spf_exists = spf_ok or spf_msg == 'SPF設定不備'
                
                # DMARCレコードの存在確認: 'DMARC設定不備'の場合もレコードは存在する
                dmarc_exists = dmarc_ok or dmarc_msg == 'DMARC設定不備'
                
                # ── ⑥-5 評価ロジック: メール設定の意図があるかで分岐 ──
                # SPFまたはDMARCのいずれかが存在する = メール設定の意図あり
                if spf_exists or dmarc_exists:
                    # メール設定の意図あり → SPF/DMARCの個別評価を表示
                    if spf_ok:
                        annotations.append('SPF設定済')
                    else:
                        compliant = False
                        annotations.append(spf_msg)
                    
                    if dmarc_ok:
                        annotations.append('DMARC設定済')
                    else:
                        compliant = False
                        annotations.append(dmarc_msg)
                else:
                    # メール設定の意図なし → SPF/DMARC個別評価をスキップ
                    # TXTレコードの有無のみ確認
                    if not has_txt:
                        annotations.append('TXTレコードなし')
                    compliant = False
                
                # ── ⑥-6 MXレコードの確認(常に実施) ──
                # g.logger.info(f"[MX EVAL] fqdn={fqdn}, has_mx={has_mx}")
                if has_mx:
                    # MXレコードがある場合、ヌルMX（0 .）をチェック
                    mx_ok, mx_msg = check_mx_for_not_send_domain(fqdn, record_types)
                    # g.logger.info(f"[MX EVAL] check_mx_for_not_send_domain returned: mx_ok={mx_ok}, mx_msg={mx_msg}")
                    if mx_ok:
                        annotations.append('MX設定済')
                    else:
                        compliant = False
                        annotations.append(mx_msg)
                else:
                    annotations.append('MXレコードなし')
                    compliant = False
                
                # ── ⑥-7 評価結果を生成 ──
                compliance_state = 'COMPLIANT' if compliant else 'NON_COMPLIANT'
                annotation = '【否送信ドメイン設定】' +  '; '.join(annotations)
                
                # g.logger.info(f"[EVAL RESULT] fqdn={fqdn}, compliant={compliant}, annotations={annotations}")
                
                # レコードタイプの表示(メインタイプを判定)
                main_type = determine_main_type(record_types)
                
                evaluations.append(second_build_evaluation(
                    resource_id=f"{fqdn} ({main_type})",
                    compliance_state=compliance_state,
                    ordering_timestamp=ordering_timestamp,
                    resource_type='AWS::Route53::RecordSet',
                    annotation=annotation
                ))

        except Exception as e:
            g.logger.error(f"Error processing {zone_name}: {str(e)}")
            evaluations.append(second_build_evaluation(
                resource_id=zone_name,
                compliance_state='NON_COMPLIANT',
                ordering_timestamp=ordering_timestamp,
                resource_type='AWS::Route53::HostedZone',
                annotation='【否送信ドメイン設定】' +  safe_annotation(str(e))
            ))

    # ── ⑦ 前回の評価結果で今回含まれないリソースをクリア ──
    try:
        config_rule_name = event.get('configRuleName', '')
        if config_rule_name:
            clear_evals = clear_previous_evaluations(
                AWS_CONFIG_CLIENT,
                config_rule_name,
                evaluations,
                ordering_timestamp
            )
            evaluations.extend(clear_evals)
            g.logger.info(f"Added {len(clear_evals)} clear evaluations")
    except Exception as e:
        g.logger.error(f"Error in clear_previous_evaluations: {e}")

    return evaluations


# +++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
# SIMP10037専用関数
# +++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
# スキップ対象レコードの判定
# +++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
def should_skip_record(fqdn, record_types):
    """
    評価対象外のレコードを判定
    - _dmarc で始まるレコード(DMARCレコード自体)
    - _domainkey を含むレコード(DKIMレコード)
    - その他 _ で始まる特殊レコード(_acme-challenge など)
    - SOA, NS レコードのみのグループ
    """
    # DMARCレコード自体はスキップ
    if fqdn.startswith('_dmarc.'):
        return True
    
    # DKIMレコードはスキップ
    if '_domainkey' in fqdn:
        return True
    
    # その他の _ で始まる特殊レコードはスキップ
    # ただし、TXT以外のレコードタイプがある場合は評価対象とする
    if fqdn.startswith('_'):
        # TXTレコードのみの場合はスキップ
        if set(record_types.keys()) == {'TXT'}:
            return True
    
    # SOA, NS のみのグループはスキップ
    only_system_records = set(record_types.keys()).issubset({'SOA', 'NS'})
    if only_system_records:
        return True
    
    return False


# +++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
# メインタイプの判定(表示用)
# +++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
def determine_main_type(record_types):
    """
    グループ内のレコードタイプから代表タイプを決定
    優先順位: TXT > MX > A > CNAME > その他
    """
    if 'TXT' in record_types:
        return 'TXT'
    elif 'MX' in record_types:
        return 'MX'
    elif 'A' in record_types:
        return 'A'
    elif 'CNAME' in record_types:
        return 'CNAME'
    elif 'AAAA' in record_types:
        return 'AAAA'
    else:
        # その他の場合は最初のタイプを返す
        return list(record_types.keys())[0]


# +++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
# SIMP10037専用チェック関数（ラッパー）
# +++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

def check_mx_for_not_send_domain(fqdn, record_types):

    
    if 'MX' not in record_types:
        return False, 'MXレコードなし'
    
    mx_records = record_types['MX']
    
    for recset in mx_records:
        for rr in recset.get('ResourceRecords', []):
            mx_value = rr['Value'].strip()
            
            # MXレコードの形式: "優先度 ホスト名"（例: "0 ."）
            parts = mx_value.split()
            
            if len(parts) < 2:
                continue
            
            try:
                priority = int(parts[0])  # 優先度
                mx_host = parts[1].rstrip('.')  # ホスト名（末尾ドットを削除）
            except ValueError as e:
                continue
            
            # ヌルMXレコード（0 .）のチェック
            # 優先度が0で、ホスト名が空（ドットのみ）の場合
            if priority == 0 and mx_host == '':
                return True, None  # MX設定済（ヌルMX）
            else:
                g.logger.info(f"[MX CHECK] Not null MX: priority={priority}, mx_host='{mx_host}'")
    
    # ヌルMXレコードが見つからない
    g.logger.info(f"[MX CHECK] Null MX not found, returning 'MX設定不備'")
    return False, 'MX設定不備'


# +++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
# SIMP10037用グループ単位のSPFチェック
# +++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
def check_spf_for_group(fqdn, record_types):

    if 'TXT' not in record_types:
        return False, 'SPFなし'
    
    txt_records = record_types['TXT']
    txt_values = []
    for recset in txt_records:
        for rr in recset.get('ResourceRecords', []):
            txt_values.append(rr['Value'].strip('"'))
    
    # 共通チェック関数を呼び出し
    return check_spf_txt_values(txt_values)


# +++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
# SIMP10037用グループ単位のDMARCチェック
# +++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
def check_dmarc_for_group(fqdn, grouped_records, zone_name=None):
 
    # _dmarc.{fqdn} をチェック
    dmarc_fqdn = f"_dmarc.{fqdn}"
    
    if dmarc_fqdn in grouped_records and 'TXT' in grouped_records[dmarc_fqdn]:
        txt_records = grouped_records[dmarc_fqdn]['TXT']
        txt_values = []
        for recset in txt_records:
            for rr in recset.get('ResourceRecords', []):
                txt_values.append(rr['Value'].strip('"'))
        
        
        # 共通チェック関数を呼び出し（strict_policy=True: p=rejectのみ許可）
        result = check_dmarc_txt_values(txt_values, strict_policy=True)
        return result
    
    # ── フォールバック: zone_nameが指定されていれば、_dmarc.{zone_name} をチェック ──
    if zone_name and fqdn != zone_name:
        zone_dmarc_fqdn = f"_dmarc.{zone_name}"
                
        if zone_dmarc_fqdn in grouped_records and 'TXT' in grouped_records[zone_dmarc_fqdn]:
            txt_records = grouped_records[zone_dmarc_fqdn]['TXT']
            txt_values = []
            for recset in txt_records:
                for rr in recset.get('ResourceRecords', []):
                    txt_values.append(rr['Value'].strip('"'))
            
            
            # 共通チェック関数を呼び出し（strict_policy=True: p=rejectのみ許可）
            result = check_dmarc_txt_values(txt_values, strict_policy=True)
            return result
    
    # DMARCレコードが見つからない
    g.logger.info(f"[DMARC CHECK] {dmarc_fqdn} not found in grouped_records")
    return False, 'DMARCなし'