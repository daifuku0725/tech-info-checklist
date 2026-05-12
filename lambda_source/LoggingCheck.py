import boto3
from botocore.exceptions import ClientError
import datetime
import json
import logging
import os
import re
from config_common import *
import global_value as g

AWS_WAF_CLIENT      = get_client("wafv2", None)
AWS_ECS_CLIENT      = get_client("ecs", None)
AWS_SNS_CLIENT      = get_client("sns", None)
AWS_S3_CLIENT       = get_client("s3", None)
AWS_LOGS_CLIENT     = get_client("logs", None)
AWS_TRAIL_CLIENT    = get_client("cloudtrail", None)
RETENTION_PERIOD    = 731

#8.7.4.0 CloudWatchLogsのみターゲットとする
def logging_check_cloudwatch(configuration_item, rule_parameters):
    g.logger.info("s.logging_check_cloudwatch")
    check_defined(configuration_item, 'configuration_item')
    check_defined(configuration_item['configuration'], 'configuration_item[\'configuration\']')
    if rule_parameters:
        check_defined(rule_parameters, 'rule_parameters')
    g.logger.info("resourceType: {}".format(configuration_item['resourceType']))
    #check ResourceType
    if configuration_item["resourceType"] == "AWS::ApiGateway::Stage":
        # ApiGateway Stage Check
        for stage in configuration_item['configuration']['methodSettings']:
            if 'loggingLevel' in configuration_item['configuration']['methodSettings'][stage]:
                if configuration_item['configuration']['methodSettings'][stage]['loggingLevel'] == 'OFF':
                    return 'NON_COMPLIANT','Not setting Logging Level'
        else:
            return 'COMPLIANT','Logging enabled'
    elif configuration_item["resourceType"] == "AWS::ElasticBeanstalk::Environment":
        #if configuration_item['configuration']['optionSettings']['aws:elasticbeanstalk:cloudwatch:logs']['StreamLogs']['value'] == 'true':
        if( configuration_item.get("configuration",{}).get("optionSettings",{}).get("aws:elasticbeanstalk:cloudwatch:logs",{}).get("StreamLogs",{}).get("value") == 'true'
          or configuration_item.get("configuration",{}).get("optionSettings",{}).get("aws:elasticbeanstalk:cloudwatch:logs",{}).get("StreamLogs",{}).get("value") == True ):
            return 'COMPLIANT','Logging enabled'
        else:
            return 'NON_COMPLIANT','DO not sets Logging'
    elif configuration_item["resourceType"] == "AWS::AppSync::GraphQLApi":
        #if "LogConfig" in configuration_item['configuration']:
        if configuration_item.get("configuration",{}).get("LogConfig"):
            return 'COMPLIANT','Logging enabled'
        else:
            return 'NON_COMPLIANT','DO not sets Logging'
    elif configuration_item["resourceType"] == "AWS::DataSync::Task":
        #if configuration_item['configuration']['Options']['LogLevel'] != 'OFF':
        if( configuration_item.get("configuration",{}).get("Options",{}).get("LogLevel") 
          and configuration_item.get("configuration",{}).get("Options",{}).get("LogLevel") != 'OFF'):
            return 'COMPLIANT','Logging enabled'
        else:
            return 'NON_COMPLIANT','DO not sets Logging'
    elif configuration_item["resourceType"] == "AWS::CloudTrail::Trail":
        #if configuration_item['configuration']['cloudWatchLogsLogGroupArn']:
        if configuration_item.get("configuration",{}).get("cloudWatchLogsLogGroupArn"):
            return 'COMPLIANT','Logging enabled'
        else:
            return 'NON_COMPLIANT','DO not sets Logging'
    elif configuration_item["resourceType"] == 'AWS::RDS::DBCluster':
        #if configuration_item['configuration']['enabledCloudwatchLogsExports']:
        if configuration_item.get("configuration",{}).get("enabledCloudwatchLogsExports"):
            return 'COMPLIANT','Logging enabled'
        else:
            return 'NON_COMPLIANT','DO not sets Logging'
    elif configuration_item["resourceType"] == 'AWS::OpenSearch::Domain':
        #if configuration_item['configuration']['LogPublishingOptions']:
        if configuration_item.get("configuration",{}).get("LogPublishingOptions"):
            return 'COMPLIANT','Logging enabled'
        else:
            return 'NON_COMPLIANT','DO not sets Logging'
    elif configuration_item["resourceType"] == "AWS::Glue::Job":
        #if configuration_item['configuration']['DefaultArguments']['--enable-continuous-cloudwatch-log'] == 'true':
        if( configuration_item.get("configuration",{}).get("DefaultArguments",{}).get("--enable-continuous-cloudwatch-log") == "true"
          or configuration_item.get("configuration",{}).get("DefaultArguments",{}).get("--enable-continuous-cloudwatch-log") == True ):
            return 'COMPLIANT','Logging enabled'
        else:
            return 'NON_COMPLIANT','DO not sets Logging'
    elif configuration_item["resourceType"] == "AWS::Connect::Instance":
        #if configuration_item['configuration']['Attributes']['ContactflowLogs']:
        if( configuration_item.get("configuration",{}).get("Attributes",{}).get("ContactflowLogs") == "true"
          or configuration_item.get("configuration",{}).get("Attributes",{}).get("ContactflowLogs") == True ):
            return 'COMPLIANT','Logging enabled'
        else:
            return 'NON_COMPLIANT','DO not sets Logging'
    elif configuration_item["resourceType"] == "AWS::StepFunctions::StateMachine":
        #if configuration_item['configuration']['LoggingConfiguration']['Level'] != 'OFF':
        if( configuration_item.get("configuration",{}).get("LoggingConfiguration",{}).get("Level")
          and configuration_item.get("configuration",{}).get("LoggingConfiguration",{}).get("Level") != 'OFF'):
            return 'COMPLIANT','Logging enabled'
        else:
            return 'NON_COMPLIANT','DO not sets Logging'
    elif configuration_item["resourceType"] == "AWS::WAFv2::WebACL":
        waf_arn = configuration_item['configuration']['ARN']
        try:
            res_waf = AWS_WAF_CLIENT.get_logging_configuration(ResourceArn=waf_arn)
        except Exception as e:
            g.logger.error("Error reason : {}".format(e))
            return "NOT_APPLICABLE","NOT_APPLICABLE"
        
        if res_waf['LoggingConfiguration']['LogDestinationConfigs']:
            return 'COMPLIANT','Logging enabled'
        else:
            return 'NON_COMPLIANT','DO not sets Logging'
    elif configuration_item["resourceType"] == "AWS::ECS::Service":
        task_definition_arn = configuration_item['configuration']['TaskDefinition']
        try:
            res_ecs = AWS_ECS_CLIENT.describe_task_definition(taskDefinition=task_definition_arn)
        except Exception as e:
            g.logger.error("Error reason : {}".format(e))
            return "NOT_APPLICABLE","NOT_APPLICABLE"
        
        for containerDefinitions in res_ecs['taskDefinition']['containerDefinitions']:
            if 'logConfiguration' not in containerDefinitions:
                break
        else:
            return 'COMPLIANT','Logging enabled'
        return 'NON_COMPLIANT','DO not sets Logging'
    elif configuration_item["resourceType"] == "AWS::SNS::Topic":
        snsConfig   = configuration_item.get("configuration", {})
        if( snsConfig.get("LambdaSuccessFeedbackRoleArn") or snsConfig.get("LambdaFailureFeedbackRoleArn") or
            snsConfig.get("FirehoseSuccessFeedbackRoleArn") or snsConfig.get("FirehoseFailureFeedbackRoleArn") or
            snsConfig.get("SQSSuccessFeedbackRoleArn") or snsConfig.get("SQSFailureFeedbackRoleArn") or
            snsConfig.get("HTTPSuccessFeedbackRoleArn") or snsConfig.get("HTTPFailureFeedbackRoleArn") or
            snsConfig.get("ApplicationSuccessFeedbackRoleArn") or snsConfig.get("ApplicationFailureFeedbackRoleArn")
        ):
            g.logger.info("[{}]Logging Enabled".format(configuration_item.get("resourceName","")))
            return 'COMPLIANT','Logging enabled'
        else:
            g.logger.info("[{}]Logging not Enabled".format(configuration_item.get("resourceName","")))
            return 'NON_COMPLIANT','DO not sets Logging'
        #if ("LambdaSuccessFeedbackRoleArn" in configuration_item['configuration']) or ('LambdaFailureFeedbackRoleArn' in configuration_item['configuration']) or ('FirehoseSuccessFeedbackRoleArn' in configuration_item['configuration']) or ('FirehoseFailureFeedbackRoleArn' in configuration_item['configuration']) or ('SQSSuccessFeedbackRoleArn' in configuration_item['configuration']) or ('SQSFailureFeedbackRoleArn' in configuration_item['configuration']) or ('HTTPSuccessFeedbackRoleArn' in configuration_item['configuration']) or ('HTTPFailureFeedbackRoleArn' in configuration_item['configuration']) or ('ApplicationSuccessFeedbackRoleArn' in configuration_item['configuration']) or ('ApplicationFailureFeedbackRoleArn' in configuration_item['configuration']):
        #    sns_topic_arn = configuration_item['ARN']
        #    try:
        #        res_sns = AWS_SNS_CLIENT.get_data_protection_policy(ResourceArn=sns_topic_arn)
        #    except Exception as e:
        #        g.logger.error("Error reason : {}".format(e))
        #        return "NOT_APPLICABLE","NOT_APPLICABLE"
        #    #s "DataProtectionPolicy"が無いと落ちる
        #    #DataProtectionPolicy = json.loads(res_sns['DataProtectionPolicy'])
        #    DataProtectionPolicyRaw = res_sns.get('DataProtectionPolicy',None)
        #    if DataProtectionPolicyRaw:
        #        DataProtectionPolicy = json.loads(DataProtectionPolicyRaw)
        #    else:
        #        return 'NON_COMPLIANT','DO not sets Logging'
        #    #for DPP in DataProtectionPolicy['Statement']:
        #    for DPP in DataProtectionPolicy.get('Statement',[]):
        #    #e "DataProtectionPolicy"が無いと落ちる
        #        if 'Audit' in DPP['Operation']:
        #            if 'FindingsDestination' in DPP['Operation']['Audit']:
        #                if 'CloudWatchLogs' in DPP['Operation']['Audit']['FindingsDestination']:
        #                    return 'COMPLIANT','Logging enabled'
        #else:
        #    return 'NON_COMPLIANT','DO not sets Logging'
    elif configuration_item["resourceType"] == "AWS::ApiGatewayV2::Stage":
        # ApiGateway v2 Stage Check
        LogSettings = configuration_item['configuration'].get("accessLogSettings", None)
        if( LogSettings ):
            g.logger.info("APIGv2 Logging Enabled: {}".format(LogSettings))
            return 'COMPLIANT','Logging enabled'
        else:
            return 'NON_COMPLIANT','Not setting Logging Level'
    #else
    return "NOT_APPLICABLE","NOT_APPLICABLE"

#9.11.4
# s.s3_lifecycle_check ---------------------------------------------------------------------------
def s3_lifecycle_check(configuration_item, rule_parameters):
    g.logger.info("s.s3_lifecycle_check")
    check_defined(configuration_item, 'configuration_item')
    check_defined(configuration_item['configuration'], 'configuration_item[\'configuration\']')
    if rule_parameters:
        check_defined(rule_parameters, 'rule_parameters')
    g.logger.info("resourceType: {}".format(configuration_item['resourceType']))
    #CWLogs Activity Check
    
    #s3bucket lifecycle check
    #s3_bucket_name = configuration_item["configuration"]["s3BucketName"]
    s3_bucket_name = configuration_item["resourceName"]
    try:
        lifecycle_res = AWS_S3_CLIENT.get_bucket_lifecycle_configuration(
            Bucket=s3_bucket_name
        )
        g.logger.info("get_bucket_lifecycle_configuration res:{}".format(lifecycle_res))
        for Rules in lifecycle_res["Rules"]:
            if "Expiration" in Rules:
                if RETENTION_PERIOD <= Rules["Expiration"]["Days"]:
                    return "COMPLIANT","Lifecycle rules are applied correctly"
    except:
        return "COMPLIANT","The log retention period is within the regulations"
    
    #s3の保存期間が2年未満の場合
    if configuration_item["configuration"]["cloudWatchLogsLogGroupArn"]:
        cw_logs_name = re.search("arn:aws:logs:.+:.+:log-group:(.+?):",configuration_item["configuration"]["cloudWatchLogsLogGroupArn"]).group(1)
        g.logger.info("LogGroupsName:{}".format(cw_logs_name))
        try:
            logs_res = AWS_LOGS_CLIENT.describe_log_groups(logGroupNamePrefix=cw_logs_name)
        except Exception as e:
            g.logger.error("Error reason : {}".format(e))
            return "NOT_APPLICABLE","NOT_APPLICABLE"
        g.logger.info("describe_log_groups res:{}".format(logs_res))
        for log_group in logs_res["logGroups"]:
            if log_group["logGroupName"] == cw_logs_name:
                if "retentionInDays" in log_group:
                    if RETENTION_PERIOD <= log_group["retentionInDays"]:
                        return "COMPLIANT","Set life cycle rules(2 years)"
                    else:
                        return "NON_COMPLIANT","Please set life cycle rules(2 years)"
                else:
                    return "COMPLIANT","Set life cycle rules(2 years)"
    else:
        return "NON_COMPLIANT","Please set life cycle rules(2 years)"
        
# s.s3_lifecycle_check_by_bucket_name -----------------------------------------
def s3_lifecycle_check_by_bucket_name(bucketName):
    g.logger.info("s.s3_lifecycle_check_by_bucket_name: {}".format(bucketName))
    try:
        lifecycle_res = AWS_S3_CLIENT.get_bucket_lifecycle_configuration(
            Bucket=bucketName
        )
        g.logger.info("get_bucket_lifecycle_configuration res:{}".format(lifecycle_res))
        for Rules in lifecycle_res["Rules"]:
            if "Expiration" in Rules:
                if RETENTION_PERIOD <= Rules["Expiration"]["Days"]:
                    g.logger.info("[{}]Lifecycle Setting OK.[{}/{}]".format(bucketName,Rules["Expiration"]["Days"],RETENTION_PERIOD))
                    g.logger.info("e.s3_lifecycle_check_by_bucket_name: {}".format(bucketName))
                    return True
                else:
                    g.logger.info("[{}]Lifecycle Setting NG.[{}/{}]".format(bucketName,Rules["Expiration"]["Days"],RETENTION_PERIOD))
                    g.logger.info("e.s3_lifecycle_check_by_bucket_name: {}".format(bucketName))
                    return False
    except Exception as e:
        g.logger.info("Error: {}".format(e))
        g.logger.info("[{}]No Lifecycle Setting. NoLimit.".format(bucketName))
        g.logger.info("e.s3_lifecycle_check_by_bucket_name: {}".format(bucketName))
        return True
# e.s3_lifecycle_check_by_bucket_name -----------------------------------------

# s.logs_retention_check ------------------------------------------------------
def logs_retention_check(logsArn):
    g.logger.info("s.logs_retention_check: {}".format(logsArn))
    logsName    = re.search("arn:aws:logs:.+:.+:log-group:(.+?):",logsArn).group(1)
    g.logger.info("LogGroupsName:{}".format(logsName))
    try:
        res = AWS_LOGS_CLIENT.describe_log_groups(logGroupNamePrefix=logsName)
    except Exception as e:
        g.logger.error("Error reason : {}".format(e))
        g.logger.info("e.logs_retention_check: {}".format(logsArn))
        return False
    #g.logger.info("describe_log_groups res:{}".format(res))
    logGroups   = res.get("logGroups",[])
    for logGroup in logGroups:
        if logGroup.get("logGroupName","") == logsName:
            retentionDays   = logGroup.get("retentionInDays", False)
            if not retentionDays:
                g.logger.info("No RetentionPeriod Setting. NoLimit.")
                g.logger.info("e.logs_retention_check: {}".format(logsArn))
                return True
            elif RETENTION_PERIOD <= retentionDays:
                g.logger.info("RetentionPeriod Setting OK.[{}/{}]".format(retentionDays, RETENTION_PERIOD))
                g.logger.info("e.logs_retention_check: {}".format(logsArn))
                return True
            else:
                g.logger.info("RetentionPeriod Setting NG.[{}/{}]".format(retentionDays, RETENTION_PERIOD))
                g.logger.info("e.logs_retention_check: {}".format(logsArn))
                return False
    
    g.logger.info("LogGroup NotFound.")
    g.logger.info("e.logs_retention_check: {}".format(logsArn))
    return False
# e.logs_retention_check ------------------------------------------------------

#9.11.4
# s.trail_lifecycle_check -----------------------------------------------------
def trail_lifecycle_check(configuration_item, rule_parameters):
    g.logger.info("s.trail_lifecycle_check")
    global RETENTION_PERIOD
    RETENTION_PERIOD    = int(rule_parameters.get("LOG_DAYS", 731))
    s3Flag              = False
    logsFlag            = False
    trailLifeCycleFlag  = False
    ngTrailList         = []
    try:
        res = AWS_TRAIL_CLIENT.list_trails()
    except Exception as e:
        g.logger.info("Error: {}".format(e))
        g.logger.info("e.trail_lifecycle_check")
        return "NOT_APPLICABLE","NOT_APPLICABLE"


    trailList   = res.get("Trails", [])
    #CloudTrailが0件の場合はそもそもCloudTrail有効化チェック的にNG
    if(0 == len(trailList)):
        g.logger.info("Enabled CloudTrail NotFound.")
        g.logger.info("e.trail_lifecycle_check")
        #これはこれでNG…
        return "NON_COMPLIANT", "CloudTrail not Enabled."
    #CloudTrailが1件でControlTowerのもののみの場合はそもそもCloudTrail有効化チェック的にNGとする
    if((1 == len(trailList)) and ("controltower" in trailList[0].get("Name"))) :
        g.logger.info("aws-controltower-BaselineCloudTrail Only Found.")
        g.logger.info("e.trail_lifecycle_check")
        return "NON_COMPLIANT", "CCoE ControlTower Only."

    notFoundCount   = 0
    for trail in trailList:
        trailName   = trail.get("Name")
        g.logger.info("[{}]{}".format(type(trailName),trailName))
        if("controltower" in trailName):
            g.logger.info("[SKIP]{} is CCoE Managed Trail.".format(trailName))
            notFoundCount += 1
            trailName   = ""
            continue
        if trailName:
            try:
                res = AWS_TRAIL_CLIENT.get_trail(Name=trailName)
            except ClientError as e:
                errorCode   = e.response.get("Error",{}).get("Code")
                g.logger.info("[{}]{}".format(trailName, errorCode))
                if "TrailNotFoundException" == errorCode:
                    notFoundCount += 1
                continue
            except Exception as e:
                g.logger.info("Error: {}".format(e))
                continue
            else:
                trailDetail     = res.get("Trail")
                trailsS3Bucket  = trailDetail.get("S3BucketName")
                trailsLogsArn   = trailDetail.get("CloudWatchLogsLogGroupArn")
                #S3 Lifecycle Check
                if not trailsS3Bucket:
                    g.logger.info("[{}]S3バケットが指定されていません".format(trailName))
                else:
                    s3Flag  = s3_lifecycle_check_by_bucket_name(trailsS3Bucket)
                    if s3Flag:
                        g.logger.info("S3 Lifecycle OK")
                        break
                    else:
                        g.logger.info("S3 Lifecycle NG")
                        ngTrailList.append(trailName)
                #CloudWatch Logs RetentionPeriod Check
                if not trailsLogsArn:
                    g.logger.info("[{}]CloudWatch Logs出力が設定されていません".format(trailName))
                else:
                    logsFlag    = logs_retention_check(trailsLogsArn)
                    if logsFlag:
                        if trailName in ngTrailList:
                            g.logger.info("[{}]S3 Lifecycle NG but CloudWatch Logs OK".format(trailName))
                            ngTrailList.remove(trailName)
                        break
                    else:
                        if trailName in ngTrailList:
                            g.logger.info("Both Checks S3 and CloudWatch Logs Failed.")
                        else:
                            g.logger.info("CloudWatch Logs NG")
                            ngTrailList.append(trailName)
    g.logger.info("ngTrailList({}/{}): {}".format(len(ngTrailList), len(trailList), ngTrailList))
    if(s3Flag or logsFlag):
        return "COMPLIANT","Set life cycle rules over {} days".format(RETENTION_PERIOD)
    elif(notFoundCount == len(trailList)):
        g.logger.info("ListTrailsで{}件見つかりましたがGetTrailで取得できませんでした。(MultiRegionTrail設定)".format(str(len(trailList))))
        return "NOT_APPLICABLE","{} Trails Found, but its MultiRegionTrail.".format(str(len(trailList)))
    else:
        return "NON_COMPLIANT", "[{}]CloudTrail S3/CloudWatch Logs Logging Setting insufficient.Need {} days or longer".format(",".join(set(ngTrailList)), RETENTION_PERIOD)

    g.logger.info("e.trail_lifecycle_check")
# e.trail_lifecycle_check -----------------------------------------------------

