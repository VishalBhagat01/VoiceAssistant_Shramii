// Recording harness only. Never open a physical microphone or change the agent's turn logic.
(async () => {
  const clock=()=>performance.now()/1000;
  const take=window.take={events:[], said:[], blocks:[], stage:'Opening the visit desk', ready:false};
  const note=(type,data={})=>take.events.push({time:clock(),type,...data});
  const microphone=output.createMediaStreamDestination();
  const channels=output.createChannelMerger(2);
  const processor=URL.createObjectURL(new Blob([`
    class Tap extends AudioWorkletProcessor {
      constructor(){super();this.pos=0;this.data=new Int16Array(8192)}
      process(inputs){
        const [a,b]=inputs[0];
        for(let i=0;i<128;i++){
          this.data[this.pos++]=Math.round(Math.min(1,Math.max(-1,a?.[i]||0))*32767);
          this.data[this.pos++]=Math.round(Math.min(1,Math.max(-1,b?.[i]||0))*32767);
        }
        if(this.pos===this.data.length){
          this.port.postMessage({samples:this.data,frame:currentFrame+128-4096});
          this.pos=0;
        }
        return true;
      }
    }
    registerProcessor("tap",Tap);
  `],{type:'text/javascript'}));
  await output.audioWorklet.addModule(processor);
  URL.revokeObjectURL(processor);
  const tap=new AudioWorkletNode(output,'tap',{channelCount:2,channelCountMode:'explicit'});
  channels.connect(tap).connect(output.destination);
  tap.port.onmessage=({data})=>take.blocks.push(data);
  take.rate=output.sampleRate;
  take.offset=clock()-output.currentTime;
  take.getAudio=(first,count)=>{
    const parts=take.blocks.slice(first,first+count);
    return btoa(parts.map(p=>String.fromCharCode(...new Uint8Array(p.samples.buffer))).join(''));
  };
  const connect=AudioNode.prototype.connect;
  const clients=new WeakSet();
  AudioNode.prototype.connect=function(dest,...args){
    if(this instanceof AudioBufferSourceNode && dest===output.destination){
      const customer=clients.has(this);
      connect.call(this,channels,0,customer?1:0);
      note(customer?'customer_audio':'agent_audio',{duration:this.buffer.duration});
    }
    return connect.call(this,dest,...args);
  };
  const cloneMic=()=>new MediaStream(microphone.stream.getAudioTracks().map(t=>t.clone()));
  navigator.mediaDevices.getUserMedia=async()=>cloneMic();

  const panel=document.createElement('div');
  panel.innerHTML='<div id="live"><b>● &nbsp; REC</b><strong id="elapsed"></strong><span>1× &nbsp; / &nbsp; Continuous take</span></div><div id="turnInfo"><strong id="stage"></strong><div id="transcript"></div></div>';
  panel.id='capture';
  document.body.append(panel);
  const style=document.createElement('style');
  style.textContent='body{background:#f4f6fa}.desk{height:610px}.title{margin:17px 0}.bubble{font-size:16px}.wrap{width:min(1210px,94%)}#capture{position:fixed;bottom:0;left:0;right:0;display:flex;align-items:center;gap:38px;height:116px;color:white;background:#15243d;padding:0 6%;box-sizing:border-box}#live{display:grid;grid-template-columns:88px 116px;align-items:center;gap:6px}#live b{color:#ff968b;font-size:16px}#elapsed{font:600 24px Consolas,monospace}#live span{grid-column:span 2;color:#c0cee4;font-size:15px}#turnInfo{border-left:1px solid #52627b;padding-left:36px}#stage{font-size:16px;color:#96edcf}#transcript{font-size:20px;margin-top:4px;line-height:1.32}';
  document.head.append(style);
  let pending=false, last='', customerSpeaking=false;
  take.ready=true;
  take.subtitle='Local AI customer  /  Local Whisper  /  Kokoro';
  take.stage='Preparing the opening question';
  setInterval(async()=>{
    const now=clock();
    $('elapsed').textContent=[Math.floor(now/60),Math.floor(now%60)].map(x=>String(x).padStart(2,'0')).join(':')+'.'+Math.floor(now*10)%10;
    if(current && current.trace_id!==last){
      last=current.trace_id;
      note('reply',{reply:current.reply,phase:current.phase,ai:current.ai,result:current.result});
      take.stage='Shramii  /  Generating voice';
      take.subtitle=current.reply;
    }
    if(utterance && $('status').textContent.includes('speaking'))take.stage='Shramii  /  Speaking';
    if(current?.phase==='done'&&!utterance&&!busy&&!take.done){
      take.stage='Conversation ended  /  '+current.result;
      take.done=now;
    }
    if(customerSpeaking)take.stage='AI customer  /  Speaking';
    $('stage').textContent=take.stage;
    $('transcript').textContent=take.subtitle;
    if(!current||pending||take.done||!recognition||!$('mic').classList.contains('listening'))return;
    if(take.answered===current.trace_id)return;
    take.answered=current.trace_id;
    pending=true;
    try{
      take.stage='AI customer  /  Thinking and generating voice';
      take.subtitle='Responding to the last question in real time';
      const reply=await window.customerTurn(current.reply);
      const bytes=Uint8Array.from(atob(reply.wav),x=>x.charCodeAt(0));
      const src=output.createBufferSource();
      src.buffer=await output.decodeAudioData(bytes.buffer);
      clients.add(src);
      src.connect(microphone);
      src.connect(output.destination);
      if(!recognition && paused)$('mic').click();
      for(let n=0;n<100&&!$('mic').classList.contains('listening');n++)await new Promise(r=>setTimeout(r,50));
      take.subtitle=reply.text;
      take.said.push(reply.text);
      customerSpeaking=true;
      note('customer',{text:reply.text});
      src.onended=()=>{
        customerSpeaking=false;
        take.stage='Shramii  /  Listening and processing';
        note('customer_end');
      };
      src.start(output.currentTime+.16);
    }catch(err){take.error=String(err)}
    finally{pending=false}
  },60);
})()
