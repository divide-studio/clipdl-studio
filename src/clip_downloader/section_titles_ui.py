"""Large section heading shown during the first three seconds of each range."""
INTRO_SCRIPT = r"""
function seedTopicIntro(track,title){
 if(!track.intro.topic_title_seeded&&title){
  if(!track.intro.title.trim())track.intro.title=title;
  track.intro.topic_title_seeded=true;
 }
}
"""
SCRIPT = INTRO_SCRIPT + r"""
var sectionTitleReady=true;
const sectionHeading=document.createElement('div');
sectionHeading.id='sectionHeading';
sectionHeading.hidden=true;
sectionHeading.setAttribute('aria-label','区間タイトル');
Object.assign(sectionHeading.style,{position:'absolute',zIndex:'9',boxSizing:'border-box',
 background:'rgba(6,10,17,.65)',color:'white',display:'flex',alignItems:'center',justifyContent:'center',
 pointerEvents:'none',overflow:'hidden',fontFamily:'Meiryo,sans-serif',fontWeight:'700'});
const sectionText=document.createElement('span');
Object.assign(sectionText.style,{whiteSpace:'nowrap',overflow:'hidden',textOverflow:'ellipsis',textAlign:'center',width:'100%'});
sectionHeading.append(sectionText);el('monitor').append(sectionHeading);
function activeSectionTitle(){
 if(!sectionTitleReady||outroActive||sequenceSeeking)return '';
 const part=sequence?.[sequenceIndex];
 if(part?.opening||part?.title)return '';
 const inRange=i=>i>=0&&ranges[i]&&ranges[i][0]<=v.currentTime&&v.currentTime<ranges[i][1];
 let index=part?.rangeIndex;
 if(index===undefined)index=inRange(selected)?selected:ranges.findIndex(([a,b])=>a<=v.currentTime&&v.currentTime<b);
 return inRange(index)&&v.currentTime-ranges[index][0]<3?(titles[index]||'').trim():'';
}
function sectionTopOffset(height,width){
 return activeSectionTitle()?Math.max(height*.04,height*92/720):height*.04;
}
function updateSectionTitle(){
 if(!sectionTitleReady||!v.videoWidth)return;
 const title=activeSectionTitle();
 sectionHeading.hidden=!title;sectionHeading.style.display=title?'flex':'none';
 if(!title)return;
 const scale=Math.min(v.clientWidth/v.videoWidth,v.clientHeight/v.videoHeight);
 const width=v.videoWidth*scale,height=v.videoHeight*scale;
 Object.assign(sectionHeading.style,{
  left:v.offsetLeft+(v.clientWidth-width)/2+'px',top:v.offsetTop+(v.clientHeight-height)/2+'px',
  width:width+'px',height:height*88/720+'px',padding:'0 '+width*32/1920+'px',
  fontSize:height*48/720+'px'});
 sectionText.textContent=title;
}
function refreshSectionTitles(){if(!sectionTitleReady)return;updateSectionTitle();placeIcon()}
new ResizeObserver(updateSectionTitle).observe(el('monitor'));
onVideo('timeupdate',updateSectionTitle);onVideo('seeked',updateSectionTitle);
updateSectionTitle();
"""
