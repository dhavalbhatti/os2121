'use strict';
function verify(){
  const button=document.querySelector('button');
  button.onclick=()=>{if(document.querySelector('p').innerText.includes('connection'))document.title='OS2121 check '+location.hash.slice(1)};
  button.click();
}
window.onhashchange=verify;
verify();
