import boto3
import json
import datetime
import logging
import re
from config_common import *
import global_value as g

AWS_EC2_CLIENT      = get_client("ec2", None)
AWS_EFS_CLIENT      = get_client("efs", None)
AWS_RDS_CLIENT      = get_client("rds", None)

#11.1.1.0
# s.evaluate_change_notification_compliance ---------------------------------------------------------------------------
def multi_az_check(configuration_item, rule_parameters):
    g.logger.info("s.multi_az_check")
    check_defined(configuration_item, 'configuration_item')
    check_defined(configuration_item['configuration'], 'configuration_item[\'configuration\']')
    if rule_parameters:
        check_defined(rule_parameters, 'rule_parameters')
    g.logger.info("resourceType: {}".format(configuration_item['resourceType']))
    #check ResourceType
    az = []
    
    #CLB
    if configuration_item["resourceType"] == "AWS::ElasticLoadBalancing::LoadBalancer":
        if len(configuration_item["configuration"]["availabilityZones"])  >= 2:
            return 'COMPLIANT','Redundancy settings have been confirmed'
        else:
            return 'NON_COMPLIANT','Please configure redundancy settings'
    #NLB
    elif configuration_item["resourceType"] == "AWS::ElasticLoadBalancingV2::LoadBalancer":
        if re.search(':loadbalancer/(.+?)/',configuration_item["resourceId"]).group(1) == "net":
            if len(configuration_item["configuration"]["availabilityZones"]) >= 2:
                return 'COMPLIANT','Redundancy settings have been confirmed'
            else:
                return 'NON_COMPLIANT','Please configure redundancy settings'
        else:
            return "NOT_APPLICABLE","NOT_APPLICABLE"
    #DBCluster
    elif configuration_item["resourceType"] == "AWS::RDS::DBInstance":
        if( configuration_item.get("configuration",{}).get("dBClusterIdentifier") ):
            #Part of Cluster
            g.logger.info("RDS Cluster: {}".format(configuration_item.get("configuration",{}).get("dBClusterIdentifier")))
            #return 'COMPLIANT','Backup of used service detected'
            res_RDS = AWS_RDS_CLIENT.describe_db_clusters(DBClusterIdentifier=configuration_item["configuration"]["dBClusterIdentifier"])
            if( res_RDS.get("DBClusters",[{}])[0].get("MultiAZ") ):
                g.logger.info("RDS Cluster MultiAz: True")
                return 'COMPLIANT','Backup of used service detected'
            else:
                g.logger.info("RDS Cluster MultiAz: False")
                return 'NON_COMPLIANT','A service was detected that has no backup configured'
        else:
            #Instance
            g.logger.info("RDS Instance: {}".format(configuration_item.get("configuration",{}).get("dBInstanceIdentifier")))
            if configuration_item["configuration"]["multiAZ"]:
                return 'COMPLIANT','Redundancy settings have been confirmed'
            else:
                return 'NON_COMPLIANT','Please configure redundancy settings'
    #AutoScaling
    elif configuration_item["resourceType"] == "AWS::AutoScaling::AutoScalingGroup":
        if len(configuration_item["configuration"]["availabilityZones"]) >= 2:
            return 'COMPLIANT','Redundancy settings have been confirmed'
        else:
            return 'NON_COMPLIANT','Please configure redundancy settings'
    #ECS
    elif configuration_item["resourceType"] == "AWS::ECS::Service":
        subnet_IDs = configuration_item["configuration"]["NetworkConfiguration"]["AwsvpcConfiguration"]["Subnets"]
        try:
            subnet_res = AWS_EC2_CLIENT.describe_subnets(SubnetIds=subnet_IDs)
        except Exception as e:
            g.logger.error("Error reason : {}".format(e))
            return "NOT_APPLICABLE","NOT_APPLICABLE"
        for i,subnet in enumerate(subnet_res["Subnets"]):
            if i == 0:
                az.append(subnet["AvailabilityZone"])
            else:
                if subnet["AvailabilityZone"] not in az:
                    az.append(subnet["AvailabilityZone"])
        if len(az) >= 2:
            return 'COMPLIANT','Redundancy settings have been confirmed'
        else:
            return 'NON_COMPLIANT','Please configure redundancy settings'
    #EKS
    elif configuration_item["resourceType"] == "AWS::EKS::Cluster":
        subnet_IDs = configuration_item["configuration"]["ResourcesVpcConfig"]["SubnetIds"]
        try:
            subnet_res = AWS_EC2_CLIENT.describe_subnets(SubnetIds=subnet_IDs)
        except Exception as e:
            g.logger.error("Error reason : {}".format(e))
            return "NOT_APPLICABLE","NOT_APPLICABLE"
        for i,subnet in enumerate(subnet_res["Subnets"]):
            if i == 0:
                az.append(subnet["AvailabilityZone"])
            else:
                if subnet["AvailabilityZone"] not in az:
                    az.append(subnet["AvailabilityZone"])
        if len(az) >= 2:
            return 'COMPLIANT','Redundancy settings have been confirmed'
        else:
            return 'NON_COMPLIANT','Please configure redundancy settings'
    #ElasticBeanstalk
    elif configuration_item["resourceType"] == "AWS::ElasticBeanstalk::Environment":
        subnet_IDs = json.loads(configuration_item["configuration"]["optionSettings"]["aws:ec2:vpc"]["Subnets"]["value"])
        try:
            subnet_res = AWS_EC2_CLIENT.describe_subnets(SubnetIds=subnet_IDs)
        except Exception as e:
            g.logger.error("Error reason : {}".format(e))
            return "NOT_APPLICABLE","NOT_APPLICABLE"
        for i,subnet in enumerate(subnet_res["Subnets"]):
            if i == 0:
                az.append(subnet["AvailabilityZone"])
            else:
                if subnet["AvailabilityZone"] not in az:
                    az.append(subnet["AvailabilityZone"])
        if len(az) >= 2:
            return 'COMPLIANT','Redundancy settings have been confirmed'
        else:
            return 'NON_COMPLIANT','Please configure redundancy settings'
    #Lambda
    elif configuration_item["resourceType"] == "AWS::Lambda::Function":
        if "vpcConfig" in configuration_item["configuration"]:
            subnet_IDs = configuration_item["configuration"]["vpcConfig"]["subnetIds"]
            try:
                subnet_res = AWS_EC2_CLIENT.describe_subnets(SubnetIds=subnet_IDs)
            except Exception as e:
                g.logger.error("Error reason : {}".format(e))
                return "NOT_APPLICABLE","NOT_APPLICABLE"
            for i,subnet in enumerate(subnet_res["Subnets"]):
                if i == 0:
                    az.append(subnet["AvailabilityZone"])
                else:
                    if subnet["AvailabilityZone"] not in az:
                        az.append(subnet["AvailabilityZone"])
            if len(az) >= 2:
                return 'COMPLIANT','Redundancy settings have been confirmed'
            else:
                return 'NON_COMPLIANT','Please configure redundancy settings'
        else:
            return "NOT_APPLICABLE","NOT_APPLICABLE"
    #OpenSearch
    elif configuration_item["resourceType"] == "AWS::OpenSearch::Domain":
        if configuration_item["configuration"]["ClusterConfig"]["ZoneAwarenessConfig"]:
            return 'COMPLIANT','Redundancy settings have been confirmed'
        else:
            return 'NON_COMPLIANT','Please configure redundancy settings'
    #EFS
    elif configuration_item["resourceType"] == "AWS::EFS::FileSystem":
        file_system_id = configuration_item["configuration"]["FileSystemId"]
        try:
            efs_res = AWS_EFS_CLIENT.describe_mount_targets(FileSystemId=file_system_id,MaxItems=100)
        except Exception as e:
            g.logger.error("Error reason : {}".format(e))
            return "NOT_APPLICABLE","NOT_APPLICABLE"
        
        for i,target in enumerate(efs_res["MountTargets"]):
            if i == 0:
                az.append(target["AvailabilityZoneName"])
            else:
                if target["AvailabilityZoneName"] not in az:
                    az.append(target["AvailabilityZoneName"])
        if len(az) >= 2:
            return 'COMPLIANT','Redundancy settings have been confirmed'
        else:
            return 'NON_COMPLIANT','Please configure redundancy settings'
    #RedShift
    elif configuration_item["resourceType"] == "AWS::Redshift::Cluster":
        if configuration_item["configuration"]["endpoint"]["vpcEndpoints"]:
            for i,nif in  enumerate(configuration_item["configuration"]["endpoint"]["vpcEndpoints"][0]["networkInterfaces"]):
                if i == 0:
                    az.append(nif["availabilityZone"])
                else:
                    if nif["availabilityZone"] not in az:
                        az.append(nif["availabilityZone"])
            if len(az) >= 2:
                return 'COMPLIANT','Redundancy settings have been confirmed'
            else:
                return 'NON_COMPLIANT','Please configure redundancy settings'
        else:
            return 'NON_COMPLIANT','Please configure redundancy settings'
        
# e.evaluate_change_notification_compliance ---------------------------------------------------------------------------
