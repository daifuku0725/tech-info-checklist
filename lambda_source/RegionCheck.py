import boto3
import json
import datetime
import logging
from config_common import *
import global_value as g

#4.1.1.1
def region_check(configuration_item, rule_parameters):
    #評価関数スタート
    g.logger.info("リージョンチェック評価スタート")
    check_defined(configuration_item, 'configuration_item')
    check_defined(configuration_item['configuration'], 'configuration_item[\'configuration\']')
    if rule_parameters:
        check_defined(rule_parameters, 'rule_parameters')
       
    #GuardingResourceCheck
    ##CloudFormation StackSet
    if (("AWS::CloudFormation::Stack" == configuration_item['resourceType']) 
        and (
            ("StackSet-GuardingS" in configuration_item['resourceName']) 
            or ("awsconfigconforms-GUARDING-" in configuration_item['resourceName'])
            or ("StackSet-GuardingRecommend" in configuration_item['resourceName'])
            or ("StackSet-GuardingInfoSec" in configuration_item['resourceName'])
        )
    ):
        #評価終わり　結果　準拠
        g.logger.info("評価結果[{}]: 統合監視基盤リソースです({})".format("準拠", configuration_item['ARN']))
        return 'COMPLIANT', "評価結果[{}]: 統合監視基盤リソースです({})".format("準拠", configuration_item['ARN'])
    ##Lambda Function
    if (("AWS::Lambda::Function" == configuration_item['resourceType']) 
        and (
            ("GUARDING-PF-" in configuration_item['resourceName'])
            or ("Guarding-PF-" in configuration_item['resourceName'])
        )
    ):
        #評価終わり　結果　準拠
        g.logger.info("評価結果[{}]: 統合監視基盤リソースです({})".format("準拠", configuration_item['ARN']))
        return 'COMPLIANT', "評価結果[{}]: 統合監視基盤リソースです({})".format("準拠", configuration_item['ARN'])
    ##Cassandra Keyspace
    if (("AWS::Cassandra::Keyspace" == configuration_item['resourceType']) and (configuration_item['resourceName'].startswith("system"))):
        #評価終わり　結果　準拠
        g.logger.info("評価結果[{}]: Keyspaces(Cassandra)システムリソースです({})".format("準拠", configuration_item['ARN']))
        return 'COMPLIANT', "評価結果[{}]: Keyspaces(Cassandra)システムリソースです({})".format("準拠", configuration_item['ARN'])

    #国内(東京大阪)リージョン
    if (configuration_item['awsRegion'] == 'ap-northeast-1')or(configuration_item['awsRegion'] == 'ap-northeast-3')or(configuration_item['awsRegion'] == 'global'):
        #評価終わり　結果　準拠
        g.logger.info("評価結果[{}]: expect={}, value={}".format("準拠", "awsRegion", configuration_item['awsRegion']))
        return 'COMPLIANT', "評価結果[{}]: expect={}, value={}".format("準拠", "awsRegion", configuration_item['awsRegion'])
        
    #東京大阪未対応かつAWSConfig対応サービスのリソースタイプ
    elif (configuration_item['resourceType'] in rule_parameters['AWSCloudFront']):
        #評価終わり　結果　準拠
        g.logger.info("AWSCloudFrontはバージニアしか指定されないため")
        g.logger.info("評価結果[{}]: リージョン={}, value={}".format("準拠", configuration_item['awsRegion'], configuration_item['resourceType']))
        return 'COMPLIANT', "評価結果[{}]: リージョン={}, value={}".format("準拠", configuration_item['awsRegion'], configuration_item['resourceType'])
        
    elif (configuration_item['resourceType'] in rule_parameters['AWSGroundStation']):
        #評価終わり　結果　準拠
        g.logger.info("AWSGroundStationは東京大阪リージョン未対応のため")
        g.logger.info("評価結果[{}]: リージョン={}, value={}".format("準拠", configuration_item['awsRegion'], configuration_item['resourceType']))
        return 'COMPLIANT', "評価結果[{}]: リージョン={}, value={}".format("準拠", configuration_item['awsRegion'], configuration_item['resourceType']) 
        
    elif (configuration_item['resourceType'] in rule_parameters['AWSHealthLake']):
        #評価終わり　結果　準拠
        g.logger.info("AWSHealthLakeは東京大阪リージョン未対応のため")
        g.logger.info("評価結果[{}]: リージョン={}, value={}".format("準拠", configuration_item['awsRegion'], configuration_item['resourceType']))
        return 'COMPLIANT', "評価結果[{}]: リージョン={}, value={}".format("準拠", configuration_item['awsRegion'], configuration_item['resourceType']) 
            
    elif (configuration_item['resourceType'] in rule_parameters['AWSIoTTwinMaker']):
        #評価終わり　結果　準拠
        g.logger.info("AWSIoTTwinMakerは東京大阪リージョン未対応のため")
        g.logger.info("評価結果[{}]: リージョン={}, value={}".format("準拠", configuration_item['awsRegion'], configuration_item['resourceType']))
        return 'COMPLIANT', "評価結果[{}]: リージョン={}, value={}".format("準拠", configuration_item['awsRegion'], configuration_item['resourceType']) 
    
    elif (configuration_item['resourceType'] in rule_parameters['AWSFraudDetector']):
        #評価終わり　結果　準拠
        g.logger.info("AWSIoTTwinMakerは東京大阪リージョン未対応のため")
        g.logger.info("評価結果[{}]: リージョン={}, value={}".format("準拠", configuration_item['awsRegion'], configuration_item['resourceType']))
        return 'COMPLIANT', "評価結果[{}]: リージョン={}, value={}".format("準拠", configuration_item['awsRegion'], configuration_item['resourceType'])  
    
    #国外でも条件付きでOKにするパターン
    #g.logger.info("FOX:[{}]{}".format(configuration_item["resourceType"],configuration_item))
    #AWS WAFでCloudFrontを使用している場合は準拠とする
    if ('AWS::WAF' in (configuration_item['resourceType'])):
        if ('global' in configuration_item['resourceId']):
            g.logger.info("cloudFront用のWAFのため準拠")
            return 'COMPLIANT', "評価結果[{}]: リージョン={}, value={}".format("準拠(cloudFront用のため)", configuration_item['awsRegion'], configuration_item['resourceType'])
        else:
            g.logger.info("cloudFront用ではないWAFのため非準拠")
            return 'NON_COMPLIANT', "評価結果[{}]: リージョン={}, value={}".format("非準拠", configuration_item['awsRegion'], configuration_item['resourceType'])
    
    #AWS Certificate ManagerがCloudFront用の場合は準拠とする
    if ("AWS::ACM::Certificate" == configuration_item['resourceType']):
        #g.logger.info("Configuration[inUseBy]: {}".format(configuration_item.get("configuration",{}).get("inUseBy",[])))
        if ("cloudfront" in ",".join(configuration_item.get("configuration",{}).get("inUseBy",[]))):
            g.logger.info("cloudfront用のACMのため準拠")
            return 'COMPLIANT', "評価結果[{}]: リージョン={}, value={},{}".format("準拠(cloudFront用のため)", configuration_item['awsRegion'], configuration_item['resourceType'], configuration_item.get("configuration",{}).get("inUseBy",[]))
        else:
            g.logger.info("cloudfront用ではないACMのため非準拠")
            return 'NON_COMPLIANT', "評価結果[{}]: リージョン={}, value={}".format("非準拠", configuration_item['awsRegion'], configuration_item['resourceType'])

    #AWS KMSでAWSマネージドキーの場合は準拠とする
    if ("AWS::KMS::Key" == configuration_item['resourceType']):
        g.logger.info("KMS Type: {} Managed".format(configuration_item.get("configuration", {}).get("keyManager")))
        if("AWS" == configuration_item.get("configuration", {}).get("keyManager")):
            g.logger.info("AWSマネージドキーのため準拠")
            return 'COMPLIANT', "評価結果[{}]: リージョン={}, value={}".format("準拠(AWS Managedのため)", configuration_item['awsRegion'], configuration_item['resourceType'])
        else:
            g.logger.info("AWSマネージドキーではないため非準拠")
            return 'NON_COMPLIANT', "評価結果[{}]: リージョン={}, value={}".format("非準拠", configuration_item['awsRegion'], configuration_item['resourceType'])
   
    #どれにも当てはまらないものは非準拠とする        
    g.logger.info("評価結果[{}]: expect={}, value={}".format("非準拠", "awsRegion", configuration_item['awsRegion'])) 
    logging.warning('リージョンを東京か大阪に変更してください')
    return 'NON_COMPLIANT', "評価結果[{}]: リージョン={}, value={}".format("非準拠", configuration_item['awsRegion'], configuration_item['resourceType'])

