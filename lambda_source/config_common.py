import boto3
import json
import datetime
import logging
import global_value as g

g.RETRY_MAX         = 3
g.ASSUME_ROLE_MODE  = False

# CONFIG COMMON FUNCTIONS =============================================================================================
def get_client(service, event):
    """Return the service boto client. It should be used instead of directly calling the client.
    Keyword arguments:
    service -- the service name used for calling the boto.client()
    event -- the event variable given in the lambda handler
    """
    if not  g.ASSUME_ROLE_MODE:
        return boto3.client(service)
    credentials = get_assume_role_credentials(event["executionRoleArn"])
    return boto3.client(service, aws_access_key_id=credentials['AccessKeyId'],
                        aws_secret_access_key=credentials['SecretAccessKey'],
                        aws_session_token=credentials['SessionToken']
                       )

# Helper function used to validate input
def check_defined(reference, reference_name):
    if not reference:
        raise Exception('Error: ', reference_name, 'is not defined')
    return reference

# Check whether the message is OversizedConfigurationItemChangeNotification or not
def is_oversized_changed_notification(message_type):
    check_defined(message_type, 'messageType')
    return message_type == 'OversizedConfigurationItemChangeNotification'

# Get configurationItem using getResourceConfigHistory API
# in case of OversizedConfigurationItemChangeNotification
def get_configuration(resource_type, resource_id, configuration_capture_time):
    AWS_CONFIG_CLIENT   = get_client('config', g.event)
    result = AWS_CONFIG_CLIENT.get_resource_config_history(
        resourceType=resource_type,
        resourceId=resource_id,
        laterTime=configuration_capture_time,
        limit=1)
    configurationItem = result['configurationItems'][0]
    return convert_api_configuration(configurationItem)

# Convert from the API model to the original invocation model
def convert_api_configuration(configurationItem):
    for k, v in configurationItem.items():
        if isinstance(v, datetime.datetime):
            configurationItem[k] = str(v)
    configurationItem['awsAccountId'] = configurationItem['accountId']
    configurationItem['ARN'] = configurationItem['arn']
    configurationItem['configurationStateMd5Hash'] = configurationItem['configurationItemMD5Hash']
    configurationItem['configurationItemVersion'] = configurationItem['version']
    configurationItem['configuration'] = json.loads(configurationItem['configuration'])
    if 'relationships' in configurationItem:
        for i in range(len(configurationItem['relationships'])):
            configurationItem['relationships'][i]['name'] = configurationItem['relationships'][i]['relationshipName']
    return configurationItem

# Based on the type of message get the configuration item
# either from configurationItem in the invoking event
# or using the getResourceConfigHistory API in getConfiguration function.
def get_configuration_item(invokingEvent):
    check_defined(invokingEvent, 'invokingEvent')
    if is_oversized_changed_notification(invokingEvent['messageType']):
        configurationItemSummary = check_defined(invokingEvent['configurationItemSummary'], 'configurationItemSummary')
        return get_configuration(configurationItemSummary['resourceType'], configurationItemSummary['resourceId'], configurationItemSummary['configurationItemCaptureTime'])
    else:
        if not invokingEvent.get("configurationItem", None):
            return None
        else:
            return check_defined(invokingEvent['configurationItem'], 'configurationItem')

# Check whether the resource has been deleted. If it has, then the evaluation is unnecessary.
def is_applicable(configurationItem, event):
    try:
        check_defined(configurationItem, 'configurationItem')
        check_defined(event, 'event')
    except:
        g.logger.info("check_defined(configurationItem/event) failed. Setting Compliance Status to NOT_APPLICABLE.")
        return True
    status = configurationItem['configurationItemStatus']
    eventLeftScope = event['eventLeftScope']
    if status == 'ResourceDeleted':
        g.logger.info("Resource Deleted, setting Compliance Status to NOT_APPLICABLE.")
    return (status == 'OK' or status == 'ResourceDiscovered') and not eventLeftScope

# 指定したIAMロールARNを引き受けて一時認証情報を取得する関数
def get_assume_role_credentials(role_arn):
    sts_client = boto3.client('sts')
    try:
        assume_role_response = sts_client.assume_role(RoleArn=role_arn, RoleSessionName="configLambdaExecution")
        return assume_role_response['Credentials']
    except botocore.exceptions.ClientError as ex:
        # Scrub error message for any internal account info leaks
        if 'AccessDenied' in ex.response['Error']['Code']:
            ex.response['Error']['Message'] = "AWS Config does not have permission to assume the IAM role."
        else:
            ex.response['Error']['Message'] = "InternalError"
            ex.response['Error']['Code'] = "InternalError"
        raise ex

def reportConfig(event, invoking_event, compliance_value, annotation):
    g.logger.info("s.reportConfig")
    AWS_CONFIG_CLIENT   = get_client('config', event)
    counter = 0

    while True:
        try:
            response = AWS_CONFIG_CLIENT.put_evaluations(
               Evaluations=[
                   {
                       'ComplianceResourceType': invoking_event['configurationItem']['resourceType'],
                       'ComplianceResourceId': invoking_event['configurationItem']['resourceId'],
                       'ComplianceType': compliance_value,
                       'Annotation': annotation,
                       'OrderingTimestamp': invoking_event['configurationItem']['configurationItemCaptureTime']
                   },
               ],
               ResultToken=event['resultToken'])
        except Exception as e:
            errorDetail = e
            counter += 1
            g.logger.error("p.reportConfig:put_evaluations Failed.\n Detail: {}".format(errorDetail))
            if( counter >=  g.RETRY_MAX ):
                g.logger.error("p.reportConfig: Retry limit({}) reached. Failed Report.".format( g.RETRY_MAX))
                response    = None
                break
            else:
                g.logger.error("p.reportConfig: Retry({}/{})".format(counter,  g.RETRY_MAX))
        else:
            break
    g.logger.info("e.reportConfig")
    return response

# s.replace_ComplianceResourceId --------------------------------------------------------------------------------------
def replace_ComplianceResourceId(configuration_item):
    g.logger.info("s.replace_ComplianceResourceId")
    check_defined(configuration_item,'configuration_item')
    if configuration_item["resourceType"] == "AWS::ApiGateway::Stage":
        # ApiGateway Stageの場合はrelationshipsの1件目のresourceIdを代わりに利用
        ComplianceResourceId = configuration_item["relationships"][0]["resourceId"]
        resource_type = configuration_item["relationships"][0]["resourceType"]
    else:
        ComplianceResourceId = configuration_item["resourceId"]
        resource_type = configuration_item["resourceType"]
    return ComplianceResourceId,resource_type
# e.replace_ComplianceResourceId --------------------------------------------------------------------------------------

# CONFIG COMMON FUNCTIONS =============================================================================================

DEFAULT_RESOURCE_TYPE = 'AWS::::Account'
def build_evaluation(resource_id, compliance_type, event, resource_type=DEFAULT_RESOURCE_TYPE, annotation=None):
    eval_cc = {}
    if annotation:
        eval_cc['Annotation'] = annotation
    eval_cc['ComplianceResourceType'] = resource_type
    eval_cc['ComplianceResourceId'] = resource_id
    eval_cc['ComplianceType'] = compliance_type
    # 採番用の時刻はinvokingEventのnotificationCreationTimeをISO文字列で利用
    eval_cc['OrderingTimestamp'] = str(json.loads(event['invokingEvent'])['notificationCreationTime'])
    return eval_cc

# 指定のリソースID,タイプから簡易的なinvokingEvent辞書を作成する関数
def build_invoking_event(event, resource_id, resource_type=DEFAULT_RESOURCE_TYPE):

    invoking_event_data                                                         = {}
    invoking_event_data['configurationItem']                                    = {}
    invoking_event_data['configurationItem']['resourceType']                    = resource_type
    invoking_event_data['configurationItem']['resourceId']                      = resource_id
# 2025/07/23 追加修正
    try:
        # event に 'invokingEvent' があり、notificationCreationTime が取れれば使う
        if 'invokingEvent' in event:
            orig_invoking = json.loads(event['invokingEvent'])
            notification_time = orig_invoking.get('notificationCreationTime')
            if notification_time is None:
                raise ValueError("notificationCreationTime is missing in invokingEvent")
        else:
            raise KeyError("invokingEvent is missing in event")

    except Exception as e:
        # 取得できなければ現在のUTC日時をISO8601で使う
        g.logger.warning(f"build_invoking_event: invokingEvent parse failed: {e}. Use current UTC time.")
        notification_time = datetime.datetime.utcnow().replace(tzinfo=datetime.timezone.utc).isoformat()

    invoking_event_data['configurationItem']['configurationItemCaptureTime'] = notification_time

    return invoking_event_data


# 複数の評価結果リストをput_evaluations APIで分割、制限して送信する関数 
def batch_put_evaluations(config_client, evaluations, result_token):
    MAX_COMP_RESOURCE_ID_LEN = 100
    MAX_ANNOTATION_LEN = 256
    MAX_BATCH_SIZE = 100

    # 1. evaluations リスト内の評価項目を制約に合うように修正
    safe_evaluations = []
    for ev in evaluations:
        ev_copy = ev.copy()

        crid = ev_copy.get('ComplianceResourceId', '')
        if len(crid) > MAX_COMP_RESOURCE_ID_LEN:
            g.logger.warning(f"ComplianceResourceId長すぎ({len(crid)}文字)：先頭100文字に切り詰めます。元: {crid}")
            ev_copy['ComplianceResourceId'] = crid[:MAX_COMP_RESOURCE_ID_LEN]

        annotation = ev_copy.get('Annotation', '')
        if len(annotation) > MAX_ANNOTATION_LEN:
            g.logger.warning(f"Annotation長すぎ({len(annotation)}文字)：先頭256文字に切り詰めます。")
            ev_copy['Annotation'] = annotation[:MAX_ANNOTATION_LEN]

        safe_evaluations.append(ev_copy)

    # 2. safe_evaluations を100件ずつに分割し複数回呼び出す
    for i in range(0, len(safe_evaluations), MAX_BATCH_SIZE):
        batch = safe_evaluations[i:i+MAX_BATCH_SIZE]
        try:
            config_client.put_evaluations(
                Evaluations=batch,
                ResultToken=result_token
            )
            g.logger.info(f"Sent {len(batch)} evaluations in one call")
        except Exception as e:
            g.logger.error(f"put_evaluations failed: {e}")

# =================================================================================
# Configの全ルールを取得し、指定prefixで始まるルール名を見つけて返す関数 2025/10/09 追加
def find_full_config_rule_name(config_client, short_name_prefix):
    
    paginator = config_client.get_paginator('describe_config_rules')
    for page in paginator.paginate():
        for rule in page['ConfigRules']:
            rule_name = rule.get('ConfigRuleName', '')
            if rule_name.startswith(short_name_prefix):
                return rule_name
    return None

# Configに記録済みのIAMユーザーのうち、現行IAMに存在しないユーザーを検出し削除ユーザーに対しNOT_APPLICABLE評価で返す関数
def report_deleted_users(config_client, event, rule_name):
    iam_client = boto3.client('iam')
    evaluations = []

    # Configから過去評価ユーザー一覧取得（Pagination対応）
    paginator = config_client.get_paginator('get_compliance_details_by_config_rule')
    detected_users = set()

    for page in paginator.paginate(ConfigRuleName=rule_name, ComplianceTypes=['COMPLIANT','NON_COMPLIANT','NOT_APPLICABLE']):
        evaluations_page = page.get('EvaluationResults', [])
        # g.logger.info(f"evaluations_page: {evaluations_page}")
        for evaluation_result in evaluations_page:
            ev = evaluation_result.get('EvaluationResultIdentifier', {})
            compliance_resource_id = ev.get('EvaluationResultQualifier', {}).get('ResourceId')
            compliance_resource_type = ev.get('EvaluationResultQualifier', {}).get('ResourceType')
            # IAMユーザータイプであればdetected_usersに登録
            if compliance_resource_type == 'AWS::IAM::User' and compliance_resource_id:
                detected_users.add(compliance_resource_id)

    g.logger.info(f"Configに記録されているIAMユーザー検知数: {len(detected_users)}")
    
    # 現IAMユーザー一覧取得
    current_users = set()
    paginator = iam_client.get_paginator('list_users')
    for page in paginator.paginate():
        for user in page['Users']:
            username = user['UserName']
            current_users.add(username)

    g.logger.info(f"現IAMユーザー数: {len(current_users)}")

    # 削除ユーザー = Config検出済みだが現ユーザーに存在しない
    deleted_users = detected_users - current_users
    g.logger.info(f"削除ユーザー数: {len(deleted_users)}")

    # NOT_APPLICABLE評価を作成しまとめて送信(削除ユーザー分)
    now = datetime.datetime.utcnow().replace(tzinfo=datetime.timezone.utc)
    result_token = event.get('resultToken')

    for username in deleted_users:
        evaluation = {
            'ComplianceResourceType': 'AWS::IAM::User',
            'ComplianceResourceId': username,
            'ComplianceType': 'NOT_APPLICABLE',
            'Annotation': f"IAM User {username} no longer exists and is marked as NOT_APPLICABLE.",
            'OrderingTimestamp': now
        }
        evaluations.append(evaluation)

    if evaluations:
        try:
            # 25件ずつPUT
            chunk_size = 25
            for i in range(0, len(evaluations), chunk_size):
                batch = evaluations[i:i+chunk_size]
                config_client.put_evaluations(
                    Evaluations=batch,
                    ResultToken=result_token
                )
            g.logger.info(f"DeletedユーザーのNOT_APPLICABLE評価結果送信 完了: {len(evaluations)} 件")
        except Exception as e:
            g.logger.error(f"削除ユーザー評価の送信エラー: {e}")
    else:
        g.logger.info("削除ユーザーなし。評価送信不要。")