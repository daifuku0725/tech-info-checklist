import global_value as g

#Configルールのパラメーター「RESULT」の値でチェック結果を設定する
def parameter_response(configuration_item, rule_parameters):
    g.logger.info("s.parameter_response")
    resultParameter = rule_parameters.get("RESULT")
    if not resultParameter:
        g.logger.error("p.parameter_response: RESULT Parameter NotFound. Set\"NOT_APPLICABLE\"")
        compliance_value    = "NOT_APPLICABLE"
    elif resultParameter == "COMPLIANT":
        compliance_value    = "COMPLIANT"
    elif resultParameter == "NON_COMPLIANT":
        compliance_value    = "NON_COMPLIANT"
    else:
        compliance_value    = "NOT_APPLICABLE"
    annotation       = 'Reuturn RESULT Parameter'
    
    g.logger.info("e.parameter_response")
    return compliance_value, annotation

#[定期実行]Configルールのパラメーター「RESULT」の値でチェック結果を設定する
def parameter_response_cron(configuration_item, rule_parameters):
    g.logger.info("s.parameter_response_cron")
    resultParameter = rule_parameters.get("RESULT")
    if not resultParameter:
        g.logger.error("p.parameter_response: RESULT Parameter NotFound. Set\"NOT_APPLICABLE\"")
        compliance_value    = "NOT_APPLICABLE"
    elif resultParameter == "COMPLIANT":
        compliance_value    = "COMPLIANT"
    elif resultParameter == "NON_COMPLIANT":
        compliance_value    = "NON_COMPLIANT"
    else:
        compliance_value    = "NOT_APPLICABLE"
    annotation       = 'Reuturn RESULT Parameter'
    
    g.logger.info("e.parameter_response_cron")
    return compliance_value, annotation
