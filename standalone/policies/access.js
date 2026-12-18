// Token access policy: independently validate the request and filtered consent.
outputData.decision = 'deny';
outputData.error = 'UC1 task authorization denied';
var scope = requiredScope(uc1Context.authorization_details);
if (authorized(scope) && typeof consentItems !== 'undefined' && Array.isArray(consentItems) && consentItems.length === 2) {
  var grantedScopes = consentItems.filter(function(item) {
    return item === scope || (keys(item, 'scope,type', true) && item.type === 'oauth_scope' && item.scope === scope);
  });
  var grantedDetails = consentItems.filter(function(item) {
    return keys(item, 'courseId,operationDetails,type', true) && item.type === expected.adt;
  });
  if (grantedScopes.length === 1 && grantedDetails.length === 1) {
    var d = grantedDetails[0], original = uc1Context.authorization_details[0];
    var op = d.operationDetails, o = original.operationDetails;
    if (d.courseId === original.courseId && keys(op, 'action,affectedPerson,creator,loggedInSubject,resource,targetSystem', false) &&
        Object.keys(o).every(function(k) { return op[k] === o[k]; })) outputData.decision = 'allow';
  }
}
