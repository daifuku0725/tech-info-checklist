import re
from config_common import *
import global_value as g

AWS_APIGATEWAY_CLIENT   = get_client("apigateway", None)
AWS_APPSYNC_CLIENT      = get_client("appsync",None)

#8.4.1.
# s.waf_check ---------------------------------------------------------------------------
def waf_check(configuration_item, rule_parameters):
    g.logger.info("s.waf_check")
    check_defined(configuration_item, 'configuration_item')
    check_defined(configuration_item['configuration'], 'configuration_item[\'configuration\']')
    if rule_parameters:
        check_defined(rule_parameters, 'rule_parameters')
    g.logger.info("resourceType: {}".format(configuration_item['resourceType']))
    #check ResourceType
    if configuration_item["resourceType"] == "AWS::ApiGateway::RestApi":
        if ('PRIVATE' in configuration_item['configuration']['endpointConfiguration']['types']):
            g.logger.info("e.waf_check[{}]: expect={}, value={}".format("COMPLIANT", "", configuration_item['configuration']['endpointConfiguration']))
            return 'COMPLIANT', "APIGateways endpointConfiguration is PRIVATE"
    
        else:
            # ApiGateway Stage Check
            try:
                res_stages = AWS_APIGATEWAY_CLIENT.get_stages(
                    restApiId=configuration_item['configuration']['id']
                )
            except Exception as e:
                g.logger.error("Error reason : {}".format(e))
                return "NOT_APPLICABLE","NOT_APPLICABLE"
            g.logger.info("aws response parameter :{}".format(res_stages))
            if (res_stages['item']):
                stages = res_stages['item']
                
                for stage_item in stages:
                    if 'webAclArn' in stage_item:
                        continue
                    else:
                        return 'NON_COMPLIANT','This resource does not execute WebACL'
                else:
                    return 'COMPLIANT',"This resource execute WebACL"
            g.logger.info("This APIGateway do not have stages :{}".format(configuration_item["resourceId"]))
            return "NOT_APPLICABLE","This APIGateway do not have stages"
    elif configuration_item["resourceType"] == "AWS::ApiGateway::Stage":
        try:
            API_ID = re.search("arn:aws:apigateway:ap-northeast-1::/.+?/(.+)",configuration_item['relationships'][0]['resourceId']).group(1)
        except Exception as e:
            g.logger.error("Error reason : {}".format(e))
            return "NOT_APPLICABLE","NOT_APPLICABLE"
            
        g.logger.info(f"APIGateway resourceID :{API_ID}")
        try:
            res_API = AWS_APIGATEWAY_CLIENT.get_rest_api(restApiId=API_ID)
        except Exception as e:
            g.logger.error("Error reason : {}".format(e))
            return "NOT_APPLICABLE","NOT_APPLICABLE"
        
        if ('PRIVATE' in res_API['endpointConfiguration']['types']):
            g.logger.info("e.waf_check[{}]: expect={}, value={}".format("COMPLIANT", "", res_API['endpointConfiguration']))
            return 'COMPLIANT', "APIGateways endpointConfiguration is PRIVATE"
    
        else:
            # ApiGateway Stage Check
            try:
                res_stages = AWS_APIGATEWAY_CLIENT.get_stages(
                    restApiId=API_ID
                )
            except Exception as e:
                g.logger.error("Error reason : {}".format(e))
                return "NOT_APPLICABLE","NOT_APPLICABLE"
            
            g.logger.info("aws response parameter :{}".format(res_stages))
            if (res_stages['item']):
                stages = res_stages['item']
                
                for stage_item in stages:
                    if 'webAclArn' in stage_item:
                        continue
                    else:
                        return 'NON_COMPLIANT','This resource does not execute WebACL'
                else:
                    return 'COMPLIANT','This resource execute WebACL'
            g.logger.info("This APIGateway do not have stages :{}".format(configuration_item["resourceId"]))
            return "NOT_APPLICABLE","This APIGateway do not have stages"
    elif configuration_item["resourceType"] == "AWS::CloudFront::Distribution":
        g.logger.info(f"AWS ResorceType : {configuration_item['resourceType']}")
        if "webACLId" in configuration_item["configuration"]["distributionConfig"]:
            return 'COMPLIANT','This resource execute WebACL'
        else:
            return 'NON_COMPLIANT','This resource does not execute WebACL'
    elif configuration_item["resourceType"] == "AWS::ElasticLoadBalancingV2::LoadBalancer":
        g.logger.info(f"AWS ResorceType : {configuration_item['resourceType']}")
        try:
            loadBalancerArn = re.search('arn:aws:elasticloadbalancing:ap-northeast-1:.+?:loadbalancer/(.+?)/.+?/.+',configuration_item["configuration"]["loadBalancerArn"]).group(1)
        except Exception as e:
            g.logger.error("search error : {}".format(e))
            return "NOT_APPLICABLE","Can not get LoadBalancerARN"
        if loadBalancerArn == "app":
            if configuration_item["configuration"]["scheme"] == "internal":
                return "COMPLIANT","This ALB Scheme is internal"
            else:
                LoadBalancerAttributes = configuration_item["supplementaryConfiguration"]["LoadBalancerAttributes"]
                for lba in LoadBalancerAttributes:
                   if (lba["key"] == "waf.enabled") and (lba["value"] == "true"):
                       return "COMPLIANT","This resource execute WebACL"
                else:
                    return "NON_COMPLIANT","This resource does not execute WebACL"
        else:
            return "NOT_APPLICABLE","LoadBalancerType is not Application"
    elif configuration_item["resourceType"] == "AWS::AppSync::GraphQLApi":
        g.logger.info(f"AWS ResorceType : {configuration_item['resourceType']}")
        graphql_api_id = configuration_item["configuration"]["ApiId"]
        try:
            res_appsync = AWS_APPSYNC_CLIENT.get_graphql_api(apiId=graphql_api_id)
        except Exception as e:
            g.logger.error("Error reason : {}".format(e))
            return "NOT_APPLICABLE","NOT_APPLICABLE"
        
        if "wafWebAclArn" in res_appsync["graphqlApi"]:
            return 'COMPLIANT','This resource execute WebACL'
        else:
            return 'NON_COMPLIANT','This resource does not execute WebACL'
    else:
        return "NOT_APPLICABLE","NOT_APPLICABLE"
# e.waf_check ---------------------------------------------------------------------------

