import http from 'k6/http';
import {check,sleep} from 'k6';
http.setResponseCallback(http.expectedStatuses(200,400,401,403));
export const options={stages:[{duration:'5s',target:10},{duration:'5s',target:30},{duration:'20s',target:30},{duration:'5s',target:0}],maxRedirects:0,thresholds:{http_req_failed:['rate<0.01'],http_req_duration:['p(95)<500'],checks:['rate==1']},discardResponseBodies:false,noUsageReport:true};
const BASE='http://127.0.0.1:18765';
const tokens=JSON.parse(open('/fixtures/tokens.json'));
if(tokens.length!==30) throw new Error('Thirty disposable accounts required');
export default function(){
  let h=http.get(BASE+'/health/',{tags:{name:'health'}});
  check(h,{'health OK':r=>r.status===200 && r.json('status')==='ok'});
  let r=http.get(BASE+'/api/v1/release/',{tags:{name:'release_status'},headers:{'X-Campus-Build':'0'}});
  check(r,{'release status OK':x=>x.status===200 && typeof x.json('minimum_build')==='number'});
  const headers={Authorization:'Bearer '+tokens[__VU-1],'X-Campus-Build':'0'};
  for(const path of ['/api/v1/auth/me/','/api/v1/auth/profile/','/api/v1/auth/subscription/','/api/v1/auth/commerce/dashboard/','/api/v1/auth/commerce/earnings/','/api/v1/auth/commerce/withdrawals/','/api/v1/auth/commerce/policy-revision/','/api/v1/auth/growth/ambassadors/','/api/v1/auth/policies/']) {
    let a=http.get(BASE+path,{tags:{name:path},headers});
    check(a,{'authenticated fixture OK':x=>x.status===200});
    if(path.endsWith('/dashboard/')) check(a,{'snapshot fingerprint':x=>x.status===200 && /^[a-f0-9]{64}$/.test(x.json('snapshot_sha256'))});
    if(path.endsWith('/earnings/')) check(a,{'NGN ledger':x=>x.status===200 && x.json('currency')==='NGN'});
  }
  const opts={headers:{...headers,'Content-Type':'application/json'},tags:{name:'financial_denial'}};
  for(const path of ['/api/v1/auth/commerce/withdrawals/','/api/v1/auth/commerce/play/reserve/','/api/v1/auth/commerce/play/verify/']){
    const denied=http.post(BASE+path,JSON.stringify({amount_kobo:-1,request_key:'invalid-fixture'}),opts);
    check(denied,{'invalid financial write denied':x=>[400,403].includes(x.status)});
  }
  if(__VU===1&&__ITER===0){let anonymous=http.get(BASE+'/api/v1/auth/commerce/earnings/',{tags:{name:'anonymous_finance'}});
  check(anonymous,{'anonymous financial read denied':x=>[401,403].includes(x.status)});}
  let revision=http.get(BASE+'/api/v1/auth/commerce/policy-revision/',{headers,tags:{name:'revision_identity'}});
  let other=http.get(BASE+'/api/v1/auth/commerce/policy-revision/',{headers:{...headers,Authorization:'Bearer '+tokens[__VU%30]},tags:{name:'revision_identity'}});
  check(revision,{'account revision scoped':x=>x.status===200&&other.status===200&&x.json('account_id')!==other.json('account_id')});
  sleep(4);
}
