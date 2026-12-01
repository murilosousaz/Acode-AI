const API = `${(window.ACODEAI?.apiBase ?? "").replace(/\/+$/, "")}/api/v1`;
const tokenKey = "acodeai:access_token";
const authView = document.querySelector("#auth-view");
const authForm = document.querySelector("#auth-form");
const appNodes = ["header.topbar", "#view-tutor", ".dock"].map(s => document.querySelector(s)).filter(Boolean);
const email = document.querySelector("#auth-email"), password = document.querySelector("#auth-password");
const submit = document.querySelector("#auth-submit"), toggle = document.querySelector("#auth-toggle"), error = document.querySelector("#auth-error");
let registering = false;
function showAuth(show) { authView.hidden=!show; for (const n of appNodes) n.hidden=show; }
function setError(msg) { error.textContent=msg; error.hidden=!msg; }
document.querySelector("#logout")?.addEventListener("click",()=>{sessionStorage.removeItem(tokenKey);sessionStorage.removeItem("acodeai:user_id");location.reload();});
toggle.addEventListener("click",()=>{registering=!registering;document.querySelector("#auth-title").textContent=registering?"Crie sua conta":"Entre na sua conta";document.querySelector("#auth-description").textContent=registering?"Use um e-mail válido e uma senha com pelo menos 12 caracteres.":"Acesse suas conversas com segurança.";submit.textContent=registering?"Criar conta":"Entrar";password.autocomplete=registering?"new-password":"current-password";toggle.textContent=registering?"Já tenho uma conta":"Criar uma conta";setError("");});
async function init(){try{const status=await(await fetch(`${API}/auth/status`)).json();if(!status.required){showAuth(false);return;}const token=sessionStorage.getItem(tokenKey);if(token){const response=await fetch(`${API}/auth/me`,{headers:{Authorization:`Bearer ${token}`}});if(response.ok){const user=await response.json();sessionStorage.setItem("acodeai:user_id",user.id);showAuth(false);return;}sessionStorage.removeItem(tokenKey);sessionStorage.removeItem("acodeai:user_id");}showAuth(true);}catch{showAuth(true);setError("Não foi possível conectar à API. Atualize a página quando o servidor estiver disponível.");submit.disabled=true;}}
authForm.addEventListener("submit",async e=>{e.preventDefault();setError("");submit.disabled=true;try{const response=await fetch(`${API}/auth/${registering?"register":"login"}`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({email:email.value,password:password.value})});const body=await response.json();if(!response.ok)throw new Error(body.detail??"Não foi possível autenticar.");sessionStorage.setItem(tokenKey,body.access_token);sessionStorage.setItem("acodeai:user_id",body.user.id);location.reload();}catch(err){setError(err.message||"Falha de conexão.");}finally{submit.disabled=false;}});
init();
