import boto3
import datetime
import json
import logging
import os
import re
from config_common import *
import global_value as g

ASSUME_ROLE_MODE        = False
DEFAULT_RESOURCE_TYPE   = 'AWS::::Account'
AWS_ELB_CLIENT          = get_client("elbv2", None)

#7.3.7.1
def acm_attach_check(configuration_item, rule_parameters):
    g.logger.info("s.evaluate_change_notification_compliance")
    check_defined(configuration_item, 'configuration_item')
    check_defined(configuration_item['configuration'], 'configuration_item[\'configuration\']')
    if rule_parameters:
        check_defined(rule_parameters, 'rule_parameters')
    g.logger.info("resourceType: {}".format(configuration_item['resourceType']))
    #check ResourceType
    if configuration_item["resourceType"] == "AWS::ElasticLoadBalancing::LoadBalancer":
        # ApiGateway Stage Check
        for listenerDescriptions in configuration_item['configuration']['listenerDescriptions']:
            if listenerDescriptions["listener"]["protocol"]  != 'HTTPS':
                return 'NON_COMPLIANT','Certificate is not set'
        else:
            return 'COMPLIANT','Check ssl certificate'
    
    elif configuration_item["resourceType"] == "AWS::ElasticLoadBalancingV2::LoadBalancer":
        if re.search(':loadbalancer/(.+?)/',configuration_item["resourceId"]).group(1) == "app":
            try:
                elb_res = AWS_ELB_CLIENT.describe_listeners(LoadBalancerArn=configuration_item["ARN"])
            except Exception as e:
                g.logger.error("Error reason : {}".format(e))
                return "NOT_APPLICABLE","NOT_APPLICABLE"
            g.logger.info("AWS response ELB:{}".format(elb_res))
            for Listeners in elb_res['Listeners']:
                if 'Certificates' not in Listeners:
                    return 'NON_COMPLIANT','Certificate is not set'
            else:
                return 'COMPLIANT','Check ssl certificate'
        else:
            return "NOT_APPLICABLE","NOT_APPLICABLE"

    elif configuration_item["resourceType"] == "AWS::ApiGateway::RestApi":
        return 'COMPLIANT','SSL/TLS Certificate configured by default.'

    elif configuration_item["resourceType"] == "AWS::ApiGatewayV2::Api":
        apig2config = configuration_item.get("configuration", {})
        apigProto   = apig2config.get("protocolType","")
        if( "HTTP" == apigProto ):
            g.logger.info("[{}]API Gateway v2 protocol type: HTTP. no ssl/tls certificate by default.".format(configuration_item.get("resourceName","")))
            return 'NON_COMPLIANT','Certificate is not set'
        else:
            return 'COMPLIANT','SSL/TLS Certificate configured by default.'

    elif configuration_item["resourceType"] == "AWS::ApiGateway::Stage":
        if "clientCertificateId" in configuration_item["configuration"]:
            return 'COMPLIANT','Check ssl certificate'
        else:
            return 'NON_COMPLIANT','Certificate is not set'
            #Private(PrivateLink, NLB, VPC Endpoint)構成でもHTTPSになるため
    
    elif configuration_item["resourceType"] == "AWS::CloudFront::Distribution":
        if "certificate" in configuration_item["configuration"]["distributionConfig"]["viewerCertificate"]:
            return 'COMPLIANT','Check ssl certificate'
        else:
            return 'NON_COMPLIANT','Certificate is not set'
    
    return "NOT_APPLICABLE","NOT_APPLICABLE"


#7.3.7.4
def acm_expire_check():
    
    try:
        # ACM情報取得
        # ACMクライアントを作成
        acm = boto3.client('acm')
    except Exception as e:
    # エラーを処理するコード
        g.logger.error("acm_expire_checkのエラー{}".format(e))
        return "NOT_APPLICABLE","NOT_APPLICABLE"
    
    # キーアルゴリズムでフィルターする
    key_types = ["RSA_1024", "RSA_2048", "EC_secp384r1", "EC_prime256v1", "EC_secp521r1", "RSA_3072", "RSA_4096"]

    # 証明書の一覧を取得
    res = acm.list_certificates(Includes={"keyTypes": key_types})
    g.logger.info("response情報[{}]" .format(res))
    ACMlist = res["CertificateSummaryList"]
    g.logger.info("certificates情報[{}]" .format(ACMlist))

    annotation  = "有効期限が切れています。\n"
    expired     = False
    
    for acm in ACMlist:
        # 使用しているかチェック
        InUse = acm['InUse']
        g.logger.info(InUse)
        Status = acm['Status']
        g.logger.info("Status情報[{}]" .format(Status))
        
        if(InUse == True):
            if(Status == 'EXPIRED'):
                expired     = True
                annotation  += "{}\n".format(acm.get("DomainName"))
                g.logger.info("ACM証明書の期限が切れているのでNG:{}".format(acm.get("DomainName")))
                #return 'NON_COMPLIANT'
                
            elif(Status == 'ISSUED'):
                g.logger.info("ACM証明書が正しく利用されているのでOK:{}".format(acm.get("DomainName")))
                    
            else:
                g.logger.info("エラー: ステータスが不正値です:[{}]".format(Status))
        
        if(InUse == False):
            g.logger.info("ACM証明書が利用されていないので対象外:{}".format(acm.get("DomainName")))
    
    if expired:
        return 'NON_COMPLIANT', annotation
    else:
        return 'COMPLIANT', "利用中かつ期限切れの証明書はありません"

