const $ = id => document.getElementById(id);
const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
let data, current, tab='schedule', voice=false, socket, busy=false, recognition;
function add(parent,tag,text,cls=''){
  const node=document.createElement(tag);
  node.textContent=text; node.className=cls; parent.append(node); return node;
}
function show(){
  const box=$('content'); box.replaceChildren();
  $('queue').textContent='Waitlist · '+data.queue.length;
  for(const id of ['schedule','queue','decision']) $(id).classList.toggle('selected',id===tab);
  if(tab==='decision'){
    if(!current) return;
    for(const [label,value] of [['Decision',current.result],['Reason',current.reason],
      ['Extracted details',JSON.stringify(current.details,null,2)],['Trace ID',current.trace_id]]){
      add(box,'h3',label); add(box,'pre',value);
    }
    return;
  }
  let last;
  if(tab==='queue') add(box,'h3','First eligible customer gets the opening');
  (tab==='queue'?data.queue:data.rows).forEach((r,i)=>{
    if(r.technician!==last){add(box,'h3',r.technician); last=r.technician}
    const row=add(box,'div','','slot');
    add(row,'span',tab==='queue'?'#'+(i+1):data.windows[r.period]);
    add(row,'b',r.name||r.customer||'Available');
    add(row,'em',r.status|| (r.name?r.period:'open'),r.status||'open');
  });
}
async function refresh(){
  data=await (await fetch('/schedule')).json();
  if(!$('person').length) for(const p of data.customers) $('person').add(new Option(p.name,p.id));
  $('date').textContent=new Date(data.rows[0].day+'T12:00:00').toLocaleDateString('en-US',
    {weekday:'long',month:'long',day:'numeric'})+'   ·   '+data.rows.filter(r=>r.customer).length+' visits   ·   3 technicians';
  show();
}
let utterance, retryTimer, speechTimer, submitTimer, paused=false;
const line=$('line');
const status = message => { $('status').textContent=message; };
const errors = {
  'local-whisper':'Local Whisper unavailable. Run python -m scripts.setup_speech or select Browser speech.',
  'not-allowed':'Microphone blocked. Allow microphone access in site settings, then tap Speak.',
  'service-not-allowed':'Speech recognition is blocked by this browser. Try Chrome on localhost.',
  'audio-capture':'No microphone available. Check your input device and Windows microphone permissions.',
  'network':'Speech recognition lost its network connection. Check your connection and tap Speak.',
  'language-not-supported':'Try a different speech language, then tap Speak.'
};
function stopAudio(){
  clearTimeout(submitTimer);
  submitTimer=null;
  clearTimeout(retryTimer);
  clearTimeout(speechTimer);
  const old=recognition;
  recognition=null;
  utterance?.abort?.();
  utterance=null;
  old?.abort();
  window.speechSynthesis?.cancel();
  $('mic').textContent='Speak';
  $('mic').classList.remove('listening');
}
function pause(message){
  paused=true;
  stopAudio();
  status(message);
}
function listen(retries=1){
  if(!voice||paused||busy||recognition||utterance||!current||current.phase==='done')return;
  if(line.value.trim())return pause('Send or clear your draft before speaking.');
  clearTimeout(retryTimer);
  if($('engine').value==='browser'&&!Speech)return pause('Browser speech unavailable. Select Local Whisper.');
  const rec=$('engine').value==='local'?new LocalWhisper():new Speech();
  recognition=rec;
  rec.lang=$('language').value;
  rec.continuous=false;
  rec.interimResults=true;
  $('mic').textContent='Pause';
  status('Starting microphone…');
  function silence(){
    if(rec!==recognition)return;
    if(line.value.trim())return pause('Speech ended early. Edit and send the draft, or clear it to retry.');
    stopAudio();
    if(!retries)return pause('No speech detected. Check your microphone and tap Speak.');
    status('No speech detected. Listening again…');
    retryTimer=setTimeout(()=>listen(retries-1),400);
  }
  rec.onstart=()=>{
    if(rec!==recognition)return;
    clearTimeout(speechTimer);
    $('mic').classList.add('listening');
    status('Listening… Speak now');
    speechTimer=setTimeout(silence,30000);
  };
  rec.onresult=e=>{
    if(rec!==recognition)return;
    const results=Array.from(e.results);
    const text=results.map(r=>r[0].transcript.trim()).join(' ').trim();
    if(!text)return;
    line.value=text;
    line.scrollLeft=line.scrollWidth;
    if(!results.every(r=>r.isFinal))return status('Listening…');
    stopAudio();
    if(text.length>line.maxLength)return pause('Shorten your reply to 500 characters before sending.');
    // Show even final-only results before using the same submit path as typed input.
    status('Sending…');
    $('mic').textContent='Pause';
    submitTimer=setTimeout(()=>{
      if(voice&&!paused&&line.value===text)line.form.requestSubmit();
    },180);
  };
  rec.onerror=e=>{
    if(rec!==recognition)return;
    if(e.error==='no-speech')return silence();
    pause(errors[e.error]||'Recognition stopped ('+e.error+'). Tap Speak to retry.');
  };
  rec.onend=silence;
  speechTimer=setTimeout(()=>pause('Microphone did not start. Check browser permissions and tap Speak.'),15000);
  try{rec.start()}catch(e){pause('Could not start microphone. Tap Speak to retry.')}
}
function speak(){
  if(!voice||paused||!current)return;
  stopAudio();
  const neural=$('speaker').value==='neural';
  const u=neural?new AbortController():new SpeechSynthesisUtterance(current.reply.replaceAll(' • ', ' '));
  utterance=u;
  status(neural?'Preparing local voice…':'Shramii is speaking…');
  function finished(){
    if(utterance!==u)return;
    clearTimeout(speechTimer);
    utterance=null;
    if(current.phase==='done')return status(current.result+' · '+current.reason);
    status('Starting microphone…');
    retryTimer=setTimeout(()=>listen(),110);
  }
  speechTimer=setTimeout(()=>{
    if(utterance===u)pause('Audio playback stalled. Tap Speak to respond.');
  },75000);
  if(neural){
    playNeural(current.reply,u.signal).then(finished).catch(error=>{
      if(utterance===u)pause(error.message);
    });
    return;
  }
  u.lang='en-IN';
  u.rate=1.06;
  const voices=speechSynthesis.getVoices().filter(v=>v.localService&&v.lang.startsWith('en'));
  const localVoice=voices.find(v=>v.lang==='en-IN')||voices.find(v=>v.default)||voices[0];
  if(localVoice)u.voice=localVoice;
  u.onend=finished;
  u.onerror=()=>{
    if(utterance===u)pause('Audio playback failed. Read the message and tap Speak.');
  };
  speechSynthesis.speak(u);
}
function sendVoice(body){
  return new Promise((resolve,reject)=>{
    if(!socket||socket.readyState!==WebSocket.OPEN)
      socket=new WebSocket((location.protocol==='https:'?'wss':'ws')+'://'+location.host+'/voice');
    const ws=socket;
    const timer=setTimeout(fail,60000);
    function clear(){
      clearTimeout(timer);
      ws.onopen=ws.onmessage=ws.onerror=ws.onclose=null;
    }
    function fail(){
      clear();
      ws.close();
      reject(Error('Voice connection lost. Check the schedule before retrying.'));
    }
    ws.onmessage=e=>{
      try{const result=JSON.parse(e.data);clear();resolve(result)}catch{fail()}
    };
    ws.onerror=ws.onclose=fail;
    if(ws.readyState===WebSocket.OPEN)ws.send(body);
    else ws.onopen=()=>ws.send(body);
  });
}
function bubble(text,mine){
  if(!mine){
    const source={generated:'Local AI',understood:'AI understood · verified reply',
      offline:'AI unavailable · fallback',guarded:'Checked fallback',rules:'Service reply'};
    add($('messages'),'div','Shramii · '+(source[current.ai]||'Service reply'),'label');
  }
  add($('messages'),'div',text,mine?'bubble me':'bubble');
  $('messages').scrollTop=$('messages').scrollHeight;
}
async function send(text=''){
  if(busy||current?.phase==='done')return;
  stopAudio();
  busy=true;
  $('person').disabled=$('reset').disabled=$('mic').disabled=true;
  if(text)bubble(text,true);
  $('status').textContent=text?'Shramii is thinking…':'Preparing your visit conversation…';
  $('choices').replaceChildren();
  const body=JSON.stringify({cid:Number($('person').value),conversation_id:current?.conversation_id,text});
  try{
    const r=voice?await sendVoice(body):await (await fetch('/turn',{method:'POST',
        headers:{'Content-Type':'application/json'},body})).json();
    if(!r.reply)throw Error(r.error||r.detail||'Try a new conversation');
    current=r; bubble(r.reply,false);
    const options={menu:['1 Confirm','2 Cancel','3 Reschedule','No answer'],period:['Morning','Midday','Afternoon','Evening'],
      review:['Yes','No'],cancel:['Yes','No'],offer:['Yes','No','Morning','Midday','Afternoon','Evening']};
    for(const label of options[r.phase]||[]) add($('choices'),'button',label).onclick=()=>send(/^\d/.test(label)?label[0]:label);
    $('status').textContent=r.phase==='done'?r.result+' · '+r.reason:voice?'Tap Speak to resume':'Text mode';
    $('line').disabled=$('mic').disabled=$('send').disabled=r.phase==='done';
    if(voice&&!paused)speak();
    show();
    if(['confirmed','waiting','cancelled'].includes(r.result)){
      refresh().catch(()=>status('Schedule refresh failed. Reload to see the latest openings.'));
    }
  }catch(e){pause(e.message)}
  finally{
    busy=false;
    $('person').disabled=$('reset').disabled=false;
    $('mic').disabled=!current||current.phase==='done';
  }
}
function start(){
  stopAudio(); paused=false;
  current=null; $('messages').replaceChildren(); $('line').value='';
  $('av').textContent=$('person').selectedOptions[0].text.split(' ').map(w=>w[0]).join('');
  send();
}
function mode(on){
  stopAudio(); paused=false;
  voice=on; $('mic').hidden=!voice;
  $('voiceMode').classList.toggle('selected',on); $('textMode').classList.toggle('selected',!on);
  if(!on)return status('Text mode');
  if(!busy)speak();
}
$('voiceMode').onclick=()=>{
  if(!window.isSecureContext)return status('Open this site on localhost or HTTPS for microphone access.');
  if($('speaker').value==='neural')unlockVoice();
  else if(!window.speechSynthesis)return status('Speech unavailable. Use text or try Chrome.');
  mode(true);
};
$('speaker').onchange=()=>{if(voice)$('voiceMode').click()};
$('textMode').onclick=()=>mode(false);
$('mic').onclick=()=>{
  if(busy)return;
  if(recognition||submitTimer)return pause(line.value.trim()?'Draft paused. Edit and send or clear it.':'Microphone paused. Tap Speak to resume.');
  stopAudio();
  paused=false;
  listen();
};
$('engine').onchange=$('language').onchange=()=>{
  if(recognition){stopAudio();listen()}
};
document.addEventListener('visibilitychange',()=>{
  if(document.hidden&&voice)pause('Voice paused. Tap Speak to resume.');
});
$('person').onchange=$('reset').onclick=start;
for(const id of ['schedule','queue','decision']) $(id).onclick=()=>{tab=id;show()};
line.oninput=()=>{
  if(voice&&(recognition||submitTimer))pause('Editing reply. Press Enter to send.');
};
line.form.onsubmit=e=>{
  e.preventDefault();
  const text=line.value.trim();
  if(busy||!text||current?.phase==='done')return;
  if(text.length>line.maxLength)return status('Shorten your reply to 500 characters before sending.');
  line.value='';
  send(text);
};
refresh().then(start).catch(()=>$('status').textContent='Schedule unavailable. Check the server.');
