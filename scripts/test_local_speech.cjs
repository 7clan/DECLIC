/* Test the actual frontend capture controller with deterministic browser doubles. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
let node,ws,stopped=0,ready=0,finals=[],ended=0,errors=[];
class Socket {static OPEN=1;constructor(){ws=this;this.readyState=1;this.bufferedAmount=0;this.sent=[]}send(data){this.sent.push(data)}close(){this.readyState=3}}
class Worklet {constructor(){node=this;this.port={onmessage:null,postMessage:()=>{}}}connect(){}disconnect(){}}
class AudioContext {constructor(){this.audioWorklet={addModule:async()=>{}};this.destination={}}async resume(){}createMediaStreamSource(){return {connect(){},disconnect(){}}}close(){return Promise.resolve()}}
const context={window:{AudioContext,AudioWorkletNode:Worklet},navigator:{mediaDevices:{getUserMedia:async()=>({getTracks:()=>[{stop(){stopped++}}]})}},AudioContext,AudioWorkletNode:Worklet,WebSocket:Socket,ArrayBuffer,location:{protocol:'http:',host:'localhost'},setTimeout,clearTimeout};
vm.runInNewContext(fs.readFileSync('app/static/local-speech.js','utf8'),context);
(async()=>{
 const control=context.window.makeLocalSpeech({lang:'en',token:'test',onReady:()=>ready++,onPartial(){},onFinal:s=>finals.push(s),onError:s=>errors.push(s),onEnd:()=>ended++});
 await control.start();ws.onopen();const early1=new ArrayBuffer(6400),early2=new ArrayBuffer(6400);
 node.port.onmessage({data:early1});node.port.onmessage({data:early2});
 assert.equal(ws.sent.length,1,'PCM must not be sent before authenticated ready');
 ws.onmessage({data:JSON.stringify({type:'ready'})});
 assert.equal(ready,1);assert.equal(ws.sent[1],early1);assert.equal(ws.sent[2],early2);
 const later=new ArrayBuffer(6400);node.port.onmessage({data:later});assert.equal(ws.sent[3],later);
 ws.onmessage({data:JSON.stringify({type:'final',text:'hello'})});
 assert.deepEqual(finals,['hello']);assert.equal(stopped,1);assert.equal(ended,1);assert.deepEqual(errors,[]);
 console.log('PASS microphone startup buffer, ordering, final transcript and resource release');
})().catch(e=>{console.error(e);process.exitCode=1});
