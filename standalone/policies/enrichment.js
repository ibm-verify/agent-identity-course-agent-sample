// Request enrichment: derive the permitted scope from the business RAR.
var scope = requiredScope(uc1Context.authorization_details);
outputData.consentItems = [];
if (authorized(scope)) {
  var original = uc1Context.authorization_details[0];
  outputData.consentItems = [
    {type:'oauth_scope', scope:scope, approvalMode:'auto_grant'},
    {type:original.type, courseId:original.courseId, operationDetails:original.operationDetails, approvalMode:'auto_grant'}
  ];
}
