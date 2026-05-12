import botocore
import boto3
import datetime
import json
import logging
import os
from config_common import *
import global_value as g

AWS_RDS_CLIENT          = get_client("rds", None)
AWS_REDSHIFT_CLIENT     = get_client("redshift", None)
AWS_DYNAMO_CLIENT       = get_client("dynamodb", None)
AWS_BACKUP_CLIENT       = get_client("backup", None)

def backup_check(configuration_item, rule_parameters):
    g.logger.info("s.evaluate_change_notification_compliance")
    check_defined(configuration_item, 'configuration_item')
    check_defined(configuration_item['configuration'], 'configuration_item[\'configuration\']')
    if rule_parameters:
        check_defined(rule_parameters, 'rule_parameters')
    g.logger.info("resourceType: {}".format(configuration_item['resourceType']))
    #EC2::Instance
    if configuration_item["resourceType"] == "AWS::EC2::Instance":
        if "imageId" in configuration_item["configuration"]:
            if configuration_item["configuration"]["imageId"]:
                return 'COMPLIANT','Backup of used service detected'

        return 'NON_COMPLIANT','A service was detected that has no backup configured'

    #EBS::Volume
    elif configuration_item["resourceType"] == "AWS::EC2::Volume":
        if "snapshotId" in configuration_item["configuration"]:
            if configuration_item["configuration"]["snapshotId"]:
                return 'COMPLIANT','Backup of used service detected'

        return 'NON_COMPLIANT','A service was detected that has no backup configured'

    #Configイベントにバックアップに関するパラメーターが送られてこず、現状実装が複雑になるため見送り
    #CloudFormation::Stack
    elif configuration_item["resourceType"] == "AWS::CloudFormation::Stack":
        pass

    #DynamoDB
    elif configuration_item["resourceType"] == "AWS::DynamoDB::Table":
        res_Dynamo = AWS_DYNAMO_CLIENT.list_backups(TableName=configuration_item["configuration"]["tableName"])
        if res_Dynamo["BackupSummaries"]:
            return 'COMPLIANT', 'Point-in-time recovery is enabled'
        # BackupSummariesが空またはない場合はPITR設定で再チェック
        pitr_response = AWS_DYNAMO_CLIENT.describe_continuous_backups(TableName=configuration_item["configuration"]["tableName"])
        pitr_desc = pitr_response.get('ContinuousBackupsDescription', {}).get('PointInTimeRecoveryDescription', {})

        if pitr_desc.get('PointInTimeRecoveryStatus') == 'ENABLED':
            return 'COMPLIANT', 'Point-in-time recovery is enabled'
        else:
            # PITR無効なら詳細なバックアップチェックに委譲する
            return _backup_check_for_table(configuration_item, rule_parameters)
            # return 'NON_COMPLIANT','A service was detected that has no backup configured'
        
    

    #RedShift
    elif configuration_item["resourceType"] == "AWS::Redshift::Cluster":
        res_RedShift = AWS_REDSHIFT_CLIENT.describe_cluster_snapshots(ClusterIdentifier=configuration_item["configuration"]["clusterIdentifier"])
        if res_RedShift["Snapshots"]:
            return 'COMPLIANT','Backup of used service detected'
        else:
            return 'NON_COMPLIANT','A service was detected that has no backup configured'

    #EFS
    elif configuration_item["resourceType"] == "AWS::EFS::FileSystem":
        if "BackupPolicy" in configuration_item["configuration"]:
            if configuration_item["configuration"]["BackupPolicy"]["Status"] == "ENABLED":
                return 'COMPLIANT','Backup of used service detected'
            else:
                return 'NON_COMPLIANT','A service was detected that has no backup configured'

    #RDS::Instance
    elif configuration_item["resourceType"] == "AWS::RDS::DBInstance":
        if( configuration_item.get("configuration",{}).get("dBClusterIdentifier") ):
            #Part of Cluster
            g.logger.info("RDS Cluster: {}".format(configuration_item.get("configuration",{}).get("dBClusterIdentifier")))
            res_RDS = AWS_RDS_CLIENT.describe_db_cluster_snapshots(DBClusterIdentifier=configuration_item["configuration"]["dBClusterIdentifier"])
            if res_RDS["DBClusterSnapshots"]:
                g.logger.info("RDS Cluster Snapshot Count: {}".format(len(res_RDS.get("DBClusterSnapshots",[]))))
                return 'COMPLIANT','Backup of used service detected'
            else:
                return 'NON_COMPLIANT','A service was detected that has no backup configured'
        else:
            #Instance
            g.logger.info("RDS Instance: {}".format(configuration_item.get("configuration",{}).get("dBInstanceIdentifier")))
            res_RDS = AWS_RDS_CLIENT.describe_db_snapshots(DBInstanceIdentifier=configuration_item["configuration"]["dBInstanceIdentifier"])
            if res_RDS["DBSnapshots"]:
                g.logger.info("RDS Instance Snapshot Count: {}".format(len(res_RDS.get("DBSnapshots",[]))))
                return 'COMPLIANT','Backup of used service detected'
            else:
                return 'NON_COMPLIANT','A service was detected that has no backup configured'

    return "NOT_APPLICABLE","NOT_APPLICABLE"

# 定期実行用関数
def backup_check_schedule(configuration_item, rule_parameters):
    dynamodb_client = boto3.client('dynamodb')
    paginator = dynamodb_client.get_paginator('list_tables')

    eval_results = []
    for page in paginator.paginate():
        for table_name in page.get('TableNames', []):
            # テーブル単位でチェック実行
            temp_conf_item = {
                'resourceType': 'AWS::DynamoDB::Table',
                'resourceName': table_name,
                'resourceId': table_name,
                'configurationItemCaptureTime': datetime.datetime.utcnow().replace(tzinfo=datetime.timezone.utc).isoformat()
            }

            compliance, annotation = _backup_check_for_table(temp_conf_item, rule_parameters)
            # annotation = f"{table_name}: {compliance}"

            eval_results.append({
            'ComplianceResourceType': 'AWS::DynamoDB::Table',
            'ComplianceResourceId': table_name,
            'ComplianceType': compliance,
            'Annotation': annotation,
            'OrderingTimestamp': temp_conf_item['configurationItemCaptureTime']
        })

    return eval_results


def _backup_check_for_table(configuration_item, rule_parameters):
    """
    table単体に対するバックアップチェックの実本処理（既存ロジックを移設）
    """
    resource_type = configuration_item.get('resourceType')
    if resource_type != 'AWS::DynamoDB::Table':
        return 'NOT_APPLICABLE'

    table_name = configuration_item.get('resourceName') or configuration_item.get('resourceId')
    if not table_name:
        g.logger.info("resourceName/resourceId が取得できません")
        return 'NON_COMPLIANT','A service was detected that has no backup configured'

    try:
        backups_response = AWS_DYNAMO_CLIENT.list_backups(TableName=table_name)
        if 'BackupSummaries' in backups_response:
            for backup in backups_response['BackupSummaries']:
                if backup.get('BackupType') == 'ON_DEMAND':
                    return 'COMPLIANT','On-demand Backup  of used service detected'

        pitr_response = AWS_DYNAMO_CLIENT.describe_continuous_backups(TableName=table_name)
        pitr_desc = pitr_response.get('ContinuousBackupsDescription', {}).get('PointInTimeRecoveryDescription', {})
        if pitr_desc.get('PointInTimeRecoveryStatus') == 'ENABLED':
            return 'COMPLIANT','Point-in-time recovery is enabled'

        # AWS Backupによるリカバリーポイント確認
        sts_client = boto3.client('sts')
        account_id = sts_client.get_caller_identity()['Account']
        region = boto3.Session().region_name
        table_arn = f"arn:aws:dynamodb:{region}:{account_id}:table/{table_name}"

        next_token = None
        while True:
            if next_token:
                resp = AWS_BACKUP_CLIENT.list_recovery_points_by_resource(ResourceArn=table_arn, NextToken=next_token)
            else:
                resp = AWS_BACKUP_CLIENT.list_recovery_points_by_resource(ResourceArn=table_arn)

            if resp.get('RecoveryPoints'):
                return 'COMPLIANT','AWS Backup RecoveryPoints  of used service detected'

            next_token = resp.get('NextToken')
            if not next_token:
                break

        return 'NON_COMPLIANT','A service was detected that has no backup configured'

    except botocore.exceptions.ClientError as e:
        error_code = e.response['Error']['Code']
        if error_code == 'TableNotFoundException':
            g.logger.error(f"Table not found: {table_name} ({error_code})")
        else:
            g.logger.error(f"Error retrieving backup data for DynamoDB table {table_name}: {e}", exc_info=True)
        return 'NON_COMPLIANT','A service was detected that has no backup configured'