import boto3
import datetime
import json
import logging
import os
from config_common import *
import global_value as g

AWS_IAM_CLIENT = get_client("iam", None)

def evaluate_iam_mfa_check(iam_client, user_name):
    """
    ユーザーにMFAデバイスが登録されているか判定
    """
    try:
        response = iam_client.list_mfa_devices(UserName=user_name)
        mfa_devices = response.get('MFADevices', [])
        return len(mfa_devices) > 0
    except Exception as e:
        g.logger.error(f"list_mfa_devices エラー: {e}")
        return False
    
def iam_mfa_check(config_client):
    """
    定期実行用: 全IAMユーザーを評価し、評価結果を返す(リスト形式)
    """
    iam_client = boto3.client('iam')
    evaluations = []

    paginator = iam_client.get_paginator('list_users')
    for page in paginator.paginate():
        users = page.get('Users', [])
        for user in users:
            user_name = user['UserName']
            arn = user['Arn']
            user_id = user['UserId']
            try:
                #コンソールアクセスできるかチェック 2025/08/15 追加
                iam_client.get_login_profile(UserName=user_name)
                # 各ユーザーの評価結果算出
                mfa_enabled = evaluate_iam_mfa_check(iam_client, user_name)
                compliance_type = 'COMPLIANT' if mfa_enabled else 'NON_COMPLIANT'
                annotation_text = f'{user_name} : MFA device {"is" if mfa_enabled else "is not"} enabled.({user_id})'
            except iam_client.exceptions.NoSuchEntityException:
                #コンソールアクセスできないユーザーはMFAチェック不要 2025/08/15 追加
                g.logger.info(f'[{user_name}]コンソールアクセス権限無し: {user}')
                compliance_type = 'COMPLIANT'
                annotation_text = f'コンソールアクセス権限無し(CLI用/無効化状態)ユーザーのため準拠判定しています {user_name}'
            except Exception as e:
                g.logger.error(f"MFAチェック エラー: {e}")
                continue
            evaluationId = {# 2025/08/15 変更
                'ComplianceResourceType': 'AWS::IAM::User',
                'ComplianceResourceId': user_name,
                'ComplianceType': compliance_type,
                'Annotation': annotation_text, # 2025/08/15 追加
                'OrderingTimestamp': user['CreateDate'] if 'CreateDate' in user else datetime.datetime.utcnow()
            }
            evaluations.append(evaluationId)
    
    g.logger.info("e.iam_mfa_check")
    return evaluations


#9.7.5.02
def root_mfa_check():
    g.logger.info("s.root_mfa_check")
    compliance_value    = "NOT_APPLICABLE"
    annotation          = "NOT_APPLICABLE"
    try:
        res = AWS_IAM_CLIENT.get_account_summary()
    except Exception as e:
        g.logger.info("Error: {}".format(e))
    else:
        MFAStatus   = res.get("SummaryMap", {}).get("AccountMFAEnabled")
        #RootアカウントでMFAが有効
        if( 1 == MFAStatus ):
            compliance_value    = "COMPLIANT"
            annotation          = "[Root]mfa is set"
            
        #RootアカウントでMFAが無効
        else:
            compliance_value    = "NON_COMPLIANT"
            annotation          = "[Root]mfa is not set"
            
    g.logger.info("e.root_mfa_check")
    return compliance_value, annotation
