import ast
import boto3
import datetime
import json
import logging
import os
from config_common import *
import global_value as g

ASSUME_ROLE_MODE            = False
DEFAULT_RESOURCE_TYPE       = 'AWS::::Account'
LAMBDA_CODE_AVAIL_REGION    = ["us-east-1","us-east-2","us-west-2","ap-southeast-1","ap-southeast-2","ap-northeast-1","eu-central-1","eu-west-1","eu-west-2","eu-north-1"]

#7.1.2.0
#Inspector Check
def inspector_check(rule_parameters):
    if rule_parameters:
        check_defined(rule_parameters, 'rule_parameters')
    try:
        #アカウント取得
        account_Id  = boto3.client("sts").get_caller_identity() ["Account"],
        g.logger.info(account_Id)
    except Exception as e:
    # エラーを処理するコード
        g.logger.error("inspector_checkのエラー{}".format(e))
        return "NOT_APPLICABLE","NOT_APPLICABLE"
        
    # Lambdaが実行されているリージョンを取得
    region = os.environ.get("AWS_DEFAULT_REGION")
   
    try:
        #クライアント取得
        inspector2 = boto3.client("inspector2", region_name = region)
    except Exception as e:
        # エラーを処理するコード
        g.logger.error("Error reason : {}".format(e))
        return "NOT_APPLICABLE","NOT_APPLICABLE"
    
    g.logger.info("region情報[{}]" .format(region))
    targetType  = ast.literal_eval(rule_parameters.get("INSPECTOR_TYPE","[\"EC2\",\"ECR\",\"LAMBDA_CODE\"]"))
    if not region in LAMBDA_CODE_AVAIL_REGION:
        g.logger.info("LambdaCodeScan is not support in {}.".format(region))
        targetType  = ["LAMBDA" if sType=="LAMBDA_CODE" else sType for sType in targetType]
    g.logger.info("targetType({}):{}".format(type(targetType), targetType))
    
    #アカウントのinspectorの有効化チェックの結果をresponseに詰める
    response = inspector2.enable(
        accountIds =account_Id,
        resourceTypes=targetType)
            
    g.logger.info("response情報[{}]" .format(response))
    #そのレスポンス情報を使ってOK,NGを判断する
    
    check = response['accounts'][0]['status']
    g.logger.info("inspectorのstatus情報[{}]" .format(check))
    
    #responseからとったstatusがENABLEDならOK　それ以外NG
    if(check == 'ENABLED'):
        
        g.logger.info("OK")
        return 'COMPLIANT', "Inspectorが有効化されています"
        
    ec2Check = response['accounts'][0]['resourceStatus']['ec2']
    g.logger.info("ec2のstatus情報[{}]" .format(ec2Check))
    
    lambdaCheck = response['accounts'][0]['resourceStatus']['lambda']
    g.logger.info("Lambdaのstatus情報[{}]" .format(lambdaCheck))
    
    ecrCheck = response['accounts'][0]['resourceStatus']['ecr']
    g.logger.info("ecrのstatus情報[{}]" .format(ecrCheck))

    checkMsg = ""
    if(ec2Check != 'ENABLED'):
        checkMsg    += "ec2のInspectorが有効化されていません[{}]\n" .format(ec2Check)
        g.logger.info("ec2のInspectorが有効化されていません[{}]" .format(ec2Check))
    
    if(lambdaCheck != 'ENABLED'):
        checkMsg    += "lambdaのInspectorが有効化されていません[{}]\n" .format(lambdaCheck)
        g.logger.info("lambdaのInspectorが有効化されていません[{}]" .format(lambdaCheck))
        
    if(ecrCheck != 'ENABLED'):
        checkMsg    += "ecrのInspectorが有効化されていません[{}]" .format(ecrCheck)
        g.logger.info("ecrのInspectorが有効化されていません[{}]" .format(ecrCheck))    
    
    g.logger.info("NG")
    return 'NON_COMPLIANT', checkMsg
