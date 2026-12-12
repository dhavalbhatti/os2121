/* Local Markdown preview for the shell. Only consume lexer tokens. Neither
   server output nor saved files can supply elements, attributes or requests. */
window.MagReply=(()=>{
  'use strict';
  const emoji=/(?:\p{Regional_Indicator}{2}|[#*0-9]\uFE0F?\u20E3|\p{Extended_Pictographic}(?!\uFE0E)\uFE0F?\p{Emoji_Modifier}?(?:\u200D\p{Extended_Pictographic}\uFE0F?\p{Emoji_Modifier}?)*)/gu;
  function element(tag,cls){
    const node=document.createElement(tag);
    if(cls)node.className=cls;
    return node;
  }
  function plain(source){
    const root=element('div','turn-text');
    root.textContent=source;
    return root;
  }
  // Marked 4 escapes inline text for its HTML renderer. Undo one layer for
  // DOM text nodes. Preserve literal entities in code blocks and raw HTML.
  const entities={'&lt;':'<','&gt;':'>','&amp;':'&','&quot;':'"','&#39;':"'",'&nbsp;':'\u00a0'};
  function unescapeText(value){
    return value.replace(/&(?:amp|lt|gt|quot|nbsp|#(?:[0-9]{1,7}|[xX][\da-fA-F]{1,6}));/g,s=>{
      if(entities[s])return entities[s];
      const n=Number('0'+s.slice(2,-1));
      return n>0&&n<=0x10ffff&&(n<0xd800||n>0xdfff)?String.fromCodePoint(n):s;
    });
  }
  function render(source){
    if(!window.marked||source.length>65536)return plain(source);
    let remaining=5000;
    const root=element('div','turn-text reply');
    function child(parent,tag,cls){
      if(--remaining<0)throw Error('Long reply');
      const node=element(tag,cls);
      parent.append(node);
      return node;
    }
    function text(parent,value){
      let start=0;
      for(const match of value.matchAll(emoji)){
        if(match.index>start)parent.append(value.slice(start,match.index));
        child(parent,'span','reply-emoji').textContent=match[0];
        start=match.index+match[0].length;
      }
      if(start<value.length)parent.append(value.slice(start));
    }
    function table(parent,t){
      const wrap=child(parent,'div','reply-table');
      const grid=child(wrap,'table');
      function row(section,cells,tag){
        const tr=child(section,'tr');
        cells.forEach((cell,i)=>{
          const cellNode=child(tr,tag);
          if(tag==='th')cellNode.scope='col';
          if(t.align[i])cellNode.style.textAlign=t.align[i];
          walk(cellNode,cell.tokens);
        });
      }
      row(child(grid,'thead'),t.header,'th');
      const body=child(grid,'tbody');
      for(const cells of t.rows)row(body,cells,'td');
    }
    function walk(parent,tokens){
      for(const t of tokens){
        if(--remaining<0)throw Error('Long reply');
        switch(t.type){
          case 'space':break;
          case 'br':case 'hr':child(parent,t.type);break;
          case 'heading':walk(child(parent,'h'+Math.min(6,t.depth+2)),t.tokens);break;
          case 'paragraph':walk(child(parent,'p'),t.tokens);break;
          case 'blockquote':case 'strong':case 'em':case 'del':walk(child(parent,t.type),t.tokens);break;
          case 'list':{
            const list=child(parent,t.ordered?'ol':'ul');
            if(t.ordered)list.start=t.start;
            for(const item of t.items){
              const li=child(list,'li');
              if(item.task)li.append(item.checked?'☑ ':'☐ ');
              walk(li,item.tokens);
            }
            break;
          }
          case 'table':table(parent,t);break;
          case 'code':child(child(parent,'pre'),'code').textContent=t.text;break;
          case 'codespan':child(parent,'code').textContent=unescapeText(t.text);break;
          case 'link':{
            const label=child(parent,'span','reply-link');
            walk(label,t.tokens);
            if(t.href&&t.href!==label.textContent)parent.append(' ('+t.href+')');
            break;
          }
          case 'image':text(parent,unescapeText(t.text)||'[image]');break;
          case 'text':case 'escape':
            if(t.tokens)walk(parent,t.tokens);
            else text(parent,unescapeText(t.text));
            break;
          default:text(parent,t.raw);
        }
      }
    }
    try{
      walk(root,window.marked.lexer(source,{...window.marked.defaults,gfm:true,breaks:true,mangle:false}));
      return root.childNodes.length?root:plain(source);
    }catch{return plain(source)}
  }
  return {plain,render};
})();
