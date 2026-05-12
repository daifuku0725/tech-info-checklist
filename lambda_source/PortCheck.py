import ast
import boto3
import datetime
import json
import logging
import os
from config_common import *
import global_value as g

EC2_CLIENT  = get_client("ec2", None)

#8.7.5.0
def sg_port_check__(configuration_item, rule_parameters):
    g.logger.info("s.sg_port_check")
    check_defined(configuration_item, 'configuration_item')
    #check_defined(configuration_item['configuration'], 'configuration_item[\'configuration\']')
    check_defined(configuration_item['configuration'], 'configuration')
    if rule_parameters:
        check_defined(rule_parameters, 'rule_parameters')
    g.logger.info("resourceType: {}".format(configuration_item['resourceType']))
    # SG PortCheck
    PortNumber = ast.literal_eval(rule_parameters['PortNumber'])
    if "ipPermissions" in configuration_item['configuration']:
        for ipPermissions in configuration_item['configuration']['ipPermissions']:
            if ipPermissions['ipProtocol'] == "-1":
                if 'ipv4Ranges' in ipPermissions:
                    for ipv4Ranges in ipPermissions['ipv4Ranges']:
                        if ipv4Ranges['cidrIp'] == "0.0.0.0/0":
                            return 'NON_COMPLIANT','[{}]0.0.0.0/0 is set to a port that is not allowed'.format(configuration_item['resourceId']) #'0.0.0.0/0 is set to a port other than 80 or 443'
            elif "fromPort" in ipPermissions:
                if ipPermissions['fromPort'] not in PortNumber:
                    for ipv4Ranges in ipPermissions['ipv4Ranges']:
                        if ipv4Ranges['cidrIp'] == "0.0.0.0/0":
                            return 'NON_COMPLIANT','[{}]0.0.0.0/0 is set to a port that is not allowed'.format(configuration_item['resourceId']) #'0.0.0.0/0 is set to a port other than 80 or 443'
        else:
            return 'COMPLIANT','-'
        
    return 'COMPLIANT','-'

#8.7.5.0
def sg_port_check(configuration_item, rule_parameters):
    g.logger.info("s.sg_port_check")
    compliance_value    = "NOT_APPLICABLE"
    annotation          = "NOT_APPLICABLE"
    check_defined(configuration_item, 'configuration_item')
    resourceID  = configuration_item.get("resourceId", None)
    if not resourceID:
        g.logger.error("ResourceID Not Found. Return NOT_APPLICABLE")
        return compliance_value, annotation

    allowedPort         = rule_parameters.get("PortNumber", None)
    if not allowedPort: allowedPort = ["80", "443"]
    try:
        allowedPort = ast.literal_eval(allowedPort)
    except Exception as e:
        g.logger.info("[{}]{}".format(type(allowedPort), allowedPort))
        g.logger.info("Unexpected PortNumber Value. Set Fixed Value")
        allowedPort = ["80", "443"]
    g.logger.info("[{}]{}".format(type(allowedPort), allowedPort))
    
    res = EC2_CLIENT.describe_security_group_rules(
        Filters=[
            {
                "Name": "group-id",
                "Values":[resourceID]
            }
        ]
    )
    
    ruleDatas   = res.get("SecurityGroupRules", [])
    if( 0 == len(ruleDatas) ):
        compliance_value    = "COMPLIANT"
        annotation          = "ルール設定が0件(全閉)です"
        g.logger.info("e.sg_port_check")
        return compliance_value, annotation
    
    ngFlag  = False
    for ruleData in ruleDatas:
        EgressFlag  = ruleData.get("IsEgress", True)
        if EgressFlag:
            g.logger.info("{} outbound rule.skip".format(ruleData.get("SecurityGroupRuleId", "")))
            continue
        else:
            compliance_value    = "COMPLIANT"
            annotation          = "{}ポート以外の全開放ルールはありません".format(allowedPort)
            fromPort            = ruleData.get("FromPort", "0")
            toPort              = ruleData.get("ToPort", "0")
            v4Cidr              = ruleData.get("CidrIpv4", None)
            v6Cidr              = ruleData.get("CidrIpv6", None)
            #Port Check
            portFlag = False
            for port in allowedPort:
                g.logger.info("Check:{}, From:{}, To:{}".format(port, fromPort, toPort))
                if( port == fromPort ):
                    portFlag = True
                    break
                else:
                    portFlag = False

            #PortCheck NG.
            ngFlag  = False
            if not portFlag:
                if v4Cidr:
                    #IPv4Cidr Check
                    g.logger.info("IPv4 Cidr Check: {}".format(v4Cidr))
                    if( "0.0.0.0/0" == v4Cidr ):
                        compliance_value    = "NON_COMPLIANT"
                        annotation          = "[{}]ポート以外の全開放ルールがあります({})".format(allowedPort,fromPort)
                        ngFlag              = True
                elif v6Cidr:
                    #IPv6Cidr Check
                    g.logger.info("IPv6 Cidr Check: {}".format(v6Cidr))
                    if( "::/0" == v6Cidr ):
                        compliance_value    = "NON_COMPLIANT"
                        annotation          = "[{}]ポート以外の全開放ルールがあります({})".format(allowedPort,fromPort)
                        ngFlag              = True
                else:
                    prefixListId    = ruleData.get("PrefixListId",None)
                    referenceGroups = ruleData.get("ReferencedGroupInfo",None)
                    if prefixListId:
                        annotation      = "Port:{} はプレフィックスリストで制限設定されています。({})".format(fromPort, prefixListId)
                    elif referenceGroups:
                        annotation      = "Port:{} はセキュリティグループ指定で制限設定されています。({})".format(fromPort, referenceGroups)
                    else:
                        g.logger.info("Cidr/Prefix/SG以外での制限: {}".format(ruleData))
            if ngFlag:
                break
        
    g.logger.info("[{}]{}:{}".format(resourceID, compliance_value, annotation))
    g.logger.info("e.sg_port_check")
    return compliance_value, annotation
    #Egress Only : NOT_APPLICABLE
    #Allowed Only: COMPLIANT
    #NotAllowd   : NON_COMPLIANT
