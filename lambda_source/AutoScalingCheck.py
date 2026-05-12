import boto3
import datetime
import json
import logging
import os
import re
from config_common import *
import global_value as g

ASSUME_ROLE_MODE = False
EC2_CLIENT  = get_client("ec2", None)
LB2_CLIENT  = get_client("elbv2", None)

#11.1.2
def _autoscaling_check():
    # AutoScalingのクライアントを作成
    # Lambdaが実行されているリージョンを取得
    region = os.environ.get("AWS_DEFAULT_REGION")
    # boto3のclientオブジェクトを作成
    client = boto3.client("autoscaling", region_name=region)

    # Auto Scalingグループの情報を取得
    response = client.describe_auto_scaling_groups()

    data = response['AutoScalingGroups']
    g.logger.info(response)
    g.logger.info(data)

    if len(data) != 0:
        g.logger.info("OK")
        return 'COMPLIANT'
    g.logger.info("NG")
    return 'NON_COMPLIANT'

def checkTarget(targetName, targetArn):
    g.logger.info("s.TargetGroup")
    scaleFlag   = True
    try:
        res = LB2_CLIENT.describe_target_health(TargetGroupArn=targetArn)
        targets = res.get("TargetHealthDescriptions", [])
    except Exception as e:
        g.logger.error("DescribeTargetHealth Failed.")
        g.logger.info("e.TargetGroup")
        scaleFlag   = "NOTARGET"
        return scaleFlag
    else:
        if( 0 == len(targets) ):
            g.logger.info("No Target Registered")
            g.logger.info("e.TargetGroup")
            scaleFlag   = "NOTARGET"
            return scaleFlag
            
    for target in targets:
        targetID    = target.get("Target", {}).get("Id", None)
        if not targetID:
            g.logger.error("Target Resource ID get Failed.")
            continue
        #Lambda/ALB
        if targetID.startswith("arn:aws"):
            g.logger.info("Lambda or ALB Target")
            scaleFlag   = "NOTARGET"
            #Lambda, ALBはマネージドのためスケール設定無し
        #EC2
        elif targetID.startswith("i-"):
            g.logger.info("EC2 Instance Target")
            res = EC2_CLIENT.describe_instances(InstanceIds=[targetID])
            instanceData = res.get("Reservations",[{}])[0].get("Instances",[None])[0]
            if not instanceData:
                g.logger.error("describe instance failed.\n{}".format(res))
                scaleFlag   = "NOTARGET"
            else:
                instanceTags    = instanceData.get("Tags",[])
                if( 0 == len(instanceTags) ):
                    #AutoScalingタグの設定が無いため非準拠
                    scaleFlag   = False
                else:
                    for insTag in instanceTags:
                        #AutoScalingグループで管理されるEC2に自動的に付与されるタグの有無をチェック
                        if insTag.get("aws:autoscaling:groupName", None):
                            scaleFlag   = True
                            break
                        else:
                            scaleFlag   = False
        #IP
        else:
            g.logger.info("IP Target.[{}]".format(targetID))
            scaleFlag   = "NOTARGET"
            #ECSはサービスからチェック
            #res = EC2_CLIENT.describe_network_interfaces(Filters=[{"Name":"private-ip-address", "Values":[targetID]}])
            #interfaceData = res.get("NetworkInterfaces",[None])[0]
            #if not interfaceData:
            #    g.logger.error("describe eni failed.\n{}".format(res))
            #    scaleFlag   = "NOTARGET"
            #else:
            #    eniDescription  = interfaceData.get("Description")
            #    #ECS
            #    if(eniDescription.startswith("arn:aws:ecs:")):
            #        g.logger.info("[ECS]:{}".format(eniDescription))
            #        scaleFlag   = True
            #    else:
            #        #ECS以外
            #        g.logger.info("no EC2 or ECS: {}".format(eniDescription))
            #        scaleFlag   = "NOTARGET"
        break
    
    g.logger.info("e.TargetGroup")
    return scaleFlag

def autoscaling_check(configuration_item, rule_parameters):
    g.logger.info("s.autoscaling_check")
    compliance_value    = "NOT_APPLICABLE"
    annotation          = "NOT_APPLICABLE"
    check_defined(configuration_item, 'configuration_item')
    check_defined(configuration_item['configuration'], 'configuration_item[\'configuration\']')
    if rule_parameters:
        check_defined(rule_parameters, 'rule_parameters')
    
    if( "AWS::ElasticLoadBalancingV2::Listener" == configuration_item["resourceType"] ):
        g.logger.info("ELBv2 Listener Route")
        if True:
            compliance_value    = "COMPLIANT"
            annotation          = "ロードバランサーが設定されています"
        else:
            lbArn   = configuration_item['configuration'].get("LoadBalancerArn", None)
            if not lbArn:
                g.logger.error("Parameter(LoadBalancerArn) get Failed.")
                g.logger.info("e.autoscaling_check")
                return compliance_value, annotation
            try:
                res = LB2_CLIENT.describe_target_groups(LoadBalancerArn=lbArn)
                targetGroups    = res.get("TargetGroups", [])
                targetDatas = []
                for i in targetGroups:
                    targetName  = i.get("TargetGroupName", None)
                    targetArn   = i.get("TargetGroupArn", None)
                    if( targetName and targetArn ):
                        targetDatas.append({"Name": targetName,"Arn": targetArn})
            except Exception as e:
                g.logger.error("Error: {}".format(e))
                g.logger.info("e.autoscaling_check")
                return compliance_value, annotation
            
            if( 0 == len(targetDatas) ):
                g.logger.info("No TargetGroup. Not Applicable.")
                g.logger.info("e.autoscaling_check")
                return compliance_value, annotation
            else:
                for target in targetDatas:
                    scaleFlag   = checkTarget(target["Name"], target["Arn"])
                    if( "NOTARGET" == scaleFlag ):
                        g.logger.info("[{}]No Target in TargetGroup.".format(target["Name"]))
                        continue
                    elif not scaleFlag:
                        g.logger.info("[{}]No Scaling Setting.".format(target["Name"]))
                        compliance_value    = "NON_COMPLIANT"
                        annotation          = "リスナーに紐付くスケール設定が見つかりません({})".format(target["Name"])
                    else:
                        g.logger.info("[{}]Scaling Setting Found.".format(target["Name"]))
            if( True == scaleFlag ):
                compliance_value    = "COMPLIANT"
                annotation          = "スケール設定されたリソースがターゲット設定されています"
    elif( "AWS::ECS::Service" == configuration_item["resourceType"] ):
        g.logger.info("ECS Service Route")
    elif( "AWS::EKS::Cluster" == configuration_item["resourceType"] ):
        g.logger.info("EKS Cluster Route")
    else:
        g.logger.info("Not Rules Target.")

    g.logger.info("e.autoscaling_check")
    return compliance_value, annotation

