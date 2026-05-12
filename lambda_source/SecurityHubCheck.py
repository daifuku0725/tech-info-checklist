import boto3
import datetime
import json
import logging
import os
from config_common import *
import global_value as g

ASSUME_ROLE_MODE = False

def securityhub_check(eventAccountID, rule_parameters):
    g.logger.info("s.securityhub_check:{}".format(eventAccountID))
    if(eventAccountID == rule_parameters['AuthorizerAccountID']):
        g.logger.info("統合監視基盤マスターアカウント")
        g.logger.info("e.securityhub_check:{}".format(eventAccountID))
        return 'COMPLIANT', "統合監視基盤マスターアカウントです"

    try:
        # セキュリティハブのクライアントを作成
        securityhub = boto3.client('securityhub')
        response = securityhub.get_administrator_account()
        g.logger.info(response)
    except Exception as e:
        g.logger.error("Error reason : {}".format(e))
        g.logger.info("e.securityhub_check:{}".format(eventAccountID))
        return "NOT_APPLICABLE","NOT_APPLICABLE"

    if ('Administrator' not in response):
        g.logger.info("NG")
        g.logger.info("e.securityhub_check:{}".format(eventAccountID))
        return 'NON_COMPLIANT', "統合監視基盤が導入されていません。"

    id = response['Administrator']['AccountId']
    g.logger.info(id)
    status = response['Administrator']['MemberStatus'] 

    if(id == rule_parameters['AuthorizerAccountID']) and (status == 'Enabled'):
        g.logger.info("ok")
        g.logger.info("e.securityhub_check:{}".format(eventAccountID))
        return 'COMPLIANT', "統合監視基盤が導入されています"

    logger.info("NG")
    g.logger.info("e.securityhub_check:{}".format(eventAccountID))
    return 'NON_COMPLIANT', "統合監視基盤が導入されていません。"

