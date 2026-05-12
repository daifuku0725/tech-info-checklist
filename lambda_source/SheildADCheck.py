import json
import boto3
from botocore.config import Config
import logging
import os
import re
import sys
import global_value as g
import datetime
from config_common import *

AWS_SHIELD_CLIENT = get_client('shield', None)
AWS_AWS_STS_CLIENT = get_client('sts', None)

import json
import boto3
from botocore.config import Config
import logging
import os
import re
import sys
import global_value as g
import datetime
from config_common import *

AWS_SHIELD_CLIENT = get_client('shield', None)
AWS_AWS_STS_CLIENT = get_client('sts', None)

def shiedldadvanced_check(configuration_item, rule_parameters, result_token):    
    account_id = AWS_AWS_STS_CLIENT.get_caller_identity()['Account']

    # Shield Protectionの一覧を取得
    protections = []
    try:
        paginator = AWS_SHIELD_CLIENT.get_paginator('list_protections')
        for page in paginator.paginate():
            protections.extend(page.get('Protections', []))
        if protections:
            compliance_type = 'COMPLIANT'
            annotation = f"{len(protections)}個のShieldAdvanced有効化リソースが見つかりました。"
        if not protections:
            compliance_type = 'NON_COMPLIANT'
            annotation = "ShieldAdvancedが有効化されていません"
    except Exception as e:
        error_code = e.response['Error']['Code']
        if error_code == 'ResourceNotFoundException':
            # サブスクリプションが存在しない場合は非準拠にする
            compliance_type = 'NON_COMPLIANT'
            annotation = "Shield Advancedのサブスクリプションが存在しません。"
        else:
            # それ以外の例外は再スローまたはログに記録して処理を終了
            raise

    evaluation = {
        'ComplianceResourceType': 'AWS::Shield::Protection',
        'ComplianceResourceId': account_id,
        'ComplianceType': compliance_type,
        'Annotation': annotation,
        'OrderingTimestamp': datetime.datetime.utcnow()
    }

    return [evaluation]