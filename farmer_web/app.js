'use strict';
const $=id=>document.getElementById(id);
const keys='crop title desc add tip take upload check result next listen share print again privacy notice back invalid busy fail silent stop'.split(' ');
const strings={
en:['Maize leaf check','How is your maize growing?','Check a leaf for signs of disease and get guidance in your language.','Add a leaf photo','Use daylight. Keep one maize leaf in focus and centre the damaged area.','Take photo','Upload photo','Check leaf','Photo result','What to do next','Listen','Share text','Print / PDF','Check another leaf','Photos are processed without saving.','Test version. Confirm with a local adviser before treatment.','Back','Choose a clear JPG or PNG up to 8 MiB and 12 megapixels.','Checking your leaf…','Could not complete that. Please try again.','No matching voice on this device.','Stop'],
pcm:['Check maize leaf','How your maize dey grow?','Check if disease dey the leaf and get advice for your language.','Add leaf picture','Use daylight. Make one maize leaf show clear. Put the damaged part for middle.','Snap picture','Pick picture','Check leaf','Wetin we see','Wetin to do next','Listen','Share message','Print / PDF','Check another leaf','We no dey save your picture.','Na test version. Ask farm adviser before you treat am.','Go back','Pick clear JPG or PNG wey no pass 8 MiB and 12 megapixels.','We dey check am…','E no work. Try again.','Your device no get voice for this language.','Stop'],
ha:['Duba ganyen masara','Yaya masararka take girma?','Duba alamun cuta a ganye kuma sami shawara a harshenka.','Saka hoton ganye','Yi amfani da hasken rana. A nuna ganye guda ɗaya a fili, inda ya lalace a tsakiya.','Ɗauki hoto','Zaɓi hoto','Duba ganye','Sakamako','Abin da za a yi','Saurara','Raba saƙo','Buga / PDF','Duba wani ganye','Ba ma adana hotuna.','Gwaji ne. Tuntuɓi mai ba da shawarar noma kafin magani.','Koma','Zaɓi hoton JPG ko PNG da bai wuce 8 MiB da megapixel 12 ba.','Ana duba ganye…','Ba a yi nasara ba. Sake gwadawa.','Babu muryar wannan harshe a na’urar.','Tsaya'],
yo:['Ṣàyẹ̀wò ewé àgbàdo','Báwo ni àgbàdo rẹ ṣe ń dàgbà?','Ṣàyẹ̀wò ewé fún àmì àrùn, kí o sì gba ìmọ̀ràn ní èdè rẹ.','Fi àwòrán ewé sílẹ̀','Lo ìmọ́lẹ̀ ọjọ́. Jẹ́ kí ewé kan hàn kedere, kí ibi tó bà jẹ́ wà ní àárín.','Ya fọ́tò','Yan fọ́tò','Ṣàyẹ̀wò ewé','Àbájáde','Ohun tó yẹ kí o ṣe','Fetí sílẹ̀','Pín ọ̀rọ̀','Tẹ̀ / PDF','Ṣàyẹ̀wò ewé mìíràn','A kì í fi fọ́tò rẹ pamọ́.','Ẹ̀dà ìdánwò. Béèrè lọ́wọ́ olùdámọ̀ràn iṣẹ́ àgbẹ̀ kí o tó ṣe ìtọ́jú.','Padà','Yan JPG tàbí PNG tí kò ju 8 MiB àti megapixel 12 lọ.','À ń ṣàyẹ̀wò ewé…','Ó kùnà. Gbìyànjú lẹ́ẹ̀kan sí i.','Kò sí ohùn èdè yìí lórí ẹ̀rọ yìí.','Dúró'],
ig:['Lelee akwụkwọ ọka','Kedu ka ọka gị si eto?','Lelee akwụkwọ maka ihe ịrịba ama ọrịa ma nweta ndụmọdụ n’asụsụ gị.','Tinye foto akwụkwọ','Jiri ìhè ehihie. Gosi otu akwụkwọ nke ọma, debe akụkụ mebiri emebi n’etiti.','See foto','Họrọ foto','Lelee akwụkwọ','Nsonaazụ','Ihe ị ga-eme','Gee ntị','Kekọrịta','Bipụta / PDF','Lelee akwụkwọ ọzọ','Anyị anaghị echekwa foto gị.','Nke a bụ nnwale. Jụọ onye ndụmọdụ ọrụ ugbo tupu ọgwụgwọ.','Laghachi','Họrọ JPG ma ọ bụ PNG na-erughị 8 MiB na megapixel 12.','Anyị na-elele akwụkwọ…','Ọ gaghị nke ọma. Nwaa ọzọ.','Ngwaọrụ a enweghị olu maka asụsụ a.','Kwụsị']
};
const lang=()=>$('language').value;
const t=key=>strings[lang()][keys.indexOf(key)];
let file,url,report,feedback='',reading=null,serial=0;
let accounts, historyCursor, saving = false;
const redirectUri = location.origin + '/';
const accountStatus = text => { $('accountStatus').textContent = text; };
const sessionToken = () => {
 const stored = JSON.parse(sessionStorage.getItem('agrilens.session') || 'null');
 return stored?.expires > Date.now() ? stored.token : '';
};
function syncAccount(){
 const signedIn = Boolean(accounts && sessionToken());
 $('accountBar').hidden = !accounts;
 $('signIn').hidden = signedIn;
 $('signOut').hidden = $('openHistory').hidden = !signedIn;
 $('savePanel').hidden = !accounts || !file || !report || Boolean(report.saved);
 $('photoConsent').hidden = !signedIn;
 $('saveResult').textContent = signedIn ? 'Save diagnosis' : 'Sign in to save diagnoses';
 $('saveResult').disabled = saving;
}
const speech=window.speechSynthesis;
function voice(){
 return speech?.getVoices().find(v=>v.localService && v.lang.toLowerCase().split(/[-_]/)[0]===lang());
}
function stop(){
 if(reading){reading=null;speech.cancel();}
 $('listen').textContent=t('listen');
}
function audio(){
 $('listen').hidden=!voice();
 $('voice').textContent=voice()?'':t('silent');
}
function draw(){
 document.documentElement.lang=lang();
 document.querySelectorAll('[data-t]').forEach(el=>el.textContent=t(el.dataset.t));
 if(accounts) $('photoPrivacy').textContent = 'Guest checks are temporary. Only you can open your saved results.';
 $('feedback').textContent=feedback?t(feedback):'';
 $('entry').hidden=!!report;
 $('result').hidden=!report;
 document.body.classList.toggle('done',!!report);
 $('check').hidden=!file;
 for(const id of ['take','upload','formats','leaf']) $(id).toggleAttribute('hidden',!!file);
 $('preview').hidden=$('remove').hidden=!file;
 $('remove').ariaLabel=t('back');
 $('check').disabled=feedback==='busy';
 syncAccount();
 if(report){
  const msg=report.messages[lang()];
  $('name').textContent=msg.title;
  const guide=report.guidance?.messages[lang()];
  $('detail').textContent=guide?.description || msg.description;
  $('detail').hidden=!$('detail').textContent;
  $('action').textContent=msg.action;
  $('guidance').hidden=!guide;
  const label=report.guidance?.label;
  $('treatmentTitle').textContent=guide?.treatment_title || '';
  $('treatmentText').textContent=guide?.treatment || '';
  $('preventionTitle').textContent=guide?.prevention_title || '';
  $('preventionText').textContent=guide?.prevention || '';
  $('labelInfo').hidden=!label;
  $('ingredientTitle').textContent=label?guide.ingredient_title:'';
  $('ingredients').textContent=label?label.ingredients.join(' + '):'';
  $('product').textContent=label?label.product+' · NAFDAC '+label.registration:'';
  audio();
 }
}
function choose(image){
 stop();serial++;feedback='';report=null;
 $('keepPhoto').checked=false;
 accountStatus('');
 if(url)URL.revokeObjectURL(url);
 $('preview').removeAttribute('src');$('resultPhoto').removeAttribute('src');
 file=image;
 if(image){
  if(!['image/jpeg','image/png'].includes(image.type)||image.size>8388608||!image.size){
   file=null;feedback='invalid';
  }else{url=URL.createObjectURL(image);$('preview').src=url;}
 }
 draw();
}
$('language').onchange=()=>{stop();draw();};
$('remove').onclick=$('again').onclick=()=>{choose(null);window.scrollTo(0,0);};
$('upload').onclick=()=>$('file').click();
for(const picker of [$('camera'),$('file')]){
 picker.onchange=()=>{if(picker.files.length)choose(picker.files[0]); picker.value='';};
}
$('drop').ondragover=e=>{e.preventDefault();$('drop').classList.add('active');};
$('drop').ondragleave=()=>$('drop').classList.remove('active');
$('drop').ondrop=e=>{e.preventDefault();$('drop').classList.remove('active');choose(e.dataTransfer.files[0]);};
$('check').onclick=async()=>{
 if(!file||feedback==='busy')return;
 const id=serial;feedback='busy';draw();
 const controller=new AbortController();
 const timer=setTimeout(()=>controller.abort(),45000);
 try{
  const r=await fetch('/api/check',{method:'POST',body:file,signal:controller.signal,
    headers:{'Content-Type':file.type,'X-AgriLens':'farmer','X-AgriLens-Language':lang()}});
  if(!r.ok){if(id===serial)feedback=r.status<500?'invalid':'fail';return;}
  const value=await r.json();
  if(id!==serial)return;
  report=value;feedback='';$('resultPhoto').src=url;window.scrollTo(0,0);
 }catch{if(id===serial)feedback='fail';}
 finally{clearTimeout(timer);if(id===serial)draw();}
};
const video=document.querySelector('video');
function closeStream(){video.srcObject?.getTracks().forEach(track=>track.stop());video.srcObject=null;}
$('cam').onclose=closeStream;
$('close').onclick=()=>$('cam').close();
$('take').onclick=async()=>{
 if(!navigator.mediaDevices?.getUserMedia)return $('camera').click();
 $('take').disabled=true;
 try{
  video.srcObject=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false});
  $('snap').disabled=!video.videoWidth;
  video.onloadedmetadata=()=>{$('snap').disabled=false;};
  $('cam').showModal();
 }catch{closeStream();$('camera').click();}
 finally{$('take').disabled=false;}
};
$('snap').onclick=()=>{
 const canvas=document.createElement('canvas');
 canvas.width=video.videoWidth;canvas.height=video.videoHeight;
 canvas.getContext('2d').drawImage(video,0,0);
 $('cam').close();canvas.toBlob(choose,'image/jpeg',.93);
};
function summary(){
 const ids=['name','detail','action','treatmentTitle','treatmentText','ingredientTitle',
            'ingredients','product','preventionTitle','preventionText'];
 return [...ids.map(id=>$(id).textContent),t('notice')].filter(Boolean).join('\n');
}
$('print').onclick=()=>window.print();
$('share').onclick=async()=>{
 const text=summary();
 try{
  if(navigator.share)await navigator.share({title:'AgriLens',text});
  else window.prompt(t('share'),text);
 }catch(e){if(e.name!=='AbortError')window.prompt(t('share'),text);}
};
$('listen').onclick=()=>{
 if(reading)return stop();
 const v=voice();if(!v)return audio();
 const clip=new SpeechSynthesisUtterance(summary());
 clip.lang=v.lang;clip.voice=v;clip.rate=.92;reading=clip;
 clip.onend=()=>{if(reading===clip)stop();};
 clip.onerror=()=>{if(reading===clip){stop();$('voice').textContent=t('silent');}};
 $('listen').textContent=t('stop');speech.speak(clip);
};
speech?.addEventListener('voiceschanged',audio);
window.addEventListener('pagehide',()=>{stop();closeStream();});
draw();

function base64url(bytes){
 return btoa(String.fromCharCode(...bytes)).replaceAll('+','-').replaceAll('/','_').replace(/=+$/, '');
}

async function signIn(){
 const verifier = base64url(crypto.getRandomValues(new Uint8Array(32)));
 const state = base64url(crypto.getRandomValues(new Uint8Array(24)));
 const hash = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier));
 sessionStorage.setItem('agrilens.oauth', JSON.stringify({verifier,state,at:Date.now()}));
 const target = new URL('/oauth2/authorize', accounts.login);
 target.search = new URLSearchParams({client_id:accounts.clientId, redirect_uri:redirectUri,
   response_type:'code', scope:'openid', state, code_challenge:base64url(new Uint8Array(hash)),
   code_challenge_method:'S256'});
 location.assign(target);
}

async function initializeAccount(){
 const params = new URLSearchParams(location.search);
 const code = params.get('code');
 const state = params.get('state');
 if (code || params.has('error')) history.replaceState(null,'',location.pathname);
 try {
  const config = await fetch('/api/account-config');
  if(!config.ok) throw new Error('Account configuration unavailable');
  accounts = await config.json();
  if (code && accounts) {
   const flow = JSON.parse(sessionStorage.getItem('agrilens.oauth') || 'null');
   sessionStorage.removeItem('agrilens.oauth');
   if (!flow || flow.state !== state || Date.now() - flow.at > 900000) throw new Error('Invalid sign-in state');
   const token = await fetch(new URL('/oauth2/token', accounts.login), {method:'POST',
    headers:{'Content-Type':'application/x-www-form-urlencoded'},
    body:new URLSearchParams({grant_type:'authorization_code',code,client_id:accounts.clientId,
      redirect_uri:redirectUri,code_verifier:flow.verifier})});
   if (!token.ok) throw new Error('Token exchange failed');
   const value = await token.json();
   if (!value.access_token || !Number.isFinite(value.expires_in)) throw new Error('Invalid token result');
   sessionStorage.setItem('agrilens.session', JSON.stringify(
     {token:value.access_token,expires:Date.now() + value.expires_in*1000}));
   accountStatus('Signed in. Check a leaf, then save the diagnosis.');
  } else if (params.has('error')) {
   sessionStorage.removeItem('agrilens.oauth');
   accountStatus('Sign-in did not finish. You can try again.');
  }
 } catch {
  if (code) accountStatus('Could not finish signing in. Please try again.');
 }
 draw();
}

async function accountRequest(path, options = {}){
 const response = await fetch(path,{...options,headers:{...options.headers,
   Authorization:'Bearer ' + sessionToken(),'X-AgriLens':'farmer'}});
 if(response.status === 401){
  sessionStorage.removeItem('agrilens.session');
  syncAccount();
  throw new Error('Please sign in again.');
 }
 if(!response.ok) throw new Error('Could not complete that request. Please try again.');
 return response;
}

$('signIn').onclick = () => signIn().catch(() => accountStatus('Could not start sign-in. Please try again.'));
$('signOut').onclick = () => {
 sessionStorage.removeItem('agrilens.session');
 const target = new URL('/logout',accounts.login);
 target.search = new URLSearchParams({client_id:accounts.clientId,logout_uri:redirectUri});
 location.assign(target);
};
$('saveResult').onclick = async () => {
 if (!sessionToken()) { $('signIn').click(); return; }
 if (!file || saving) return;
 const id = serial;
 saving = true;
 syncAccount();
 accountStatus('Saving diagnosis…');
 try {
  const response = await accountRequest('/api/check',{method:'POST',body:file,headers:{
   'Content-Type':file.type,'X-AgriLens-Language':lang(),'X-AgriLens-Save':'1',
   'X-AgriLens-Keep-Photo':$('keepPhoto').checked?'1':'0'}});
  const result = await response.json();
  if (id === serial) report = result;
  accountStatus('Diagnosis saved. Open My diagnoses to see it again.');
 } catch (error) { accountStatus(error.message); }
 finally { saving = false; draw(); }
};

async function loadHistory(append=false){
 $('historyMore').disabled = true;
 $('historyStatus').textContent = 'Loading…';
 try {
  const query = append && historyCursor ? '?before='+encodeURIComponent(historyCursor) : '';
  const result = await (await accountRequest('/api/history'+query)).json();
  if (!append) $('historyList').replaceChildren();
  for (const record of result.records) {
   const row = document.createElement('li');
   const open = document.createElement('button');
   open.className = 'light';
   open.textContent = record.title + ' · ' + new Date(record.created).toLocaleDateString();
   const remove = document.createElement('button');
   remove.className = 'light';
   remove.textContent = 'Delete';
   const path = '/api/history/'+encodeURIComponent(record.record_id);
   open.onclick = async () => {
    try {
     const saved = await (await accountRequest(path)).json();
     let photo;
     if (saved.photo) {
      try { photo = await (await accountRequest(path+'/photo')).blob(); } catch { /* Photo may have expired. */ }
     }
     choose(null);
     report = saved.result;
     $('language').value = saved.language;
     if (photo) { url = URL.createObjectURL(photo); $('resultPhoto').src = url; }
     accountStatus('Saved result from ' + new Date(saved.created).toLocaleDateString());
     $('historyDialog').close();
     draw();
    } catch (error) { $('historyStatus').textContent = error.message; }
   };
   remove.onclick = async () => {
    if (!window.confirm('Delete this saved diagnosis?')) return;
    try {
     await accountRequest(path,{method:'DELETE'});
     choose(null);
     await loadHistory();
    } catch (error) { $('historyStatus').textContent = error.message; }
   };
   row.append(open,remove);
   $('historyList').append(row);
  }
  historyCursor = result.next;
  $('historyMore').hidden = !historyCursor;
  $('historyStatus').textContent = $('historyList').children.length ? '' : 'No saved diagnoses yet.';
 } catch (error) { $('historyStatus').textContent = error.message; }
 finally { $('historyMore').disabled = false; }
}
$('openHistory').onclick = () => { $('historyList').replaceChildren(); $('historyDialog').showModal(); loadHistory(); };
$('historyMore').onclick = () => loadHistory(true);
$('historyClose').onclick = () => $('historyDialog').close();
initializeAccount();
