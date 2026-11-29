/* Authenticated local streaming ASR. No external browser recognition fallback. */
window.makeLocalSpeech=function({lang,token,onReady,onPartial,onFinal,onError,onEnd,continuous=false}){
 let socket=null,stream=null,context=null,node=null,source=null,ended=false,stopping=false,timer=null,ready=false;
 let pending=[],pendingBytes=0;
 // Keep only a bounded in-memory startup queue; never persist microphone audio.
 const MAX_STARTUP_BYTES=320000;
 function sendPcm(data){
  if(ended||!(data instanceof ArrayBuffer))return;
  if(!ready){
   pendingBytes+=data.byteLength;
   if(pendingBytes>MAX_STARTUP_BYTES){finish('Speech initialization too slow; please retry');return;}
   pending.push(data);return;
  }
  if(socket?.readyState!==WebSocket.OPEN||socket.bufferedAmount>512000){finish('Local speech connection too slow');return;}
  socket.send(data);
 }
 const release=()=>{
  if(node){node.port.onmessage=null;node.disconnect();node=null;}
  if(source){source.disconnect();source=null;}
  if(stream){stream.getTracks().forEach(t=>t.stop());stream=null;}
  if(context){context.close().catch(()=>{});context=null;}
 };
 const finish=(error=null)=>{
  if(ended)return;ended=true;clearTimeout(timer);pending=[];pendingBytes=0;release();
  if(socket){socket.onclose=null;socket.onmessage=null;socket.onerror=null;try{socket.close()}catch{}socket=null;}
  if(error)onError(error);onEnd();
 };
 const sendEnd=()=>{
  release();
  if(socket?.readyState===WebSocket.OPEN){socket.send('end');clearTimeout(timer);timer=setTimeout(()=>finish('Speech result timeout'),8000);}
  else finish();
 };
 async function start(){
  try{
   if(!navigator.mediaDevices?.getUserMedia||!window.AudioContext||!window.AudioWorkletNode)throw Error('Local microphone unsupported');
   const captured=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true}});
   if(ended){captured.getTracks().forEach(t=>t.stop());return;}stream=captured;
   const c=new AudioContext();context=c;await c.audioWorklet.addModule('/static/pcm-capture.js');if(ended)return;
   await c.resume();if(ended)return;
   // Capture before opening the recognizer connection so initialization cannot cut off the first words.
   source=c.createMediaStreamSource(stream);node=new AudioWorkletNode(c,'declic-pcm');
   node.port.onmessage=ev=>{
    if(ev.data?.type==='flushed'){sendEnd();return;}
    sendPcm(ev.data);
   };
   source.connect(node);node.connect(c.destination);
   socket=new WebSocket((location.protocol==='https:'?'wss:':'ws:')+'//'+location.host+'/api/studio/listen');
   socket.onopen=()=>{if(!ended)socket.send(JSON.stringify({token,lang,continuous}));};
   socket.onerror=()=>finish('Local speech connection failed');
   socket.onclose=e=>finish(e.code===1000?null:'Local speech connection closed');
   socket.onmessage=e=>{
    if(ended)return;
    try{
     const msg=JSON.parse(e.data);
     if(msg.type==='ready'&&!stopping){
      clearTimeout(timer);ready=true;
      const queued=pending;pending=[];pendingBytes=0;
      for(const data of queued){sendPcm(data);if(ended)return;}
      onReady();
      timer=setTimeout(()=>stop(),continuous?285000:45000);
     }else if(msg.type==='partial'){onPartial(msg.text);}
     else if(msg.type==='final'){onFinal(msg.text);if(!continuous||stopping)finish();}
     else if(msg.type==='error')finish(msg.message||'Local speech unavailable');
    }catch{finish('Invalid local speech response');}
   };
   timer=setTimeout(()=>finish('Local speech initialization timeout'),20000);
  }catch(e){finish(e.message||'Microphone unavailable');}
 }
 function stop(){
  if(ended||stopping)return;stopping=true;
  if(!ready){finish('Speech initialization cancelled');return;}
  if(node){node.port.postMessage('flush');clearTimeout(timer);timer=setTimeout(sendEnd,300);}
  else sendEnd();
 }
 return {start,stop,abort:()=>finish()};
};
