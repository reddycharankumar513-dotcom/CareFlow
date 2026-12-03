import test from "node:test";
import assert from "node:assert/strict";
import { proxyBackend } from "../services/backend-proxy.ts";

const base = { BACKEND_INTERNAL_URL: "http://backend.internal/", VERCEL: "1" };

test("uses the runtime binding and preserves API paths, auth, tenant, and query", async () => {
  let called;
  const response = await proxyBackend(new Request("https://careflow.example/api/v1/operations/inventory?q=pcm", {
    headers: {Authorization:"Bearer synthetic-token", "X-Organization-Id":"synthetic-org", "x-untrusted":"drop"},
  }), ["operations","inventory"], base, async (url, init) => {
    called = {url:String(url), init};
    return Response.json({ok:true});
  });
  assert.equal(called.url,"http://backend.internal/api/v1/operations/inventory?q=pcm");
  assert.equal(called.init.headers.get("authorization"),"Bearer synthetic-token");
  assert.equal(called.init.headers.get("x-organization-id"),"synthetic-org");
  assert.equal(called.init.headers.has("x-untrusted"),false);
  assert.equal(called.init.cache,"no-store");
  assert.equal(response.headers.get("cache-control"),"private, no-store");
  assert.deepEqual(await response.json(),{ok:true});
});

test("forwards JSON write bodies and preserves permission failures", async () => {
  const request = new Request("https://careflow.example/api/v1/auth/login",{method:"POST",body:JSON.stringify({email:"synthetic@example.invalid"}),headers:{"content-type":"application/json"}});
  const response = await proxyBackend(request,["auth","login"],base,async (_,init)=>{
    assert.equal(new TextDecoder().decode(init.body),JSON.stringify({email:"synthetic@example.invalid"}));
    return Response.json({detail:"Permission denied"},{status:403});
  });
  assert.equal(response.status,403);
  assert.equal((await response.json()).detail,"Permission denied");
});

test("does not fall back to a manually configured local URL on Vercel",async()=>{
  let called=false;
  const response=await proxyBackend(new Request("https://careflow.example/api/v1/x"),["x"],{VERCEL:"1",CAREFLOW_BACKEND_URL:"http://localhost:8000"},async()=>{called=true;return new Response();});
  assert.equal(response.status,503);assert.equal(called,false);
});

test("standalone local development has a separate server-only fallback",async()=>{
  let called;
  await proxyBackend(new Request("http://localhost:3000/api/v1/x"),["x"],{CAREFLOW_BACKEND_URL:"http://127.0.0.1:8010"},async url=>{called=String(url);return new Response();});
  assert.equal(called,"http://127.0.0.1:8010/api/v1/x");
});

test("rejects path escapes and oversized bodies before contacting a service",async()=>{
  const response=await proxyBackend(new Request("https://careflow.example/api/v1/x"),["..","health"],base,async()=>{throw new Error("must not call");});
  assert.equal(response.status,400);
  const tooLarge=new Request("https://careflow.example/api/v1/x",{method:"POST",body:"synthetic",headers:{"content-length":String(5*1024*1024)}});
  const rejected=await proxyBackend(tooLarge,["x"],base,async()=>{throw new Error("must not call");});
  assert.equal(rejected.status,413);
});

test("rewrites internal redirects to the public API path and blocks external redirects",async()=>{
  const request=new Request("https://careflow.example/api/v1/x");
  const internal=await proxyBackend(request,["x"],base,async()=>new Response(null,{status:307,headers:{location:"http://backend.internal/api/v1/x/"}}));
  assert.equal(internal.headers.get("location"),"/api/v1/x/");
  const external=await proxyBackend(request,["x"],base,async()=>new Response(null,{status:307,headers:{location:"https://untrusted.example/"}}));
  assert.equal(external.status,502);
});

test("network failures are clear and never reveal internal service hostnames",async()=>{
  const response=await proxyBackend(new Request("https://careflow.example/api/v1/x"),["x"],base,async()=>{throw new Error("backend.internal is down");});
  assert.equal(response.status,502);assert.equal((await response.text()).includes("backend.internal"),false);
});

test("forwards binary multipart bytes without changing their content type",async()=>{
  const bytes=new Uint8Array([0,1,127,255]);
  const request=new Request("https://careflow.example/api/v1/upload",{method:"POST",body:bytes,headers:{"content-type":"multipart/form-data; boundary=synthetic"}});
  await proxyBackend(request,["upload"],base,async (_,init)=>{
    assert.deepEqual([...init.body],[...bytes]);
    assert.equal(init.headers.get("content-type"),"multipart/form-data; boundary=synthetic");
    return new Response(null,{status:204});
  });
});


test("preserves payment webhook signature headers and the signed raw bytes",async()=>{
  const raw='{"event":"payment.captured","payload":{"synthetic":true}}';
  const request=new Request("https://careflow.example/api/v1/finance/razorpay/webhook",{method:"POST",body:raw,
    headers:{"content-type":"application/json","x-razorpay-signature":"synthetic-signature"}});
  await proxyBackend(request,["finance","razorpay","webhook"],base,async (_,init)=>{
    assert.equal(init.headers.get("x-razorpay-signature"),"synthetic-signature");
    assert.equal(new TextDecoder().decode(init.body),raw);
    return Response.json({status:"synthetic-test"});
  });
});
