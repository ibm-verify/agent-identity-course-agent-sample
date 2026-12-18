// Run with node standalone/tests/policies.test.js (no npm dependencies).
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const path = require('node:path');
const dir = path.join(__dirname, '../policies');
const source = name => fs.readFileSync(path.join(dir, name+'.js'),'utf8');
const expected = {users:{'human-1':'scott'},agent:'agent-1',humanIssuer:'https://verify.example/oauth2',humanClient:'human-client',iaiIssuer:'https://iai.example/oauth2',actorClient:'identity-agent-1',taskClient:'task-agent-1',grant:'urn:ietf:params:oauth:grant-type:token-exchange',adt:'urn:ibm:demo:verify:agent_action',audience:'course-api'};
const rar = action => ({type:expected.adt,courseId:action==='enroll_course'?'SEC-301':'ALL',operationDetails:{creator:expected.actorClient,affectedPerson:'scott',loggedInSubject:'scott',action,targetSystem:'course-api',resource:'courses'}});
function context(action='list_available_courses') {
  return {expected,subject_token:{sub:'human-1',iss:expected.humanIssuer,aud:[expected.humanClient],may_act:{sub:expected.agent},scope:'openid profile course.read course.enroll'},actor_token:{sub:expected.agent,iss:expected.iaiIssuer,client_id:expected.actorClient},client:{id:expected.taskClient},requestContext:{grant_type:[expected.grant],scope:[action==='enroll_course'?'course.enroll':'course.read'],authorization_details:[rar(action)]},outputData:{}};
}
function evaluate(c) {
  vm.runInNewContext(source('common')+'\n'+source('enrichment'),c);
  const items=c.outputData.consentItems;
  c.consentItems=items; c.outputData={};
  vm.runInNewContext(source('common')+'\n'+source('access'),c);
  return {items,decision:c.outputData.decision};
}
let count=0;
for (const a of ['list_available_courses','list_enrolled_courses','enroll_course']) {
  const c=context(a),r=evaluate(c); assert.equal(r.decision,'allow'); assert.equal(r.items[0].scope,c.requestContext.scope[0]); assert.equal(r.items.length,2); count++;
}
const cross=context('list_enrolled_courses'); cross.requestContext.authorization_details[0].operationDetails.affectedPerson='rick'; assert.equal(evaluate(cross).decision,'allow'); count++;
const internal=context(); internal.requestContext.authorization_details[0].___id___='runtime'; assert.equal(evaluate(internal).decision,'allow'); count++;
for(const [label,mutate] of Object.entries({
  'scope escalation':c=>c.requestContext.scope.push('course.enroll'), 'wrong scope':c=>c.requestContext.scope=['course.enroll'], 'no scope':c=>c.requestContext.scope=[], 'no actor':c=>delete c.actor_token, 'wrong actor':c=>c.actor_token.sub='other', 'wrong client':c=>c.client.id='other', 'wrong human audience':c=>c.subject_token.aud=['other'], 'no may_act':c=>delete c.subject_token.may_act, 'wrong human':c=>c.subject_token.sub='other', 'subject lacks scope':c=>c.subject_token.scope='openid', 'no RAR':c=>delete c.requestContext.authorization_details, 'multiple RAR':c=>c.requestContext.authorization_details.push(rar('enroll_course')), 'wrong creator':c=>c.requestContext.authorization_details[0].operationDetails.creator='other', 'unexpected property':c=>c.requestContext.authorization_details[0].evil=true, 'wrong target':c=>c.requestContext.authorization_details[0].operationDetails.targetSystem='other', 'spoof human label':c=>c.requestContext.authorization_details[0].operationDetails.loggedInSubject='rick', 'delete':c=>c.requestContext.authorization_details[0].operationDetails.action='delete_course_history', 'cross enrollment':c=>{c.requestContext.authorization_details=[rar('enroll_course')];c.requestContext.scope=['course.enroll'];c.requestContext.authorization_details[0].operationDetails.affectedPerson='rick';}, 'unknown course':c=>{c.requestContext.authorization_details=[rar('enroll_course')];c.requestContext.scope=['course.enroll'];c.requestContext.authorization_details[0].courseId='UNKNOWN';}
})) { const c=context(); mutate(c); const r=evaluate(c); assert.equal(r.decision,'deny',label); assert.equal(r.items.length,0,label); count++; }
// RC2 uses rctx and client.client_id; explicit consent metadata is retained.
for (const a of ['list_available_courses','list_enrolled_courses','enroll_course']) {
  const c=context(a); c.rctx={...c.requestContext,subject_token:c.subject_token,actor_token:c.actor_token,audience:'course-api'};
  delete c.requestContext; delete c.subject_token; delete c.actor_token; c.client={client_id:expected.taskClient};
  c.rctx.authorization_details[0].approvalMode='auto_grant'; c.rctx.authorization_details[0].required=true;
  c.rctx.authorization_details[0].operationDetails.loggedInSubject='Scott'; c.rctx.authorization_details[0].operationDetails.affectedPerson='Scott';
  assert.equal(evaluate(c).decision,'allow'); count++;
  c.rctx.audience=['other']; assert.equal(evaluate(c).decision,'deny'); count++;
}
for (const metadata of [{approvalMode:'on_request'},{required:'true'},{evil:true}]) {
  const c=context(); Object.assign(c.requestContext.authorization_details[0],metadata); assert.equal(evaluate(c).decision,'deny'); count++;
}
for (const mutate of [items=>items[0].approvalMode='on_request',items=>items[1].operationDetails.creator='wrong',items=>items[1].evil=true,items=>items.push('course.enroll')]) {
  const c=context(); vm.runInNewContext(source('common')+'\n'+source('enrichment'),c);
  c.consentItems=c.outputData.consentItems; mutate(c.consentItems); c.outputData={};
  vm.runInNewContext(source('common')+'\n'+source('access'),c); assert.equal(c.outputData.decision,'deny'); count++;
}
console.log(`PASS: ${count} JavaScript policy scenarios (simulated rule globals; not AIS runtime)`);
