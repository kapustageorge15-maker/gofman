'use strict';
(()=>{
const el=id=>document.getElementById(id), player=el('radioAudio');
const tracks=[
 {name:'Midnight Deal',genre:'Lo-fi jazz · 84 BPM',file:'radio-midnight.mp3'},
 {name:'Velvet Room',genre:'Lounge · 100 BPM',file:'radio-velvet.mp3'},
 {name:'Neon River',genre:'Synthwave · 112 BPM',file:'radio-neon.mp3'},
 {name:'Last Light',genre:'Downtempo · 76 BPM',file:'radio-sunset.mp3'}
];
let index=0,volume=35;try{const data=JSON.parse(localStorage.getItem('trahanie-radio'));if(Number.isInteger(data?.index)&&data.index>=0&&data.index<tracks.length)index=data.index;if(Number.isFinite(data?.volume))volume=Math.max(0,Math.min(100,data.volume))}catch{}
function save(){try{localStorage.setItem('trahanie-radio',JSON.stringify({index:index<4?index:0,volume}))}catch{}}
function clock(seconds){if(!Number.isFinite(seconds))return '0:00';return Math.floor(seconds/60)+':'+String(Math.floor(seconds%60)).padStart(2,'0')}
function update(){el('radioPlay').textContent=player.paused?'▶ Играть':'Ⅱ Пауза';el('radioButton').setAttribute('aria-pressed',String(!player.paused));el('radioClock').textContent=clock(player.currentTime)+' / '+clock(player.duration);el('radioProgress').value=player.duration?Math.floor(1000*player.currentTime/player.duration):0;el('radioProgress').disabled=!Number.isFinite(player.duration);Array.from(el('radioTracks').children).forEach((b,i)=>b.setAttribute('aria-pressed',String(i===index)))}
async function play(){el('radioError').textContent='';try{await player.play()}catch(e){if(e.name!=='AbortError')el('radioError').textContent='Не удалось включить трек. Попробуйте ещё раз.'}update()}
function select(i,autoplay){index=(i+tracks.length)%tracks.length;const t=tracks[index];player.src=t.url||'/'+t.file;el('radioTitle').textContent=t.name;el('radioGenre').textContent=t.genre;el('radioError').textContent='';save();update();if(autoplay)play()}
function drawTracks(){el('radioTracks').replaceChildren();tracks.forEach((t,i)=>{const b=document.createElement('button'),name=document.createElement('b'),genre=document.createElement('span');b.className='radio-track';name.textContent=t.name;genre.textContent=t.genre;b.append(name,genre);b.onclick=()=>{if(i===index)play();else select(i,true)};el('radioTracks').append(b)});update()}
drawTracks();
el('radioFiles').onchange=()=>{const files=Array.from(el('radioFiles').files).filter(f=>f.type.startsWith('audio/')||/\.(mp3|wav|ogg|m4a|flac|aac)$/i.test(f.name));if(!files.length)return;const first=tracks.length;for(const f of files){tracks.push({name:f.name.replace(/\.[^.]+$/,''),genre:'Мой трек',url:URL.createObjectURL(f)})}drawTracks();select(first,true);el('radioFiles').value=''};
el('radioButton').onclick=()=>el('radioDialog').showModal();el('closeRadio').onclick=()=>el('radioDialog').close();el('radioPlay').onclick=()=>player.paused?play():player.pause();el('radioPrev').onclick=()=>select(index-1,true);el('radioNext').onclick=()=>select(index+1,true);el('radioProgress').oninput=()=>{if(Number.isFinite(player.duration))player.currentTime=player.duration*Number(el('radioProgress').value)/1000};el('radioVolume').value=volume;player.volume=volume/100;el('radioVolume').oninput=()=>{volume=Number(el('radioVolume').value);player.volume=volume/100;save()};for(const event of ['timeupdate','durationchange','play','pause'])player.addEventListener(event,update);player.addEventListener('ended',()=>select(index+1,true));player.addEventListener('error',()=>{el('radioError').textContent='Аудиофайл не загрузился. Проверьте обновление сайта.';update()});select(index,false);
// Optional shared playlist: only administrator-supplied licensed MP3 files.
fetch('/radio-playlist.json').then(r=>r.ok?r.json():[]).then(list=>{if(!Array.isArray(list))return;for(const t of list.slice(0,100)){if(typeof t?.name==='string'&&typeof t.file==='string'&&/^cover-[a-zA-Z0-9_-]{1,80}\.mp3$/.test(t.file))tracks.push({name:t.name.slice(0,120),genre:String(t.genre||'Кавер с вокалом').slice(0,80),file:t.file})}drawTracks()}).catch(()=>{});
})();
