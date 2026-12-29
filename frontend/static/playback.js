// Keep one audio context unlocked by the Voice button. Only the active turn can play.
let output;
function unlockVoice(){
  output??=new AudioContext();
  return output.resume();
}
function phrases(text){
  return text.replaceAll(' • ',' ').split(/(?<=[.!?])\s+/).flatMap(sentence=>{
    const parts=[];
    let part='';
    for(const word of sentence.split(/\s+/)){
      if(part&&part.length+word.length>210){parts.push(part);part=''}
      part=part?part+' '+word:word;
    }
    if(part)parts.push(part);
    return parts;
  });
}
async function requestSpeech(text,signal){
  const response=await fetch('/speak',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({text}),signal});
  if(!response.ok)throw Error('Kokoro unavailable. Run python -m scripts.setup_tts or choose Browser voice.');
  return output.decodeAudioData(await response.arrayBuffer());
}
function playClip(buffer,signal){
  return new Promise((resolve,reject)=>{
    if(signal.aborted)return resolve();
    const node=output.createBufferSource();
    node.buffer=buffer;
    node.connect(output.destination);
    const cancel=()=>node.stop();
    signal.addEventListener('abort',cancel,{once:true});
    node.onended=()=>{
      signal.removeEventListener('abort',cancel);
      node.disconnect();
      resolve();
    };
    node.start();
  });
}
async function playNeural(text,signal){
  await unlockVoice();
  const lines=phrases(text);
  // Request the next line as soon as playback begins, without waiting on the entire reply.
  let playing=Promise.resolve();
  for(const line of lines){
    if(signal.aborted)return;
    const clip=await requestSpeech(line,signal);
    await playing;
    if(signal.aborted)return;
    status('Shramii is speaking…');
    playing=playClip(clip,signal);
  }
  await playing;
}
