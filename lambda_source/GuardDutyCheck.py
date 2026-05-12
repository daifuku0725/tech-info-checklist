import boto3
import datetime
import json
import logging
import os
from config_common import *
import global_value as g

ASSUME_ROLE_MODE = False
DEFAULT_RESOURCE_TYPE = 'AWS::::Account'

#8.5.1.0
def guardduty_check():
    # Lambdaが実行されているリージョンを取得
    region = os.environ.get("AWS_DEFAULT_REGION")
    
    try:
        # GuardDutyのクライアントオブジェクトを作成
        client = boto3.client('guardduty', region_name=region)
    except Exception as e:
    # エラーを処理するコード
        g.logger.error("guardduty_checkのエラー{}".format(e))
        return "NOT_APPLICABLE","NOT_APPLICABLE"
    
    # list_detectorsメソッドを呼び出して、ディテクターのIDのリストを取得
    response = client.list_detectors()
    
    nonId =  response['DetectorIds']
    g.logger.info(nonId)
    if len(nonId) == 0:
        return 'NON_COMPLIANT', "GuardDutyが設定されていません"
    
    g.logger.info(response)
    detector_ids = response['DetectorIds'][0]
    g.logger.info(detector_ids)
    
    # detectorの状態を取得
    detector_status = client.get_detector(DetectorId=detector_ids)['Status']
    g.logger.info(detector_status)
    
    if detector_status == 'ENABLED':
        g.logger.info('OK')
        return 'COMPLIANT', "GuardDutyが有効です"
        
    return 'NON_COMPLIANT', "GuardDutyが有効化されていません"
   