window.calls=[];window.take=0;window.state='';window.phase=0;window.fakeText='';window.saved=[];window.testInfo={connected:true,installed:true,account:'1'.repeat(32),accounts:[]};
 window.sent=[];window.trigger=false;window.mode='';window.deny=false;window.busyReply=false;window.rejectSend=false;window.late=false;
 window.quick=()=>window.magnesiumInput('quickVoice');window.learned=[];window.audio=[];window.noise=false;
 window.os2121={call:async(a,b={})=>{
 calls.push([a,b]);
 const project={id:'1',name:'Campaign Review',workspace:'chatgpt',fileName:'Campaign results / CSV'};
 switch(a){
 case 'projects.list':return [project];
 case 'projects.open':return project;
 case 'chat.voiceTarget':return 'session-a';
 case 'chat.ask':
   if(rejectSend)throw Error('Test offline');
   sent.push(b);return {answer:'A short answer.',session:'session-a',file:'qa'};
 case 'voice.check':return !deny && b.account===testInfo.account;
 case 'voice.speak':audio.push(b.text);return true;
 case 'voice.learn':learned.push(b);return true;
 case 'voice.polish':return b.text;
 case 'voice.start':mode=b.mode;state='listening';phase=0;return {id:String(++take)};
 case 'voice.status':
    phase++;
    if(mode==='wake'&&!trigger)return {state,text:'PRIVATE test',awake:false,level:2,seconds:1};
    if(noise)return {state:'error',message:'Device disconnected',level:0,seconds:5};
    if(trigger&&['wake','follow'].includes(mode)){
        trigger=false;return {state:'done',text:'',awake:true,autoSend:true,lines:[[1,fakeText]]};
    }
    return {state,text:state==='done'?'':phase===1?'hello':(window.preview||'hello world'),seconds:phase*8,
            level:50,lines:state==='done'?[[1,fakeText||'Hello world.']]:[]};
 case 'voice.stop':if(late)await new Promise(res=>setTimeout(res,420));state='done';return {};
 case 'voice.cancel':state='cancelled';return {};
 case 'voice.inputs':return {sources:[{id:'mic',label:'QA input'}],default:'mic'};
 case 'voice.model':case 'voice.prepare':return {state:'ready',label:'Moonshine Tiny'};
 case 'notes.save':saved.push(b.text);return {id:'saved'};
 
 case 'state.get':return {layout:[],onboarded:true,finish:'magnesium',pins:[],extensions:{},classic:false,motion:true,clockFormat:'12',workspace:'chatgpt'};
 case 'windows.list':case 'chat.tasks':case 'word.list':case 'chat.load':case 'board.list':return [];
 case 'agents.status':return {chatgpt:testInfo};
 case 'chat.account':
   if(b.operation==='login'&&!b.key){testInfo.retry=true;throw Error('Sign-in · HTTP 400 · invalid_grant · ID 00509154-0000-0000-0000-000000000000. Sign-in incomplete.')}
   if(b.operation==='retry'||b.key==='one'){
     testInfo={connected:true,installed:true,account:'one',label:'Local profile',plan:'Free',accounts:[{key:'one',name:'Local profile',connected:true,plan:'Free'}]};
     return 'Connected to ChatGPT. Send a message to begin.'
   }
   throw Error('Unexpected operation');
 case 'system.status':return {virtualization:'vmware',display:{pixelWidth:2880,pixelHeight:1800,graphicsAcceleration:'software'}};
 case 'security.status':return {mode:'normal',running:[],events:[]};
 case 'access.setup':return {context:false,temporary:[]};
 case 'settings.awareness':return false;
 case 'focus.audio':return {active:false};
 default:return null;
 }
 }};