import boto3
from botocore.config import Config
import json
import logging
import os
import re
import sys

from stub import *

import global_value as g
from config_common import *
from RegionCheck import region_check
from InspectorCheck import *
from AcmCheck import *
from WAFCheck import *
from GuardDutyCheck import *
from IamCheck import *
from LoggingCheck import *
from PortCheck import *
from TLSAlgorithmCheck import *
from MultiAzCheck import *
from SecurityHubCheck import *
from AutoScalingCheck import *
from BackupCheck import *
from SheildADCheck import *
from RecordsCheck import *

# boto3.client config
config = Config(
    retries = {
        "max_attempts": 10,
        "mode": "standard"
    }
)

# s.set_logger --------------------------------------------------------------------------------------------------------
def set_logger(name=None):
    global logger
    stdout_handler = logging.StreamHandler(stream=sys.stdout)
    stdout_handler.setLevel(logging.DEBUG)
    stdout_handler.addFilter(lambda record: record.levelno <= logging.INFO)
    stderr_handler = logging.StreamHandler(stream=sys.stderr)
    stderr_handler.setLevel(logging.WARNING)
    g.logger = logging.getLogger(name)
    g.logger.setLevel(logging.DEBUG)
    g.logger.addHandler(stdout_handler)
    g.logger.addHandler(stderr_handler)

#set_logger()
g.logger = logging.getLogger()
g.logger.setLevel(logging.INFO)
logger = g.logger
# e.set_logger --------------------------------------------------------------------------------------------------------

def lambda_handler(event, context):
    global AWS_CONFIG_CLIENT #2025/07/28 追加
    g.logger.info("s.lambda_handler(Main Function)")
    compliance_value    = "NOT_APPLICABLE"
    annotation          = "Delete or Not Support Type. NOT_APPLICABLE Response."

    check_defined(event, "event")
    g.event             = event
    invoking_event      = json.loads(event['invokingEvent'])
    rule_parameters     = {}

    if 'ruleParameters' in event:
        rule_parameters = json.loads(event["ruleParameters"])

    #イベントとルールパラメータの出力    
    g.logger.info("invoking_event: {}".format(invoking_event))
    g.logger.info("rule_parameters: {}".format(rule_parameters))
    ruleID  = rule_parameters.get("ruleID")
    if not ruleID:
        g.logger.error("ルールIDがパラメータ定義されていません。")
    else:
        #g.logger.info(ruleID)
        pass
    
    configuration_item = get_configuration_item(invoking_event)
    g.logger.info("configuration_item: {}".format(configuration_item))


    # 2025/07/23 追加修正     
    AWS_CONFIG_CLIENT = get_client('config', event)
    resource_id = event.get('resourceId') or event.get('resourceName')

    if 'invokingEvent' in event:
        invoking_event = json.loads(event['invokingEvent'])
        # g.logger.info("invoking_event01: {}".format(invoking_event))
    else:
        if invoking_event.get('configurationItem', {}).get('resourceId') is None:
        # 代替値セット、またはログ警告
            resource_id = event.get('resourceId','resourceName')
            invoking_event['configurationItem']['resourceId'] = resource_id
            
            invoking_event = build_invoking_event(event, resource_id, resource_type=DEFAULT_RESOURCE_TYPE)
            g.logger.info("resource_id: {}".format(resource_id))
    

    message_type = invoking_event.get('messageType')
    g.logger.info(f"message_type: {message_type}") 

    if 'ruleParameters' in event:
        rule_parameters = json.loads(event['ruleParameters'])
   
    #リソースが削除された等チェック対象外になっていないかの確認。Debug時はif Trueで通す。
    if is_applicable(configuration_item, event):
    #if True:
        #Configクライアントを作成してルールIDで分岐、メイン処理を行う
        if( "SIMP10001" == ruleID or "4_1_1_1" == ruleID ):
            g.logger.info("SIMP10001 クラウドサービス等の利用は法的リスクを回避するため、原則、データ（バックアップデータを含む）が保管されるサーバを日本国内に所在するサーバに限定し、日本国内からしかアクセスできない態様で管理させること。")
            compliance_value, annotation    = region_check(configuration_item, rule_parameters)
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10002" == ruleID or "7_1_2_0" == ruleID ):
            g.logger.info("SIMP10002 ソフトウェア脆弱性に関する情報収集を行い、リスクを評価し記録を残すこと。")
            compliance_value, annotation    = inspector_check(rule_parameters)
            invoking_event                  = build_invoking_event(event, event["accountId"])
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10003" == ruleID or "7_3_7_1" == ruleID ):
            g.logger.info("SIMP10003 Webサーバの真正性をサービス利用者に明示するため、電子証明書を取得すること。社外に公開するWebサーバで個人情報を入力させるサイトを構築する場合等、Webサーバの真正性をサービス利用者に明示する必要がある場合は、電子証明書を取得する。")
            compliance_value, annotation    = acm_attach_check(configuration_item, rule_parameters)
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10004" == ruleID or "7_3_7_4" == ruleID ):
            g.logger.info("SIMP10004 Webサーバの真正性をサービス利用者に明示するため、電子証明書を取得すること。サーバ証明書の有効期限を管理簿によって把握するなどし、失効前に更新すること。 ")
            compliance_value, annotation    = acm_expire_check()
            invoking_event                  = build_invoking_event(event, event["accountId"])
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10005" == ruleID or "8_2_2_0" == ruleID ):
            g.logger.info("SIMP10005 ネットワークセグメント間で通信を行う場合はアクセス制御を行うこと。")
            compliance_value, annotation    = parameter_response_cron("", rule_parameters)
            invoking_event                  = build_invoking_event(event, event["accountId"])
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10006" == ruleID or "8_4_1_0" == ruleID ):
            g.logger.info("SIMP10006 ネットワークの境界にはファイアウォールを導入すること。")
            compliance_value, annotation        = waf_check(configuration_item, rule_parameters)
            ComplianceResourceId,resource_type  = replace_ComplianceResourceId(configuration_item)
            g.logger.info("Convert ResourceID and ResourcType\nResourceID: {} -> {}\nResourceType: {} -> {}".format(invoking_event['configurationItem']['resourceId'], ComplianceResourceId, invoking_event['configurationItem']['resourceType'], resource_type))
            invoking_event['configurationItem']['resourceType'] = resource_type
            invoking_event['configurationItem']['resourceId']   = ComplianceResourceId
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10007" == ruleID or "8_5_1_0" == ruleID ):
            g.logger.info("SIMP10007 インターネットと直接接続する場合は、DMZネットワークセグメントの境界にIDS/IPS又はWAFを導入すること。又は、公開サーバ及び同一セグメントに設置する関連サーバに対して、ホスト型IDS/IPS又はWAFを導入すること。")
            compliance_value, annotation    = guardduty_check()
            invoking_event                  = build_invoking_event(event, event["accountId"])
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10008" == ruleID or "8_5_2_0" == ruleID ):
            g.logger.info("SIMP10008 侵入された、又は侵入された可能性を示すイベント・アラートはアラーム監視すること。")
            compliance_value, annotation    = securityhub_check(event["accountId"], rule_parameters)
            invoking_event                  = build_invoking_event(event, event["accountId"])
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10009" == ruleID or "8_5_3_0" == ruleID ):
            g.logger.info("SIMP10009 監視の効率化や攻撃の予兆を検知するため、検知したイベントを収集し、定期的に検知ログを分析すること。")
            compliance_value, annotation    = securityhub_check(event["accountId"], rule_parameters)
            invoking_event                  = build_invoking_event(event, event["accountId"])
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10010" == ruleID or "8_7_2_1" == ruleID ):
            g.logger.info("SIMP10010 なりすましによる不正アクセスについて対策を講ずること。ユーザ認証は以下の方法又はこれと同等以上の強度を持つ認証方式を用いる。\nRADIUS等の認証サーバによるユーザ認証／ワンタイムパスワード認証／固定パスワード認証＋場所又はモバイル端末特定手段")
            if message_type == 'ScheduledNotification':# 2025/07/23 追加修正
                full_rule_name = find_full_config_rule_name(AWS_CONFIG_CLIENT, ruleID) # 2025/10/10追加 フルルール名を取得して短縮名で突合
                if not full_rule_name:
                    g.logger.error(f"対応するConfigルール名が見つかりません: {ruleID}")
                    # 必要に応じて処理を中断、またはデフォルト値で継続
                else:
                    # 2025/10/10 追加 実処理関数をフルルール名で呼ぶ　削除ユーザを処理する関数を呼ぶ 
                    report_deleted_users(AWS_CONFIG_CLIENT, event, full_rule_name)
                result_token = event.get('resultToken', None)
                # 定期実行の場合、全IAMユーザーをチェック
                evaluations = iam_mfa_check(AWS_CONFIG_CLIENT)
                # バッチで評価結果を送信
                response = batch_put_evaluations(AWS_CONFIG_CLIENT, evaluations, event['resultToken'])      
                return response
        elif( "SIMP10011" == ruleID or "8_7_4_0" == ruleID ):
            g.logger.info("SIMP10011 ログを収集し不正アクセスの有無を監視すること。")
            compliance_value, annotation    = logging_check_cloudwatch(configuration_item, rule_parameters)
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10012" == ruleID or "8_7_5_0" == ruleID ):
            g.logger.info("SIMP10012 リモート接続元の接続制限をすること。")
            compliance_value, annotation    = sg_port_check(configuration_item, rule_parameters)
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10013" == ruleID or "9_3_1_0" == ruleID ):
            g.logger.info("SIMP10013 セキュリティ保護を目的として暗号を使用する場合は、安全性の高い暗号アルゴリズムを使用すること。")
            compliance_value, annotation = tls_algorithm_check(configuration_item, rule_parameters)
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10014" == ruleID or "9_5_1_0" == ruleID ):
            g.logger.info("SIMP10014 振る舞い検知機能を導入すること。")
            compliance_value, annotation    = guardduty_check()
            invoking_event                  = build_invoking_event(event, event["accountId"])
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10015" == ruleID or "9_5_2_0" == ruleID ):
            g.logger.info("SIMP10015 検知したイベントの監視を行うこと。")
            compliance_value, annotation    = guardduty_check()
            invoking_event                  = build_invoking_event(event, event["accountId"])
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10016" == ruleID or "9_7_4_2" == ruleID ):
            g.logger.info("SIMP10016 パスワードポリシーなのでマネージドルールで作る項目。")
            compliance_value, annotation = parameter_response(configuration_item, rule_parameters)
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10017" == ruleID or "9_7_4_7" == ruleID ):
            g.logger.info("SIMP10017 ログイン失敗を繰り返した場合にロックアウトするルール。将来検討")
            compliance_value, annotation    = parameter_response_cron("", rule_parameters)
            invoking_event                  = build_invoking_event(event, event["accountId"])
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10018" == ruleID or "9_7_5_01" == ruleID ):
            g.logger.info("SIMP10018 所有物認証や生体認証を使用する場合は、本人であることを識別した後に、認証すること。(Root)")
            compliance_value, annotation    = root_mfa_check()
            invoking_event                  = build_invoking_event(event, event["accountId"])
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10019" == ruleID or "9_7_5_02" == ruleID ):
            g.logger.info("SIMP10019 所有物認証や生体認証を使用する場合は、本人であることを識別した後に、認証すること。(IAM User)")
            if message_type == 'ScheduledNotification':# 2025/07/23 追加修正
                full_rule_name = find_full_config_rule_name(AWS_CONFIG_CLIENT, ruleID) # 2025/10/10追加 フルルール名を取得して短縮名で突合
                if not full_rule_name:
                    g.logger.error(f"対応するConfigルール名が見つかりません: {ruleID}")
                    # 必要に応じて処理を中断、またはデフォルト値で継続
                else:
                    # 2025/10/10 追加 実処理関数をフルルール名で呼ぶ　削除ユーザを処理する関数を呼ぶ 
                    report_deleted_users(AWS_CONFIG_CLIENT, event, full_rule_name)
                result_token = event.get('resultToken', None)
                # 定期実行の場合、全IAMユーザーをチェック
                evaluations = iam_mfa_check(AWS_CONFIG_CLIENT)
                # バッチで評価結果を送信
                response = batch_put_evaluations(AWS_CONFIG_CLIENT, evaluations, event['resultToken'])      
                return response
        elif( "SIMP10020" == ruleID or "9_7_7_0" == ruleID ):
            g.logger.info("SIMP10020 認証情報を探る行動を監視すること。")
            compliance_value, annotation    = parameter_response(configuration_item, rule_parameters)
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10021" == ruleID or "9_9_1_0" == ruleID ):
            g.logger.info("SIMP10021 不正ログインの検知と監視を行うこと。")
            compliance_value, annotation    = securityhub_check(event["accountId"], rule_parameters)
            invoking_event                  = build_invoking_event(event, event["accountId"])
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10022" == ruleID or "9_9_2_0" == ruleID ):
            g.logger.info("SIMP10022 不正ログインに対するリスク低減のため、パスワードポリシーを強化すること。")
            compliance_value, annotation = parameter_response(configuration_item, rule_parameters)
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10023" == ruleID or "9_9_3_0" == ruleID ):
            g.logger.info("SIMP10023 不正ログインを防止するため、アカウントロックを導入すること。")
            compliance_value, annotation    = parameter_response_cron("", rule_parameters)
            invoking_event                  = build_invoking_event(event, event["accountId"])
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10024" == ruleID or "9_9_4_0" == ruleID ):
            g.logger.info("SIMP10024 不正ログインを防止するため、追加の認証機能を導入すること。")
            if message_type == 'ScheduledNotification':# 2025/07/23 追加修正
                full_rule_name = find_full_config_rule_name(AWS_CONFIG_CLIENT, ruleID) # 2025/10/10追加 フルルール名を取得して短縮名で突合
                if not full_rule_name:
                    g.logger.error(f"対応するConfigルール名が見つかりません: {ruleID}")
                    # 必要に応じて処理を中断、またはデフォルト値で継続
                else:
                    # 2025/10/10 追加 実処理関数をフルルール名で呼ぶ　削除ユーザを処理する関数を呼ぶ 
                    report_deleted_users(AWS_CONFIG_CLIENT, event, full_rule_name)
                result_token = event.get('resultToken', None)
                # 定期実行の場合、全IAMユーザーをチェック
                evaluations = iam_mfa_check(AWS_CONFIG_CLIENT)
                # バッチで評価結果を送信
                response = batch_put_evaluations(AWS_CONFIG_CLIENT, evaluations, event['resultToken'])      
                return response
        elif( "SIMP10025" == ruleID or "9_9_5_0" == ruleID ):
            g.logger.info("SIMP10025 不正ログイン後の影響調査が可能なアクセス履歴を取得、保存すること。")
            compliance_value, annotation = parameter_response(configuration_item, rule_parameters)
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10026" == ruleID or "9_11_1_0" == ruleID ):
            g.logger.info("SIMP10026 目的に応じたログを収集すること。")
            compliance_value, annotation    = logging_check_cloudwatch(configuration_item, rule_parameters)
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10027" == ruleID or "9_11_2_0" == ruleID ):
            g.logger.info("SIMP10027 顧客情報管理システムに対するアクセスログは不正行為を調査できる項目を取得。")
            compliance_value, annotation    = logging_check_cloudwatch(configuration_item, rule_parameters)
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10028" == ruleID or "9_11_4_0" == ruleID ):
            g.logger.info("SIMP10028 ログの保管では、改ざんや不正アクセス、消失から保護すること。")
            compliance_value, annotation    = trail_lifecycle_check(configuration_item, rule_parameters)
            invoking_event                  = build_invoking_event(event, event["accountId"])
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10029" == ruleID or "11_1_1_0" == ruleID ):
            g.logger.info("SIMP10029 情報システム及びネットワークの設備は、それらに求められるサービス性に応じて、可用性を確保できる冗長構成にすること。")
            compliance_value, annotation = multi_az_check(configuration_item, rule_parameters)
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10030" == ruleID or "11_1_2_0" == ruleID ):
            g.logger.info("SIMP10030 Webサーバに対する大量アクセスへの対策を講ずること。")
            compliance_value, annotation    = autoscaling_check(configuration_item, rule_parameters)
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10031" == ruleID or "11_2_1_0" == ruleID ):
            #バックアップが設定されているかチェック。対象リソースのリストアップをする。
            g.logger.info("SIMP10031 社内構築システムに求められる可用性や完全性の水準に応じたバックアップを行うこと。")
            if message_type == 'ScheduledNotification':# 2025/07/23 追加修正
                evaluations = backup_check_schedule(configuration_item, rule_parameters)
                # 複数の評価結果のリストをput_evaluationsに送る
                response = batch_put_evaluations(AWS_CONFIG_CLIENT, evaluations, event['resultToken'])
                g.logger.info(f"PutEvaluations response: {response}")
                return response
            else:
                compliance_value, annotation = backup_check(configuration_item, rule_parameters)
                g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10032" == ruleID ):
            g.logger.info("SIMP10032 金銭情報等の重要情報を保持しているシステムにおいて重大な脆弱性への即時の暫定対処（遮断、検知等)を可能とするため、WAF、又は同等の機能を導入すること。")
            compliance_value    = "NOT_APPLICABLE"
            annotation          = "NOT_APPLICABLE"
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10033" == ruleID ):
            g.logger.info("SIMP10033 IDS/IPS/WAFの検知/遮断機能を維持すること。")
            compliance_value    = "NOT_APPLICABLE"
            annotation          = "NOT_APPLICABLE"
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        elif( "SIMP10034" == ruleID ):
            g.logger.info("SIMP10034 サーバ等へのリモート操作を行う場合は、平文の通信プロトコルを利用せず、通信を暗号化する。")
            compliance_value    = "NOT_APPLICABLE"
            annotation          = "NOT_APPLICABLE"
            g.logger.info("[{}]{}".format(compliance_value, annotation))
        # 2026/02/12 追加
        elif( "SIMP10036" == ruleID ):
            result_token = event.get('resultToken', None)
            g.logger.info("SIMP10036 MXレコードには、Aレコードにて設定したホストを記述し、CNAMEを記述しないこと。送信ドメイン認証SPF,DKIM,DMARCを実装し、DMARCポリシーはNone以外を設定すること。")
            evaluations = send_domains_check(configuration_item, rule_parameters, result_token, event)
            response = batch_put_evaluations(AWS_CONFIG_CLIENT, evaluations, event['resultToken'])      
            return response  
        elif( "SIMP10037" == ruleID ):
            result_token = event.get('resultToken', None)
            g.logger.info("SIMP10037 メールを取り扱わない場合はNull MXレコードを設定すること。送信ドメイン認証SPF,DMARCはrejectを設定すること。")
            evaluations = not_send_domains_check(configuration_item, rule_parameters, result_token, event)
            response = batch_put_evaluations(AWS_CONFIG_CLIENT, evaluations, event['resultToken'])      
            return response            
        elif( "SIMP10038" == ruleID ):
            result_token = event.get('resultToken', None)
            g.logger.info("SIMP10038 DoS攻撃およびDDoS攻撃に対抗するための対策を実施すること。")
            evaluations = shiedldadvanced_check(configuration_item, rule_parameters, result_token)
            response = batch_put_evaluations(AWS_CONFIG_CLIENT, evaluations, result_token)
            g.logger.info(f"PutEvaluations response: {response}")
            return response
        # 2026/02/12 追加END
        else:
            g.logger.error("{} 定義されていないルールIDが指定されました。".format(ruleID))

    else: #チェック対象外状態の場合
        g.logger.info("チェック対象外: [{}]{}".format(configuration_item.get("resourceType", "Unknown"), configuration_item.get("resourceName", "Unknown")))
    #return "OK"

    response = reportConfig(event, invoking_event, compliance_value, annotation)

    g.logger.info("e.lambda_handler(Main Function)")
    return "NG" if not response else response
