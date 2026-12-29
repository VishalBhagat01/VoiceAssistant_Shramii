// Match the subset of SpeechRecognition used by the conversation controls.
class LocalWhisper {
  constructor(){
    this.controller=new AbortController();
    this.audio=new Float32Array(16000*30);
    this.size=0;
    this.elapsed=0;
    this.voiced=0;
    this.quiet=0;
    this.nextPreview=16000*1.4;
  }
  async start(){
    try{
      this.context=new AudioContext({sampleRate:16000});
      await this.context.resume();
      await this.context.audioWorklet.addModule('/static/capture.js');
      if(this.controller.signal.aborted)return;
      this.stream=await navigator.mediaDevices.getUserMedia({audio:{
        channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true
      }});
      if(this.controller.signal.aborted){this.release();return}
      this.node=new AudioWorkletNode(this.context,'voice-capture');
      this.node.port.onmessage=e=>this.packet(e.data);
      this.context.createMediaStreamSource(this.stream).connect(this.node).connect(this.context.destination);
      this.onstart();
    }catch(error){
      this.release();
      if(!this.controller.signal.aborted)
        this.onerror({error:error.name==='NotAllowedError'?'not-allowed':'audio-capture'});
    }
  }
  release(){
    if(this.node){
      this.node.port.onmessage=null;
      this.node.disconnect();
    }
    this.stream?.getTracks().forEach(track=>track.stop());
    if(this.context&&this.context.state!=='closed')this.context.close();
  }
  abort(){
    this.controller.abort();
    this.release();
  }
  packet(samples){
    if(this.finished||this.controller.signal.aborted)return;
    const rms=Math.sqrt(samples.reduce((total,x)=>total+x*x,0)/samples.length);
    this.audio.set(samples,this.size);
    this.size+=samples.length;
    this.elapsed+=samples.length;
    if(rms>0.012){
      this.voiced++;
      this.quiet=0;
    }else this.quiet++;
    if(this.voiced<3&&this.elapsed>=16000*8)return this.onerror({error:'no-speech'});
    if(this.voiced<3&&this.quiet>=8){
      // Keep a short lead-in instead of transcribing seconds of initial silence.
      this.audio.copyWithin(0,this.size-3200,this.size);
      this.size=3200;
      this.voiced=0;
    }
    if((this.voiced>=3&&this.quiet>=14)||this.elapsed>=16000*27){
      this.finished=true;
      this.release();
      this.decode(true);
    }else if(this.voiced>=3&&!this.pending&&this.size>=this.nextPreview&&this.quiet<3){
      this.nextPreview=this.size+16000*1.4;
      this.decode(false);
    }
  }
  async decode(final){
    this.pending=true;
    const {signal}=this.controller;
    try{
      const language=this.lang.startsWith('hi')?'hi':'en';
      const response=await fetch('/transcribe?language='+language,{
        method:'POST',body:this.audio.slice(0,this.size),signal
      });
      if(!response.ok)throw Error('local-whisper');
      const {text}=await response.json();
      if(signal.aborted||(!final&&this.finished))return;
      if(!text){
        if(final)this.onerror({error:'no-speech'});
        return;
      }
      const result=[{transcript:text}];
      result.isFinal=final;
      this.onresult({results:[result]});
    }catch(error){
      if(!signal.aborted&&(final||!this.finished))this.onerror({error:'local-whisper'});
    }finally{this.pending=false}
  }
}
