// SPDX-License-Identifier: AGPL-3.0-only
"use strict";
const systemDark=matchMedia("(prefers-color-scheme: dark)").matches;
let theme;
try{theme=localStorage.getItem("rook.theme")}catch{}
document.documentElement.dataset.theme=theme||(systemDark?"dark":"light");
const form=document.querySelector("#pair");
if(form){
  if("serviceWorker" in navigator)navigator.serviceWorker.register("/sw.js").catch(()=>{});
  const code=document.getElementById("code"),error=document.getElementById("error");
  if(location.protocol==="http:")document.getElementById("hint").textContent=
    "Get a one-time code from your Rook container. It expires in 5 minutes.";
  form.onsubmit=async event=>{
    event.preventDefault();
    const button=form.querySelector("button");
    button.disabled=true;error.hidden=true;
    try{
      const response=await fetch("/api/login",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({code:code.value.trim()})});
      const data=await response.json();
      if(response.ok&&data.ok){code.value="";location.replace("/");return}
      error.textContent=data.message||"Try again.";
    }catch{error.textContent="Couldn’t reach Rook. Check your connection."}
    error.hidden=false;button.disabled=false;code.focus();
  };
}
