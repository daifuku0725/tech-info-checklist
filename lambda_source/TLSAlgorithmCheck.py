import boto3
import json
import datetime
import logging
from config_common import *
import global_value as g

ACM_CLIENT  = get_client("acm", None)

#9.3.1.0---------------------------------
def certificateCheck(certificateArn, vulnerKeyTypes):
    g.logger.info("s.Certificate Protocol Check:{}".format(certificateArn))
    domainName  = None
    try:
        ACM_CLIENT2 = boto3.client("acm", region_name=certificateArn.split(":")[3])
    except Exception as e:
        g.logger.error("ACM Client Create Failed.Return Failed Route.")
        g.logger.info("e.Certificate Protocol Check:{}(return: {})".format(certificateArn, domainName))
        return "証明書のアルゴリズム判定処理に失敗しました: {}".format(certificateArn)
    else:
        g.logger.info("AWS ACM Client({}) Create Success.".format(certificateArn.split(":")[3]))

    res = ACM_CLIENT2.list_certificates(
        CertificateStatuses=["ISSUED"],
        Includes={"keyTypes": vulnerKeyTypes}
    )
    
    CertificatesList    = res.get("CertificateSummaryList", [])
    if( 0 < len(CertificatesList) ):
        g.logger.info("CertificateSummaryList: {}".format(CertificatesList))
        for cert in CertificatesList:
            if( certificateArn == cert.get("CertificateArn", "") ):
                g.logger.info("Vulner [{}]".format(certificateArn))
                domainName  = cert.get("DomainName", "Unexpected")
                break
        if not domainName:
            g.logger.info("Allowed [{}]".format(certificateArn))
    g.logger.info("e.Certificate Protocol Check:{}(return: {})".format(certificateArn, domainName))
    return domainName

def elbListerCheck(configuration_item, rule_parameters):
    g.logger.info("s.ELB Listener Check")
    compliance_value    = "NOT_APPLICABLE"
    allowedPolicyB      = rule_parameters.get("ELBListenerPolicyLvB", None)
    if not allowedPolicyB:
        g.logger.info("Parameter {} is not found.Set Default.".format("ELBListenerPolicyLvB"))
        allowedPolicyB = ["ELBSecurityPolicy-TLS13-1-2-2021-06","ELBSecurityPolicy-TLS13-1-2-Res-2021-06","ELBSecurityPolicy-TLS13-1-2-Ext1-2021-06","ELBSecurityPolicy-TLS13-1-2-FIPS-2023-04","ELBSecurityPolicy-TLS13-1-2-Res-FIPS-2023-04","ELBSecurityPolicy-TLS13-1-2-Ext1-FIPS-2023-04","ELBSecurityPolicy-FS-1-2-Res-2020-10","ELBSecurityPolicy-FS-1-2-Res-2019-08","ELBSecurityPolicy-TLS-1-2-2017-01"]
    allowedPolicyC      = rule_parameters.get("ELBListenerPolicyLvC", None)
    if not allowedPolicyC:
        g.logger.info("Parameter {} is not found.Set Default.".format("ELBListenerPolicyLvC"))
        allowedPolicyC = ["ELBSecurityPolicy-TLS13-1-3-2021-06","ELBSecurityPolicy-TLS13-1-3-FIPS-2023-04"]
    try:
        allowedPolicyB = allowedPolicyB.strip("[]").split(",")
        allowedPolicyC = allowedPolicyC.strip("[]").split(",")
    except Exception as e:
        g.logger.info("Unexpected ELBListenerPolicy Value. Set Fixed Value")
        allowedPolicyB = ["ELBSecurityPolicy-TLS13-1-2-2021-06","ELBSecurityPolicy-TLS13-1-2-Res-2021-06","ELBSecurityPolicy-TLS13-1-2-Ext1-2021-06","ELBSecurityPolicy-TLS13-1-2-FIPS-2023-04","ELBSecurityPolicy-TLS13-1-2-Res-FIPS-2023-04","ELBSecurityPolicy-TLS13-1-2-Ext1-FIPS-2023-04","ELBSecurityPolicy-FS-1-2-Res-2020-10","ELBSecurityPolicy-FS-1-2-Res-2019-08","ELBSecurityPolicy-TLS-1-2-2017-01"]
        allowedPolicyC = ["ELBSecurityPolicy-TLS13-1-3-2021-06","ELBSecurityPolicy-TLS13-1-3-FIPS-2023-04"]
    
    vulnerKeyTypes      = rule_parameters.get("vulnerCAAlgorithms", None)
    if not vulnerKeyTypes: vulnerKeyTypes = ["RSA_1024", "RSA_2048"]
    try:
        vulnerKeyTypes = vulnerKeyTypes.strip("[]").split(",")
    except Exception as e:
        g.logger.info("Unexpected CertificatesAlgorithms Value. Set Fixed Value")
        vulnerKeyTypes = ["RSA_1024", "RSA_2048"]
    listenerProtocol    = configuration_item.get("configuration", {}).get("Protocol",{})
    vulnerDomains       = []
    if( "HTTPS" == listenerProtocol or "TLS" == listenerProtocol ):
        listenerPolicy  = configuration_item.get("configuration", {}).get("SslPolicy",{})
        if( listenerPolicy in allowedPolicyC ):
            g.logger.info("危殆化した暗号化アルゴリズムを利用するポリシーが設定されていないため準拠で報告します")
            compliance_value    = "COMPLIANT"
            annotation          = "危殆化した暗号化アルゴリズムを利用していません"
        elif( listenerPolicy in allowedPolicyB ):
            certificatesList    = configuration_item.get("configuration", {}).get("Certificates",[])
            if( 0 == len(certificatesList) ):
                g.logger.error("ELBに紐付く証明書情報が取得できなかったため準拠で報告します。")
                compliance_value    = "COMPLIANT"
                annotation          = "ELBに紐付く証明書情報が取得できませんでした"
            else:
                g.logger.info(certificatesList)
                for certificateData in certificatesList:
                    certArn = certificateData.get("CertificateArn", None)
                    if( certArn ):
                        res = certificateCheck(certArn, vulnerKeyTypes)
                        if( res ):
                            vulnerDomains.append(res)
                    else:
                        g.logger.error("証明書のARNが取得できませんでした。スキップします。[{}]".format(certificateData))
                        continue
                if( 0 < len(vulnerDomains) ):
                    compliance_value    = "NON_COMPLIANT"
                    annotation          = "危殆化した暗号化アルゴリズムで作成された証明書が含まれています:{}".format(vulnerDomains)
                    g.logger.info("{} 非準拠で報告します。".format(annotation))
                else:
                    compliance_value    = "COMPLIANT"
                    annotation          = "危殆化した暗号化アルゴリズムが利用できるポリシーが設定されていますが危殆化した暗号化アルゴリズムで作成された証明書を利用していません。"
                    g.logger.info("{} 準拠で報告します。".format(annotation))
        else:
            compliance_value    = "NON_COMPLIANT"
            annotation          = "危殆化した暗号化アルゴリズムが利用できるポリシーが設定されています。(証明書のアルゴリズムと組み合わせても危殆化に該当します)"
            g.logger.info("{} 非準拠で報告します。".format(annotation))


    else:
        g.logger.info("チェック対象外プロトコルのため対象外として報告します")
        compliance_value    = "NOT_APPLICABLE"
        annotation          = "暗号化アルゴリズムチェック対象プロトコルのリスナーではありません"

    g.logger.info("e.ELB Listener Check")
    return compliance_value,annotation

def cloudfrontCheck(configuration_item, rule_parameters):
    g.logger.info("s.cloudfront Check")
    compliance_value    = "NOT_APPLICABLE"
    g.logger.info("rule_parameters: {}".format(rule_parameters))
    allowedPolicyC      = rule_parameters.get("CloudFrontPolicyLvC", None)
    if not allowedPolicyC: allowedPolicyC = []
    allowedPolicyB      = rule_parameters.get("CloudFrontPolicyLvB", None)
    if not allowedPolicyB: allowedPolicyB = ["TLSv1.2_2018","TLSv1.2_2019","TLSv1.2_2021"]
    #Allowed values: SSLv3 | TLSv1 | TLSv1.1_2016 | TLSv1.2_2018 | TLSv1.2_2019 | TLSv1.2_2021 | TLSv1_2016
    try:
        allowedPolicyC = allowedPolicyC.strip("[]").split(",")
        allowedPolicyB = allowedPolicyB.strip("[]").split(",")
    except Exception as e:
        g.logger.info("Unexpected CloudFrontPolicy Value. Set Fixed Value")
        allowedPolicyC = []
        allowedPolicyB = ["TLSv1.2_2018","TLSv1.2_2019","TLSv1.2_2021"]
    
    vulnerKeyTypes      = rule_parameters.get("vulnerCAAlgorithms", None)
    if not vulnerKeyTypes: vulnerKeyTypes = ["RSA_1024", "RSA_2048"]
    try:
        vulnerKeyTypes = vulnerKeyTypes.strip("[]").split(",")
    except Exception as e:
        g.logger.info("Unexpected CertificatesAlgorithms Value. Set Fixed Value")
        vulnerKeyTypes = ["RSA_1024", "RSA_2048",]

    TLSProtocol     = configuration_item.get("configuration", {}).get("distributionConfig", {}).get("viewerCertificate", {}).get("minimumProtocolVersion", {})
    #危殆化した暗号アルゴリズムを利用しないセキュリティポリシーが設定されている場合
    if( TLSProtocol in allowedPolicyC ):
        #MinimumProtocolVersionにTLS1.3のみ利用する設定が無いため一律で証明書チェックの処理へ進む
        g.logger.info("minimumProtocolVersion: {})".format(TLSProtocol))
        compliance_value    = "COMPLIANT"
        annotation          = "危殆化した暗号化アルゴリズムを利用していません"
        g.logger.info("{} 準拠で報告します。".format(annotation))
    
    #危殆化した暗号アルゴリズムが利用可能なセキュリティポリシーだが証明書との組み合わせで危殆化しなくなる場合
    elif( TLSProtocol in allowedPolicyB ):
        CFDefaultCert   = configuration_item.get("configuration", {}).get("distributionConfig", {}).get("viewerCertificate", {}).get("cloudFrontDefaultCertificate", "false")
        if( "true" == CFDefaultCert ):
            compliance_value    = "NON_COMPLIANT"
            annotation          = "CloudFrontデフォルト証明書を利用する設定のため暗号方式が特定できません。"
            g.logger.info("{} 非準拠で報告します。".format(annotation))
        else:
            certSource      = configuration_item.get("configuration", {}).get("distributionConfig", {}).get("viewerCertificate", {}).get("certificateSource", None)
            if( "iam" == certSource ):
                compliance_value    = "NON_COMPLIANT"
                annotation          = "IAM管理証明書を利用する設定のため暗号方式が特定できません。"
                g.logger.info("{} 非準拠で報告します。".format(annotation))
            elif( "acm" == certSource ):
                certArn             = configuration_item.get("configuration", {}).get("distributionConfig", {}).get("viewerCertificate", {}).get("acmCertificateArn", None)
                if( certArn ):
                    res = certificateCheck(certArn, vulnerKeyTypes)
                    if( res ):
                        compliance_value    = "NON_COMPLIANT"
                        annotation          = "危殆化した暗号化アルゴリズムで作成された証明書が含まれています:{}".format(res)
                        g.logger.info("{} 非準拠で報告します。".format(annotation))
                    else:
                        compliance_value    = "COMPLIANT"
                        annotation          = "危殆化した暗号化アルゴリズムが利用できるポリシーが設定されていますが危殆化した暗号化アルゴリズムで作成された証明書を利用していません。"
                        g.logger.info("{} 準拠で報告します。".format(annotation))
                else:
                    compliance_value = "NOT_APPLICABLE"
                    annotation = "証明書のARNが取得できませんでした。[{}]".format(configuration_item.get("configuration", {}).get("distributionConfig", {}).get("viewerCertificate", {}))
                    g.logger.error("{} 対象外で報告します。".format(annotation))
            elif( "cloudfront" == certSource ):
                compliance_value    = "NON_COMPLIANT"
                annotation          = "CloudFrontデフォルト証明書を利用する設定のため暗号方式が特定できません。"
                g.logger.info("{} 暗号方式を制御できないため非準拠で報告します。".format(annotation))
            else:
                g.logger.info("Unexpected Certificate Source Type: {}".format(certSource))
    #証明書との組み合わせでも危殆化した暗号アルゴリズムが利用できるセキュリティポリシーの場合
    else:
        compliance_value    = "NON_COMPLIANT"
        annotation          = "危殆化した暗号化アルゴリズムが利用できるポリシーが設定されています。(証明書のアルゴリズムと組み合わせても危殆化に該当します)"
        g.logger.info("{} 非準拠で報告します。".format(annotation))

    g.logger.info("e.cloudfront Check")
    return compliance_value,annotation

def apiGatewayCheck(configuration_item, rule_parameters, api_type):
    g.logger.info("s.api gateway Check type: {}".format(api_type))
    #HTTPはRegional, RestはPrivate, Regional, Edge, WebSocはReginal。
    compliance_value    = "NOT_APPLICABLE"
    allowedPolicyC      = rule_parameters.get("APIGatewayPolicyLvC", None)
    if not allowedPolicyC: allowedPolicyC = []
    allowedPolicyB      = rule_parameters.get("APIGatewayPolicyLvB", None)
    if not allowedPolicyB: allowedPolicyB = ["TLS_1_2"]
    try:
        allowedPolicyC = allowedPolicyC.strip("[]").split(",")
        allowedPolicyB = allowedPolicyB.strip("[]").split(",")
    except Exception as e:
        g.logger.info("Unexpected CloudFrontPolicy Value. Set Fixed Value")
        allowedPolicyC = []
        allowedPolicyB = ["TLS_1_2"]
    annotation          = "NOT_APPLICABLE"
    customFlag          = False
    allowedDomains      = ""
    apigConfiguration   = configuration_item.get("configuration", None)
    if not apigConfiguration:
        g.logger.error("パラメーターからAPI Gatewayの設定情報が取得できませんでした。非準拠で報告します。")
        g.logger.info("e.api gateway Check type: {}".format(api_type))
        return "NON_COMPLIANT", "パラメーターからAPI Gatewayの設定情報が取得できませんでした。再評価を試してください。"
    #---
    apiName = apigConfiguration.get("name")
    apiID   = apigConfiguration.get("id") if api_type == "REST" else apigConfiguration.get("apiId")
    apiType = apigConfiguration.get("endpointConfiguration", {}).get("types",[None])[0] if api_type == "REST" else apigConfiguration.get("protocolType")
    endType = apiType if api_type == "REST" else "REGIONAL"
    g.logger.info("[{}({})] APIType: {}, EndpointType: {}".format(apiName, apiID, apiType, endType))
    #---
    #Private APIG Gatewayは対象外
    if( "PRIVATE" == apiType ):
        compliance_value    = "NOT_APPLICABLE"
        annotation          = "{}({})はプライベートREST APIです。".format(apiName, apiID)
        g.logger.info("{} 対象外で報告します。".format(annotation))
        g.logger.info("e.api gateway Check type: {}".format(api_type))
        return compliance_value, annotation
    #---
    vulnerKeyTypes      = rule_parameters.get("vulnerCAAlgorithms", None)
    if not vulnerKeyTypes: vulnerKeyTypes = ["RSA_1024", "RSA_2048"]
    try:
        vulnerKeyTypes = vulnerKeyTypes.strip("[]").split(",")
    except Exception as e:
        g.logger.info("Unexpected Value. Set Fixed Value")
        vulnerKeyTypes = ["RSA_1024", "RSA_2048"]
    #---
    # 1. get-domain-namesでカスタムドメイン一覧を取得
    # 2. カスタムドメインに紐付く証明書をチェック
    # 3. get-api-mappingsでカスタムドメインをパラメーターに値を取得
    # 4. Configから渡されるパラメーター「resourceId(ARN)」と３で取得したApiIdを比較
    APIG2_CLIENT    = boto3.client("apigatewayv2")

    #カスタムドメイン一覧取得
    try:
        res = APIG2_CLIENT.get_domain_names()
    except Exception as e:
        g.logger.error("get_domain_names Error: {}".format(e))
        compliance_value    = "NON_COMPLIANT"
        annotation          = "チェック処理に失敗しました。再評価を試してください。:get_domain_names: {}".format(e)
        g.logger.info("e.api gateway Check type: {}".format(api_type))
        return compliance_value, annotation
    domainItems = res.get("Items", [])
    nextToken   = res.get("NextToken", None)

    g.logger.info("CustomDomainItems: {}".format(domainItems))
    #カスタムドメインごとに処理
    for i in domainItems:
        domainName  = i.get("DomainName")
        if not domainName:
            g.logger.info("DomainName Get Failed.")
            continue
        g.logger.info("[{}]Processing...".format(domainName))
        
        #カスタムドメインに紐付くAPI情報取得
        try:
            mapRes  = APIG2_CLIENT.get_api_mappings(
                DomainName=domainName
            )
        except Exception as e:
            #紐付け無しはエラーになる
            g.logger.error("get_api_mappings Error: {}".format(e))
            continue

        mapItems    = mapRes.get("Items", [])
        for mapItem in mapItems:
            g.logger.info("Target[{}]:Item[{}]".format(apiID, mapItem.get("ApiId")))
            if( apiID != mapItem.get("ApiId") ):
                continue
            else:
                #マッチした場合
                annotation      = "カスタムドメインを利用する設定です。{}".format(domainName)
                customFlag      = True
                g.logger.info(annotation)
                break
        else:
            #g.logger.info("mapItems Loop Else")
            g.logger.info("APIID:{}は{}にマッピングされていません。Continue.".format(apiID, domainName))
            continue
        
        if not customFlag:
        #else:
            g.logger.info("mapItems Loop else")
            compliance_value    = "NON_COMPLIANT"
            annotation          = "APIGatewayデフォルト証明書を利用する設定のため暗号方式が特定できません。"
            continue

        domainConfigs   = i.get("DomainNameConfigurations")
        #カスタムドメインにはリージョンとエッジ最適化の2つ登録できるためチェックして処理
        for j in domainConfigs:
            #無効なカスタムドメインはスキップ
            if( "AVAILABLE" != j.get("DomainNameStatus") ):
                g.logger.info("DomainStatus is Not Available: {}".format(j))
                continue
            #エンドポイントの種別がAPIと異なる場合はスキップ
            if( endType != j.get("EndpointType") ):
                g.logger.info("EndpointType Unmatch.Expect:{}/Value:{}".format(endType, j.get("EndpointType")))
                continue
            certArn = j.get("CertificateArn")
            #ARNの取得ができなかった場合はスキップ
            if not certArn:
                g.logger.error("CertificateArn NotFound.: {}".format(j))
                continue

            #カスタムドメインのセキュリティポリシー設定チェック
            APIGSecurityPolicy  = j.get("SecurityPolicy")
            if not( APIGSecurityPolicy ):
                compliance_value    = "NON_COMPLIANT"
                annotation          = "カスタムドメインのセキュリティポリシーが取得できませんでした。手動再実行してください。"
                g.logger.info("{} 非準拠で報告します。".format(annotation))
                continue
            elif ( APIGSecurityPolicy in allowedPolicyC):
                allowedDomains      = domainName if not allowedDomains else "{}, {}".format(allowedDomains, domainName)
                compliance_value    = "COMPLIANT"
                annotation          = "危殆化した暗号化アルゴリズムを利用していません({})".format(allowedDomains)
                g.logger.info("{} 準拠で報告します。".format(annotation))
                break
            elif ( APIGSecurityPolicy in allowedPolicyB):
                #証明書の危殆化チェック
                certRes = certificateCheck(certArn, vulnerKeyTypes)
                if( certRes ):
                    compliance_value    = "NON_COMPLIANT"
                    annotation          = "危殆化した暗号化アルゴリズムで作成された証明書が含まれています:{}".format(certRes)
                    #g.logger.info("{} 非準拠で報告します。".format(annotation))
                    continue
                else:
                    allowedDomains      = domainName if not allowedDomains else "{}, {}".format(allowedDomains, domainName)
                    compliance_value    = "COMPLIANT"
                    annotation          = "危殆化した暗号化アルゴリズムで作成された証明書を利用していません({})".format(allowedDomains)
                    #g.logger.info("{} 準拠で報告します。".format(annotation))
                    break
            else:
                compliance_value    = "NON_COMPLIANT"
                annotation          = "危殆化した暗号化アルゴリズムが利用できるポリシーが設定されています。(証明書のアルゴリズムと組み合わせても危殆化に該当します)"
                g.logger.info("{} 非準拠で報告します。".format(annotation))
        else:
            #g.logger.info("domainConfigs Loop Else")
            g.logger.info("非準拠検出。複数のカスタムドメインに紐づいている場合でも1つでも非準拠があれば非準拠なのでループ終了。")
            break
        #g.logger.info("domainConfigs Loop After")
    #g.logger.info("domainItems Loop After")
    g.logger.info("e.api gateway Check type: {}".format(api_type))
    return compliance_value, annotation

def appsyncCheck(configuration_item, rule_parameters):
    g.logger.info("s.AppSync Check")
    compliance_value        = "NON_COMPLIANT"
    annotation              = "正常に判定できませんでした"
    appsyncConfiguration    = configuration_item.get("configuration", None)
    if not appsyncConfiguration:
        g.logger.error("パラメーターからAppSyncの設定情報が取得できませんでした。対象外で報告します。")
        g.logger.info("e.AppSync Check")
        return "NOT_APPLICABLE", "AppSync Data Not Found in Config Record."
    #---
    appName = appsyncConfiguration.get("Name")
    appID   = appsyncConfiguration.get("Id")
    g.logger.info("[AppSync] Name: {}, AppSyncID: {}".format(appName, appID))
    #---
    #Privateは対象外
    if( "PRIVATE" == appName ):
        compliance_value    = "NOT_APPLICABLE"
        annotation          = "{}({})はプライベートREST APIです。".format(apiName, apiID)
        g.logger.info("{} 対象外で報告します。".format(annotation))
        g.logger.info("e.api gateway Check type: {}".format(api_type))
        return compliance_value, annotation
    #---
    vulnerKeyTypes      = rule_parameters.get("vulnerCAAlgorithms", None)
    if not vulnerKeyTypes: vulnerKeyTypes = ["RSA_1024", "RSA_2048"]
    try:
        vulnerKeyTypes = vulnerKeyTypes.strip("[]").split(",")
    except Exception as e:
        g.logger.info("Unexpected Value. Set Fixed Value")
        vulnerKeyTypes = ["RSA_1024", "RSA_2048"]
    #---
    # 1. list-domain-namesでカスタムドメイン一覧を取得
    # 2. カスタムドメインに紐付く証明書をチェック
    # 3. get-api-association でカスタムドメインをパラメーターに値を取得
    # 4. Configから渡されるパラメーター「resourceId(ARN)」と３で取得したApiIdを比較
    APPSYNC_CLIENT    = boto3.client("appsync")

    #カスタムドメイン一覧取得
    try:
        res = APPSYNC_CLIENT.list_domain_names()
    except Exception as e:
        g.logger.error("list_domain_names Error: {}".format(e))
        compliance_value    = "NON_COMPLIANT"
        annotation          = "チェック処理に失敗しました。再評価を試してください。:list_domain_names: {}".format(e)
        g.logger.info("e.AppSync Check")
        return compliance_value, annotation

    g.logger.info(res)
    domainItems = res.get("domainNameConfigs", [])
    nextToken   = res.get("nextToken", None)

    g.logger.info("CustomDomainItems: {}".format(domainItems))
    #カスタムドメインごとに処理
    matchFlag   = False
    for i in domainItems:
        domainName  = i.get("domainName")
        if not domainName:
            g.logger.info("DomainName Get Failed.")
            continue
        g.logger.info("[{}]Processing...".format(domainName))
        
        #カスタムドメインに紐付くAPI情報取得
        try:
          mapRes  = APPSYNC_CLIENT.get_api_association(
              domainName=domainName
          )
        except Exception as e:
            #紐付け無しはエラーになる
            g.logger.error("get_api_association Error: {}".format(e))
            continue

        mapItem    = mapRes.get("apiAssociation", {})
        if( appID != mapItem.get("apiId") ):
            continue
        else:
            #マッチした場合
            matchFlag   = True
            #g.logger.info("Match!")
            certArn = i.get("certificateArn")
            if not certArn:
                g.logger.info("CertificateARN Get Failed.")
                compliance_value    = "NON_COMPLIANT"
                annotation          = "AppSyncのカスタムドメインに紐付く証明書のARNが取得できませんでした。手動で再評価して確認してください。:{}".format(domainName)
                #g.logger.info("{} 非準拠で報告します。".format(annotation))
                break
            #証明書の危殆化チェック
            certRes = certificateCheck(certArn, vulnerKeyTypes)
            if( certRes ):
                compliance_value    = "NON_COMPLIANT"
                annotation          = "危殆化した暗号化アルゴリズムで作成された証明書が含まれています:{}".format(domainName)
                #g.logger.info("{} 非準拠で報告します。".format(annotation))
                break
            else:
                compliance_value    = "COMPLIANT"
                annotation          = "危殆化した暗号化アルゴリズムで作成された証明書を利用していません:{}".format(domainName)
                #g.logger.info("{} 準拠で報告します。".format(annotation))
                continue
    #g.logger.info("domainItems Loop After")
    #カスタムドメイン利用無しのAppSync。TLS1.1以下も利用可能なため非準拠とする。
    if not matchFlag:
        compliance_value    = "NON_COMPLIANT"
        annotation          = "デフォルトドメインを利用しており危殆化した暗号スイートが利用可能です。"

    g.logger.info("{}で報告します。{}".format(compliance_value, annotation))
    g.logger.info("e.AppSync Check")
    return compliance_value, annotation

def rdsCACheck(configuration_item, rule_parameters):
    g.logger.info("s.RDS Instance CA Certificate Check")
    compliance_value        = "NON_COMPLIANT"
    annotation              = "正常に判定できませんでした"
    rdsConfiguration        = configuration_item.get("configuration", None)
    if not rdsConfiguration:
        g.logger.error("パラメーターから RDS の設定情報が取得できませんでした。非準拠で報告します。")
        g.logger.info("e.RDS Instance CA Certificate Check")
        return compliance_value, annotation
    #---
    rdsID   = rdsConfiguration.get("dBInstanceIdentifier")
    rdsCA   = rdsConfiguration.get("cACertificateIdentifier")
    g.logger.info("[RDS Instance] RDSInstanceID: {}, CACertificateIdentifier: {}".format(rdsID, rdsCA))
    allowedCAType   = rule_parameters.get("RDSAllowedCA", None)
    if not allowedCAType: allowedCAType = ["rds-ca-rsa4096-g1", "rds-ca-ecc384-g1"]
    #"rds-ca-2019", "rds-ca-rsa2048-g1", "rds-ca-rsa4096-g1", "rds-ca-ecc384-g1"
    try:
        allowedCAType = allowedCAType.strip("[]").split(",")
    except Exception as e:
        g.logger.info("Unexpected Value. Set Fixed Value")
        allowedCAType = ["rds-ca-rsa4096-g1", "rds-ca-ecc384-g1"]
    
    compliance_value    = "NON_COMPLIANT"
    annotation          = "危殆化した暗号化アルゴリズムを利用する認証局設定です:{}".format(rdsCA)
    for caType in allowedCAType:
        if( rdsCA in caType ):
            g.logger.info("危殆化対象外のCA")
            compliance_value    = "COMPLIANT"
            annotation          = "安全な暗号化アルゴリズムを利用する認証局設定です:{}".format(rdsCA)
            break
    g.logger.info("{}で報告します。{}".format(compliance_value, annotation))
    g.logger.info("e.RDS Instance CA Certificate")
    return compliance_value, annotation

    

def tls_algorithm_check(configuration_item, rule_parameters):
    g.logger.info("SSL/TLSアルゴリズムチェックスタート")
    compliance_value    = "NOT_APPLICABLE"
    check_defined(configuration_item, 'configuration_item')
    check_defined(configuration_item['configuration'], 'configuration_item[\'configuration\']')
    if rule_parameters:
        check_defined(rule_parameters, 'rule_parameters')
        
    if( "AWS::ElasticLoadBalancingV2::Listener" == configuration_item["resourceType"] ):
        g.logger.info("ELB Listener")
        compliance_value, annotation = elbListerCheck(configuration_item, rule_parameters)
    elif( "AWS::CloudFront::Distribution" == configuration_item["resourceType"] ):
        g.logger.info("CloudFront")
        compliance_value, annotation = cloudfrontCheck(configuration_item, rule_parameters)
    elif( "AWS::ApiGateway::RestApi" == configuration_item["resourceType"] ):
        g.logger.info("API Gateway(REST)")
        compliance_value, annotation = apiGatewayCheck(configuration_item, rule_parameters, "REST")
    elif( "AWS::ApiGatewayV2::Api" == configuration_item["resourceType"] ): 
        g.logger.info("API Gateway(v2(HTTP or WebSocket))")
        compliance_value, annotation = apiGatewayCheck(configuration_item, rule_parameters, "v2")
    elif( "AWS::AppSync::GraphQLApi" == configuration_item["resourceType"] ):
        g.logger.info("AppSync GraphQLApi")
        compliance_value, annotation = appsyncCheck(configuration_item, rule_parameters)
    elif( "AWS::RDS::DBInstance" == configuration_item["resourceType"] ):
        g.logger.info("RDS Instance(CA Certificate)")
        compliance_value, annotation = rdsCACheck(configuration_item, rule_parameters)
    else:
        g.logger.info("Else")
        g.logger.info(configuration_item)

    return compliance_value, annotation
#9.3.1.0---------------------------------
