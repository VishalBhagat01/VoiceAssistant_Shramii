// Deliver 40 ms packets to the UI. Never play microphone input through the speakers.
class VoiceCapture extends AudioWorkletProcessor {
  constructor(){
    super();
    this.packet=new Float32Array(640);
    this.used=0;
  }
  process(inputs){
    const mono=inputs[0]?.[0];
    if(mono)for(const sample of mono){
      this.packet[this.used++]=sample;
      if(this.used===this.packet.length){
        this.port.postMessage(this.packet);
        this.used=0;
      }
    }
    return true;
  }
}
registerProcessor('voice-capture',VoiceCapture);
