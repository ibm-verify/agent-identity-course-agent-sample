// Copyright IBM Corp. All Rights Reserved.
// SPDX-License-Identifier: Apache-2.0
// Rendered with approved deployment identifiers by prepare.py.
// RC2 uses rctx and client.client_id. Legacy globals remain supported.
var uc1RC2 = typeof rctx !== 'undefined' && rctx;
var uc1Context = uc1RC2 ? rctx :
  (typeof requestContext !== 'undefined' && requestContext ? requestContext : {});
var uc1Subject = uc1RC2 ? uc1Context.subject_token : (uc1Context.subject_token || (typeof subject_token !== 'undefined' ? subject_token : null));
var uc1Actor = uc1RC2 ? uc1Context.actor_token : (uc1Context.actor_token || (typeof actor_token !== 'undefined' ? actor_token : null));
var uc1ClientId = typeof client !== 'undefined' && client ? (client.client_id || client.id) : null;
function scopes(v) {
  return Array.isArray(v) ? v : (typeof v === 'string' && v.trim() ? v.trim().split(/\s+/) : []);
}
function one(v, x) { var a = scopes(v); return a.length === 1 && a[0] === x; }
function sameUsername(a, b) {
  return typeof a === 'string' && typeof b === 'string' &&
    (a === b || (/^[\x00-\x7F]+$/.test(a) && /^[\x00-\x7F]+$/.test(b) && a.toLowerCase() === b.toLowerCase()));
}
function keys(v, expectedKeys, metadata) {
  if (!v || typeof v !== 'object' || Array.isArray(v)) return false;
  if (metadata) {
    if (Object.prototype.hasOwnProperty.call(v, 'approvalMode') && v.approvalMode !== 'auto_grant') return false;
    if (Object.prototype.hasOwnProperty.call(v, 'required') && typeof v.required !== 'boolean') return false;
    if (Object.prototype.hasOwnProperty.call(v, '___id___') && typeof v.___id___ !== 'string') return false;
  }
  return Object.keys(v).filter(function(k) {
    return !metadata || ['___id___','approvalMode','required'].indexOf(k) < 0;
  }).sort().join(',') === expectedKeys;
}
function requiredScope(ds) {
  if (!Array.isArray(ds) || ds.length !== 1) return null;
  var d = ds[0];
  if (!keys(d, 'courseId,operationDetails,type', true) || d.type !== expected.adt) return null;
  var op = d.operationDetails;
  if (!keys(op, 'action,affectedPerson,creator,loggedInSubject,resource,targetSystem', false) ||
      op.creator !== expected.actorClient || op.targetSystem !== expected.audience || op.resource !== 'courses' ||
      typeof op.affectedPerson !== 'string' || !op.affectedPerson ||
      typeof op.loggedInSubject !== 'string' || !op.loggedInSubject) return null;
  if (op.action === 'list_available_courses' || op.action === 'list_enrolled_courses')
    return d.courseId === 'ALL' ? 'course.read' : null;
  if (op.action === 'enroll_course')
    return ['SEC-301','GEN-101','GOV-301'].indexOf(d.courseId) >= 0 ? 'course.enroll' : null;
  return null;
}
function authorized(scope) {
  if (!scope || !uc1Subject || !uc1Actor) return false;
  var user = uc1Subject.sub;
  var op = uc1Context.authorization_details[0].operationDetails;
  var aud = Array.isArray(uc1Subject.aud) ? uc1Subject.aud : [uc1Subject.aud];
  return typeof user === 'string' && Object.prototype.hasOwnProperty.call(expected.users, user) &&
    sameUsername(expected.users[user], op.loggedInSubject) &&
    uc1Subject.iss === expected.humanIssuer && aud.indexOf(expected.humanClient) >= 0 &&
    uc1Subject.may_act && uc1Subject.may_act.sub === expected.agent && scopes(uc1Subject.scope).indexOf(scope) >= 0 &&
    uc1Actor.iss === expected.iaiIssuer && uc1Actor.sub === expected.agent && uc1Actor.client_id === expected.actorClient &&
    uc1ClientId === expected.taskClient && one(uc1Context.grant_type, expected.grant) &&
    one(uc1Context.scope, scope) &&
    (typeof uc1Context.audience === 'undefined' || one(uc1Context.audience, expected.audience)) &&
    (op.action !== 'enroll_course' || op.affectedPerson === op.loggedInSubject);
}
