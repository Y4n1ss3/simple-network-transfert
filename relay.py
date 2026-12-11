#!/usr/bin/env python3
"""Dépôt de fichiers local, sans dépendance (bibliothèque standard uniquement).

    sudo python3 relay.py            # port 443 (nécessite sudo sous Linux)
    python3 relay.py 8443 ./dossier  # autre port / autre dossier

Ouvrez ensuite l'URL affichée (elle contient un jeton secret) depuis chaque appareil.
Les fichiers sont stockés dans le dossier ./shared (arborescence conservée).

Variables d'environnement :
    TRANSFERT_TOKEN=secret   exige ce jeton (URL en ?t=secret) ; sans cette variable, AUCUN jeton (réseau de confiance)
    HTTPS=0              HTTP simple au lieu de HTTPS (par défaut : HTTPS, certificat auto-signé généré dans ./cert)

Sur le port 443 (HTTPS) ou 80 (HTTP), le port n'apparaît pas dans l'URL. En HTTPS sur le port 443, un second
serveur sur le port 80 redirige vers HTTPS (pour que "transfert.local" tapé seul fonctionne).

Interface HTTP (si un jeton est défini, tout sauf "/" l'exige : en-tête X-Token ou paramètre ?t=) :
    GET  /                 page web (HTML/CSS/JS intégrés dans PAGE)
    GET  /text             texte partagé (UTF-8, vide si aucun) ; ETag/If-None-Match => 304 ; ?dl=1 télécharge
    POST /text             remplace le texte partagé (1 Go maximum), gardé en mémoire (perdu à l'arrêt)
    GET  /list             JSON [{"name": "dossier/fichier.ext", "size": octets, "mtime": secondes}, ...]
    GET  /f/<chemin>       télécharge un fichier
    GET  /zip/<dossier>    télécharge un dossier en ZIP (flux, sans fichier temporaire ni compression)
    POST /up?name=<chemin> corps = contenu du fichier (Content-Length requis) ; crée les sous-dossiers
    POST /del?name=<chemin> supprime un fichier ou un dossier (récursif) ; supprime ensuite les dossiers vides

Sécurité : les chemins sont normalisés par safe() (pas de "..", ni de nom caché, ni de sortie de ./shared) ;
les liens symboliques ne sont pas suivis à la suppression ; sous sudo, les droits root sont abandonnés
après l'ouverture du port (drop_privileges).
"""
import ipaddress, itertools, json, os, re, secrets, shutil, socket, ssl, subprocess, sys, threading, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote, urlparse

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 443
ROOT = os.path.abspath(sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(__file__), "shared"))
TOKEN = os.environ.get("TRANSFERT_TOKEN") or os.environ.get("RELAY_TOKEN", "")                  # défini => jeton exigé ; vide ou "off" => aucun jeton
AUTH = TOKEN.lower() not in ("", "off")
USE_TLS = (os.environ.get("HTTPS") or "1").lower() not in ("0", "off", "non", "false")   # HTTPS=0 => HTTP simple
CERT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cert")
PRIVATE_NETS = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8")]
os.makedirs(ROOT, exist_ok=True)

PAGE = """<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Dépôt de fichiers</title>
<style>
:root{color-scheme:light dark;--bg:#f5f6f8;--c:#fff;--fg:#1c1e21;--m:#6b7280;--a:#2563eb;--b:#d9dce1}
@media(prefers-color-scheme:dark){:root{--bg:#111318;--c:#1b1e25;--fg:#e8eaee;--m:#9aa1ad;--a:#5b8cff;--b:#2d323c}}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,sans-serif}
main{max-width:700px;margin:0 auto;padding:16px}
#drop{border:2px dashed var(--b);border-radius:12px;padding:30px;text-align:center;color:var(--m);cursor:pointer;background:var(--c)}
#drop.o{border-color:var(--a);color:var(--a)}
#ov{position:fixed;inset:0;z-index:9;display:flex;align-items:center;justify-content:center;pointer-events:none;background:color-mix(in srgb,var(--bg) 82%,transparent);border:4px dashed var(--a);color:var(--a);font-size:1.4rem;font-weight:600}#ov[hidden]{display:none}
.f{display:flex;gap:10px;align-items:center;padding:8px 0;border-top:1px solid var(--b)}
.f span:first-child{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.m{color:var(--m);font-size:.85rem}a{color:var(--a)}progress{width:100px}
textarea{box-sizing:border-box;width:100%;min-height:110px;resize:vertical;font:14px/1.45 ui-monospace,monospace;background:var(--c);color:var(--fg);border:1px solid var(--b);border-radius:8px;padding:10px}
.bar{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.bar button,#bd{border:1px solid var(--b);background:var(--c);color:var(--fg);border-radius:6px;cursor:pointer;padding:5px 12px;font:inherit;font-size:.9rem}
.err{background:#dc2626;color:#fff;padding:10px 14px;border-radius:8px;margin:10px 0}.err[hidden]{display:none}
.tg{cursor:pointer;user-select:none}.dir{font-weight:500}
.f button{border:1px solid var(--b);background:transparent;color:var(--fg);border-radius:6px;cursor:pointer;padding:3px 7px;line-height:1}
.f button:hover{border-color:#dc2626;color:#dc2626}
.ic{width:1.15em;height:1.15em;vertical-align:-.2em;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.f a{white-space:nowrap}.tg .ic{color:var(--m)}
details{margin-top:28px;border-top:1px solid var(--b);padding-top:10px}summary{cursor:pointer}code{font-size:.85rem;overflow-wrap:anywhere}
.btn{display:inline-block;border:1px solid var(--b);background:var(--c);border-radius:6px;padding:5px 12px;text-decoration:none}
</style><main><h1>Dépôt de fichiers</h1><div id="err" class="err" hidden></div>
<div id="ctl">
<div id="drop">Glissez des fichiers ou des dossiers n'importe où sur la page, ou cliquez ici pour choisir des fichiers</div><input id="p" type="file" multiple hidden>
<p><button id="bd">Choisir un dossier…</button><input id="pd" type="file" webkitdirectory hidden></p>
<h2>Texte partagé</h2><textarea id="tx" placeholder="Écrivez ou collez un texte, un lien… il est partagé automatiquement" spellcheck="false"></textarea>
<p id="txbig" hidden></p>
<div class="bar"><button id="txcopy">Copier</button><button id="txclear">Effacer</button><span id="txs" class="m"></span></div></div>
<div id="ov" hidden>Déposez pour envoyer</div><div id="up"></div><h2>Disponibles</h2><div id="list"></div>
<details id="cert" hidden><summary>Supprimer l'avertissement « non sécurisé »</summary>
<p><a id="certdl" class="btn" href="/ca.crt" download="transfert-ca.crt">Télécharger le certificat</a></p>
<p>Un site ne peut pas l'installer lui-même : après le téléchargement, faites-le une fois sur cet appareil.</p>
<p><b>Firefox</b> : Paramètres → Vie privée et sécurité → Certificats → Afficher les certificats → onglet <b>Autorités</b> → Importer, choisissez le fichier, cochez « identifier des sites web », puis redémarrez Firefox.</p>
<p><b>Edge / Chrome sous Windows</b> : dans une invite de commandes, puis redémarrez le navigateur :<br><code>certutil -user -addstore Root "%USERPROFILE%\\Downloads\\transfert-ca.crt"</code></p>
<p class="m">Sur un ordinateur professionnel, vérifiez que vous avez le droit d'ajouter un certificat.</p></details>
</main>
<script>
const T=new URLSearchParams(location.search).get('t')||'';
const $=id=>document.getElementById(id);
const fmt=n=>{const u=['o','Ko','Mo','Go'];let i=0;while(n>=1024&&i<3){n/=1024;i++}return n.toFixed(i?1:0)+' '+u[i]};
const BAD="⚠ Jeton invalide ou absent : ouvrez l'URL complète affichée par le serveur (avec ?t=…). Si le serveur a été relancé, le jeton a changé.";
function setErr(m){const e=$('err');e.hidden=!m;if(m)e.textContent=m;$('ctl').hidden=m===BAD}
const open=new Set();let data=[],last='';
const enc=p=>p.split('/').map(encodeURIComponent).join('/');
const q='?t='+encodeURIComponent(T);
function build(list){
  const root={d:{},f:[],n:0,s:0,t:0};
  for(const f of list){const p=f.name.split('/'),t=f.mtime||0;let n=root;n.n++;n.s+=f.size;n.t=Math.max(n.t,t);
    for(const x of p.slice(0,-1)){n=n.d[x]=n.d[x]||{d:{},f:[],n:0,s:0,t:0};n.n++;n.s+=f.size;n.t=Math.max(n.t,t)}
    n.f.push({base:p[p.length-1],name:f.name,size:f.size,t})}
  return root}
const IC={trash:'<path d="M3 6h18M8 6V4h8v2m-9 0 1 14h8l1-14M10 11v6m4-6v6"/>',
 folder:'<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
 dl:'<path d="M12 4v11m-5-4 5 5 5-5M5 20h14"/>',right:'<path d="m9 6 6 6-6 6"/>',down:'<path d="m6 9 6 6 6-6"/>'};
function ic(n){const w=document.createElement('span');w.innerHTML='<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">'+IC[n]+'</svg>';return w.firstChild}
function mk(tag,cls,txt){const e=document.createElement(tag);if(cls)e.className=cls;if(txt!=null)e.textContent=txt;return e}
function when(t){
  if(!t)return'';const d=new Date(t*1000),now=new Date();
  const hm=d.toLocaleTimeString('fr-FR',{hour:'2-digit',minute:'2-digit'});
  if(d.toDateString()===now.toDateString())return hm;
  return d.toLocaleDateString('fr-FR',{day:'numeric',month:'short',year:d.getFullYear()===now.getFullYear()?undefined:'numeric'})}
function render(n,pre,depth,box){
  const items=[...Object.keys(n.d).map(k=>({k,t:n.d[k].t})),...n.f.map(f=>({f,t:f.t}))]
    .sort((a,b)=>b.t-a.t||(a.k??a.f.base).localeCompare(b.k??b.f.base));
  for(const it of items){if(it.f){file(it.f,depth,box);continue}
    const k=it.k,path=pre+k,c=n.d[k],o=open.has(path);
    const d=mk('div','f dir');d.style.paddingLeft=depth*20+'px';
    const t=mk('span','tg');t.append(ic(o?'down':'right'),' ',ic('folder'),' '+k);
    t.onclick=()=>{o?open.delete(path):open.add(path);draw()};
    const z=mk('a');z.append(ic('dl'),' ZIP');z.href='/zip/'+enc(path)+q;z.title='Télécharger le dossier (ZIP)';
    const del=mk('button');del.append(ic('trash'));del.title='Supprimer le dossier et son contenu';
    del.onclick=async()=>{if(!confirm('Supprimer le dossier « '+path+' » et ses '+c.n+' fichier'+(c.n>1?'s':'')+' ('+fmt(c.s)+') ? Action définitive.'))return;
      const r=await fetch('/del?name='+encodeURIComponent(path),{method:'POST',headers:{'X-Token':T}});
      if(r.status==403)setErr(BAD);else if(!r.ok)alert('Échec de la suppression ('+r.status+')');
      for(const k of [...open])if(k===path||k.startsWith(path+'/'))open.delete(k);last='';refresh()};
    d.append(t,mk('span','m',c.n+' fichier'+(c.n>1?'s':'')+' · '+fmt(c.s)+(c.t?' · '+when(c.t):'')),z,del);box.append(d);
    if(o)render(c,path+'/',depth+1,box)}
}
function file(f,depth,box){{
    const d=mk('div','f');d.style.paddingLeft=depth*20+'px';
    const a=mk('a',null,f.base);a.href='/f/'+enc(f.name)+q;
    const sp=mk('span');sp.append(a);
    const x=mk('button');x.append(ic('trash'));x.title='Supprimer';
    x.onclick=async()=>{if(!confirm('Supprimer « '+f.name+' » ?'))return;
      const r=await fetch('/del?name='+encodeURIComponent(f.name),{method:'POST',headers:{'X-Token':T}});
      if(r.status==403)setErr(BAD);else if(!r.ok)alert('Échec de la suppression ('+r.status+')');refresh()};
    d.append(sp,mk('span','m',fmt(f.size)+(f.t?' · '+when(f.t):'')),x);box.append(d)}
}
function draw(){
  const box=mk('div');
  if(!data.length)box.append(mk('span','m','Aucun fichier.'));
  render(build(data),'',0,box);$('list').replaceChildren(box)}
async function refresh(){
  try{const r=await fetch('/list',{headers:{'X-Token':T}});
  if(r.status==403){setErr(BAD);data=[];last='';$('list').replaceChildren();return}
  if(!r.ok){setErr('⚠ Erreur du serveur ('+r.status+').');return}
  setErr(null);
  loadText().catch(()=>{});
  const txt=await r.text();if(txt===last)return;last=txt;data=JSON.parse(txt);draw()}
  catch(e){setErr("⚠ Serveur injoignable : vérifiez qu'il est démarré et que le réseau fonctionne.")}
}
const queue=[];let active=0;
function send(f,rel){queue.push([f,rel||f.name]);pump()}
function pump(){while(active<3&&queue.length){active++;up(...queue.shift())}}
function up(f,rel){
  const d=document.createElement('div');d.className='f';
  d.innerHTML='<span></span><progress max="1" value="0"></progress>';d.firstChild.textContent='↑ '+rel;$('up').prepend(d);
  const end=t=>{d.lastChild.replaceWith(Object.assign(document.createElement('span'),{className:'m',textContent:t}));active--;pump();refresh()};
  const x=new XMLHttpRequest();x.open('POST','/up?name='+encodeURIComponent(rel));x.setRequestHeader('X-Token',T);
  x.upload.onprogress=e=>d.lastChild.value=e.loaded/(e.total||1);
  x.onload=()=>{if(x.status==403)setErr(BAD);end(x.status==200?'envoyé ✓':x.status==403?'refusé : jeton invalide':'erreur '+x.status)};
  x.onerror=()=>end('erreur réseau');
  try{x.send(f)}catch(e){end('illisible')}
}
const readAll=r=>new Promise(res=>{const out=[];(function n(){r.readEntries(b=>b.length?(out.push(...b),n()):res(out),()=>res(out))})()});
async function walk(en,out){
  if(en.isFile){await new Promise(r=>en.file(f=>{out.push([f,en.fullPath.slice(1)]);r()},r))}
  else if(en.isDirectory){for(const c of await readAll(en.createReader()))await walk(c,out)}
}
$('drop').onclick=()=>$('p').click();$('p').onchange=e=>{[...e.target.files].forEach(f=>send(f));e.target.value=''};
$('bd').onclick=()=>$('pd').click();
$('pd').onchange=e=>{[...e.target.files].forEach(f=>send(f,f.webkitRelativePath||f.name));e.target.value=''};
// dépôt sur toute la page (seulement pour des fichiers : glisser du texte dans la zone de texte reste normal)
let depth=0;
const isFiles=e=>e.dataTransfer&&[...e.dataTransfer.types].includes('Files')&&!$('ctl').hidden;
const hl=on=>{$('ov').hidden=!on;$('drop').classList.toggle('o',on)};
document.addEventListener('dragenter',e=>{if(isFiles(e)){depth++;hl(true)}});
document.addEventListener('dragleave',e=>{if(isFiles(e)&&--depth<=0){depth=0;hl(false)}});
document.addEventListener('dragover',e=>{if(isFiles(e)){e.preventDefault();e.dataTransfer.dropEffect='copy'}});
document.addEventListener('drop',async e=>{if(!isFiles(e))return;e.preventDefault();depth=0;hl(false);
  const ents=[...e.dataTransfer.items].map(i=>i.webkitGetAsEntry&&i.webkitGetAsEntry()).filter(Boolean); // à lire pendant l'évènement
  if(!ents.length){[...e.dataTransfer.files].forEach(f=>send(f));return}
  const out=[];for(const en of ents)await walk(en,out);out.forEach(([f,r])=>send(f,r))});
const SHOW_MAX=2<<20,MAX=1<<30;   // affichage ≤ 2 Mo ; limite 1 Go
let remote='',dirty=false,tag='',ver=0,timer=0,saving=false;   // remote : dernier texte connu du serveur (null si non affiché)
const say=m=>{$('txs').textContent=m};
function showBig(n){
  const p=$('txbig');p.hidden=!n;p.replaceChildren();
  if(n){const a=mk('a',null,'Télécharger le texte');a.href='/text'+q+'&dl=1';p.append('Texte volumineux ('+fmt(n)+'), non affiché. ',a)}
}
async function loadText(){
  if(saving)return;
  const v=ver,h={'X-Token':T};if(tag)h['If-None-Match']=tag;
  const r=await fetch('/text',{headers:h,cache:'no-store'});
  if(r.status==304||!r.ok)return;                         // 304 : rien de nouveau
  const n=+r.headers.get('Content-Length'),et=r.headers.get('ETag')||'';
  const big=n>SHOW_MAX;
  if(big&&r.body)r.body.cancel();                         // ne pas charger un gros texte dans la page
  const t=big?'':await r.text();
  if(v!==ver||saving)return;                              // réponse périmée
  tag=et;
  if(dirty&&$('tx').value!==t){say('Modifié aussi sur un autre appareil : votre saisie le remplacera.');return}
  remote=big?null:t;dirty=false;$('tx').value=t;showBig(big?n:0);say('')
}
async function saveText(){
  clearTimeout(timer);
  if(saving){timer=setTimeout(saveText,300);return}      // un envoi à la fois
  const val=$('tx').value;
  if(val===remote){dirty=false;tag='';say('');return}     // rien n'a changé : aucun envoi
  saving=true;ver++;
  const body=new Blob([val]);
  if(body.size>MAX)say('Texte trop long (1 Go maximum)');
  else try{
    say('Envoi…');
    const r=await fetch('/text',{method:'POST',headers:{'X-Token':T,'Content-Type':'text/plain; charset=utf-8'},body});
    if(r.ok){remote=val;tag=r.headers.get('ETag')||'';dirty=$('tx').value!==val;showBig(0);say('Partagé ✓')}
    else if(r.status==403)setErr(BAD);
    else say(r.status==413?'Texte trop long (1 Go maximum)':'Erreur '+r.status)
  }catch(e){say('Serveur injoignable : texte non partagé');timer=setTimeout(saveText,5000)}
  saving=false;ver++
}
$('tx').oninput=()=>{
  dirty=true;clearTimeout(timer);showBig(0);
  say('Modification…');timer=setTimeout(saveText,800)
};
$('tx').onkeydown=e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();saveText()}};
$('txcopy').onclick=async()=>{
  try{await navigator.clipboard.writeText($('tx').value)}catch(e){$('tx').select();document.execCommand('copy')}
  say('Copié ✓')};
$('txclear').onclick=()=>{if(!$('tx').value&&!remote&&$('txbig').hidden)return;if(!confirm('Effacer le texte partagé pour tous les appareils ?'))return;$('tx').value='';dirty=true;saveText()};
if(location.protocol==='https:')document.getElementById('cert').hidden=false;
// Chromium refuse un téléchargement réseau tant que le certificat n'est pas reconnu : on passe par un Blob
document.getElementById('certdl').onclick=async e=>{
  e.preventDefault();
  try{
    const r=await fetch('/ca.crt');if(!r.ok)throw 0;
    const a=document.createElement('a');a.href=URL.createObjectURL(await r.blob());a.download='transfert-ca.crt';
    document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),60000);
  }catch(x){location.href='/ca.crt'}
};
refresh();setInterval(refresh,3000);
</script></html>"""


MAX_TEXT = 1 << 30                       # 1 Go
BOOT = secrets.token_hex(4)              # distingue les versions d'un lancement à l'autre
TEXT_SEQ = itertools.count(1)
TEXT = ('"%s-0"' % BOOT, b"")            # texte partagé : (version, contenu), en mémoire uniquement

DENIED = ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
          "<title>Accès refusé</title><body style='font:16px/1.5 system-ui;max-width:600px;margin:3em auto;padding:0 1em'>"
          "<h1>⚠ Jeton invalide</h1><p>Ouvrez l'URL complète affichée par le serveur "
          "(avec <code>?t=…</code>). Si le serveur a été relancé, le jeton a changé.</p>")


def safe(name):
    """Chemin relatif (sous-dossiers permis) -> chemin absolu dans ROOT, ou None si invalide/hors de ROOT."""
    parts = unquote(name).replace("\\", "/").split("/")
    parts = [x.strip() for x in parts if x.strip()]
    if not parts or any(x.startswith(".") for x in parts):   # refuse ., .., et tout nom caché
        return None
    p = os.path.abspath(os.path.join(ROOT, *parts))
    return p if p.startswith(ROOT + os.sep) else None


def query_name(query):
    return dict(kv.split("=", 1) for kv in query.split("&") if "=" in kv).get("name", "")


def prune(d):
    """Supprime les dossiers vides en remontant jusqu'à ROOT."""
    while d != ROOT and d.startswith(ROOT):
        try:
            os.rmdir(d)
        except OSError:
            break
        d = os.path.dirname(d)


class H(BaseHTTPRequestHandler):
    timeout = 120   # secondes d'inactivité par opération réseau
    def log_message(self, fmt, *a):
        sys.stderr.write("%s %s\n" % (self.client_address[0], fmt % a))

    def ok(self):
        if not AUTH:
            return True
        q = urlparse(self.path).query
        return secrets.compare_digest(self.headers.get("X-Token", ""), TOKEN) or ("t=" + TOKEN) in q.split("&")

    def reply(self, code, body=b"", ctype="text/plain; charset=utf-8", extra=()):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/ca.crt":                     # certificat public de l'autorité : sans jeton
            ca = read_file(cert_file("ca.pem")) if USE_TLS else None
            if ca is None:
                return self.reply(404, b"introuvable")
            return self.reply(200, ca.encode(), "application/x-x509-ca-cert",
                              [("Content-Disposition", 'attachment; filename="%s-ca.crt"' % socket.gethostname())])
        if u.path == "/":
            return self.reply(200, PAGE.encode(), "text/html; charset=utf-8")
        if not self.ok():
            return self.reply(403, DENIED.encode(), "text/html; charset=utf-8")
        if u.path == "/text":
            return self.send_text("dl=1" in u.query.split("&"))
        if u.path == "/list":
            items = []
            for base, dirs, files in os.walk(ROOT):
                dirs[:] = sorted(d for d in dirs if not d.startswith("."))
                for n in sorted(files):
                    if not n.startswith("."):
                        fp = os.path.join(base, n)
                        try:
                            st = os.stat(fp)
                        except OSError:          # supprimé pendant le parcours
                            continue
                        items.append({"name": os.path.relpath(fp, ROOT).replace(os.sep, "/"),
                                      "size": st.st_size, "mtime": int(st.st_mtime)})
            return self.reply(200, json.dumps(items).encode(), "application/json")
        if u.path.startswith("/zip/"):
            d = safe(u.path[5:])
            if not d or not os.path.isdir(d):
                return self.reply(404, b"introuvable")
            self.send_response(200)           # flux sans Content-Length : la connexion se ferme à la fin
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(os.path.basename(d) + ".zip"))
            self.end_headers()
            parent = os.path.dirname(d)
            try:
                with zipfile.ZipFile(self.wfile, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
                    for base, dirs, files in os.walk(d):
                        dirs[:] = sorted(x for x in dirs if not x.startswith("."))
                        for n in sorted(files):
                            if not n.startswith("."):
                                fp = os.path.join(base, n)
                                z.write(fp, os.path.relpath(fp, parent))
            except (BrokenPipeError, ConnectionResetError):
                pass
            return
        if u.path.startswith("/f/"):
            p = safe(u.path[3:])
            if not p or not os.path.isfile(p):
                return self.reply(404, b"introuvable")
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(os.path.getsize(p)))
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(os.path.basename(p)))
            self.end_headers()
            with open(p, "rb") as f:
                while chunk := f.read(1 << 20):
                    self.wfile.write(chunk)
            return
        self.reply(404, b"introuvable")

    def send_text(self, download):
        tag, data = TEXT                       # lecture cohérente : le contenu n'est jamais modifié sur place
        if not download and self.headers.get("If-None-Match") == tag:
            self.send_response(304)
            self.send_header("ETag", tag)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("ETag", tag)
        self.send_header("Cache-Control", "no-store")
        if download:
            self.send_header("Content-Disposition", "attachment; filename=texte.txt")
        self.end_headers()
        view = memoryview(data)
        try:
            for i in range(0, len(view), 1 << 20):
                self.wfile.write(view[i:i + (1 << 20)])
        except (BrokenPipeError, ConnectionResetError, ssl.SSLError):
            pass                                # la page abandonne la lecture des gros textes

    def save_text(self):
        global TEXT
        try:
            size = int(self.headers["Content-Length"])
        except (TypeError, ValueError):
            return self.reply(411, b"Content-Length requis")
        if not 0 <= size <= MAX_TEXT:
            left = min(max(size, 0), 16 << 20)      # vide la requête pour que le client reçoive la réponse
            while left:
                chunk = self.rfile.read(min(1 << 16, left))
                if not chunk:
                    break
                left -= len(chunk)
            return self.reply(413, b"texte trop long")
        data = bytearray()
        while len(data) < size:
            chunk = self.rfile.read(min(1 << 20, size - len(data)))
            if not chunk:
                return self.reply(400, b"transfert interrompu")
            data += chunk
        tag = '"%s-%d"' % (BOOT, next(TEXT_SEQ))
        TEXT = (tag, data)
        self.reply(200, b"ok", extra=[("ETag", tag)])

    def do_POST(self):
        u = urlparse(self.path)
        if u.path not in ("/up", "/del", "/text") or not self.ok():
            return self.reply(403, b"refus")
        if u.path == "/text":
            return self.save_text()
        if u.path == "/del":
            p = safe(query_name(u.query))
            if not p or os.path.islink(p) or not os.path.exists(p):
                return self.reply(404, b"introuvable")
            try:
                if os.path.isdir(p):
                    shutil.rmtree(p)          # dossier : supprime tout son contenu
                else:
                    os.remove(p)
                prune(os.path.dirname(p))
            except OSError as e:
                return self.reply(500, str(e).encode())
            return self.reply(200, b"supprime")
        p = safe(query_name(u.query))
        try:
            size = int(self.headers["Content-Length"])
        except (TypeError, ValueError):
            return self.reply(411, b"Content-Length requis")
        if not p:
            return self.reply(400, b"nom invalide")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = os.path.join(os.path.dirname(p), "." + os.path.basename(p) + ".part")
        with open(tmp, "wb") as f:
            left = size
            while left:
                b = self.rfile.read(min(1 << 20, left))
                if not b:
                    break
                f.write(b)
                left -= len(b)
        if left:
            os.remove(tmp)
            return self.reply(400, b"transfert interrompu")
        os.replace(tmp, p)
        self.reply(200, b"ok")


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))   # aucune donnée envoyée, sert à choisir l'interface
        return s.getsockname()[0]
    except OSError:
        return "IP-DU-PI"
    finally:
        s.close()


def openssl(*args):
    try:
        subprocess.run(["openssl"] + list(args), check=True, capture_output=True)
    except (OSError, subprocess.CalledProcessError) as e:
        raise SystemExit("Impossible de générer le certificat (openssl requis) : %s\n"
                         "Relancez avec HTTPS=0 pour du HTTP simple."
                         % ((getattr(e, "stderr", None) or b"").decode(errors="replace") or e))


def cert_file(name):
    return os.path.join(CERT_DIR, name)


def read_file(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return None


def write_file(path, data):
    with open(path, "w") as f:
        f.write(data)


def ensure_ca(host):
    """Autorité de certification locale, à installer une fois sur chaque appareil. Elle est limitée
    (nameConstraints) au nom du Pi et aux adresses privées : elle ne peut pas imiter d'autres sites."""
    crt, key, meta, cnf = (cert_file(n) for n in ("ca.pem", "ca.key", "ca.txt", "ca.cnf"))
    if os.path.exists(crt) and os.path.exists(key) and read_file(meta) == host:
        return crt, key, False
    permitted = ["DNS:localhost", "DNS:%s" % host, "DNS:%s.local" % host]
    permitted += ["IP:%s/%s" % (n.network_address, n.netmask) for n in PRIVATE_NETS]
    write_file(cnf, "[req]\ndistinguished_name=dn\nprompt=no\nx509_extensions=ext\n"
                    "[dn]\nCN=Transfert (%s) - autorite locale %s\n"
                    "[ext]\nbasicConstraints=critical,CA:TRUE,pathlen:0\n"
                    "keyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n"
                    "nameConstraints=critical,%s\n"
                    % (host, secrets.token_hex(3), ",".join("permitted;" + p for p in permitted)))
    openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", crt,
            "-days", "3650", "-config", cnf)
    os.chmod(key, 0o600)
    write_file(meta, host)
    return crt, key, True


def ensure_cert():
    """Certificat du serveur, signé par l'autorité locale ; régénéré si le nom d'hôte ou l'IP ont
    changé, ou à l'approche de son expiration (sans rien réinstaller sur les appareils)."""
    host = socket.gethostname()
    sans = ["DNS:localhost", "DNS:%s.local" % host, "DNS:%s" % host, "IP:127.0.0.1"]
    try:
        ip = ipaddress.ip_address(lan_ip())
        if any(ip in n for n in PRIVATE_NETS):
            sans.append("IP:%s" % ip)
    except ValueError:
        pass
    want = ",".join(sans)
    os.makedirs(CERT_DIR, exist_ok=True)
    ca, ca_key, new_ca = ensure_ca(host)
    crt, key, meta, cnf, csr = (cert_file(n) for n in ("cert.pem", "key.pem", "san.txt", "cert.cnf", "cert.csr"))
    fresh = (not new_ca and os.path.exists(crt) and os.path.exists(key) and read_file(meta) == want
             and subprocess.run(["openssl", "x509", "-in", crt, "-noout", "-checkend", "2592000"],
                                capture_output=True).returncode == 0)
    if not fresh:
        write_file(cnf, "[req]\ndistinguished_name=dn\nprompt=no\n[dn]\nCN=%s.local\n"
                        "[ext]\nbasicConstraints=critical,CA:FALSE\n"
                        "keyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\n"
                        "subjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\nsubjectAltName=%s\n"
                        % (host, want))
        openssl("req", "-new", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", csr, "-config", cnf)
        openssl("x509", "-req", "-in", csr, "-CA", ca, "-CAkey", ca_key, "-set_serial", "0x" + secrets.token_hex(16),
                "-days", "825", "-extfile", cnf, "-extensions", "ext", "-out", crt)
        os.chmod(key, 0o600)
        write_file(meta, want)
    uid = os.environ.get("SUDO_UID")
    if os.geteuid() == 0 and uid:
        for f in [CERT_DIR] + [cert_file(n) for n in os.listdir(CERT_DIR)]:
            os.chown(f, int(uid), int(os.environ.get("SUDO_GID", uid)))
    return crt, key


class Redirect(BaseHTTPRequestHandler):
    """Port 80 : redirige vers la même adresse en HTTPS."""
    def log_message(self, *a):
        pass

    def go(self):
        host = self.headers.get("Host", "")
        host = host[:host.index("]") + 1] if host.startswith("[") else host.split(":")[0]
        if not re.fullmatch(r"[A-Za-z0-9.\-\[\]:]+", host):
            host = socket.gethostname() + ".local"
        path = self.path if self.path.startswith("/") else "/"
        self.send_response(302)
        self.send_header("Location", "https://" + host + path)
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_GET = do_HEAD = do_POST = go


def start_redirect(port=80):
    try:
        r = DualStackServer(("::", port), Redirect)
    except OSError:
        try:
            r = ThreadingHTTPServer(("0.0.0.0", port), Redirect)
        except OSError as e:
            print("Redirection HTTP -> HTTPS indisponible sur le port %d (%s)" % (port, e.strerror))
            return None
    threading.Thread(target=r.serve_forever, daemon=True).start()
    return r


class DualStackServer(ThreadingHTTPServer):
    """Écoute en IPv4 ET IPv6 sur le même port (transfert.local se résout souvent en IPv6 en premier)."""
    address_family = socket.AF_INET6

    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


def make_server():
    try:
        return DualStackServer(("::", PORT), H)
    except OSError as e:
        if e.errno == 98:   # port déjà utilisé : inutile de réessayer en IPv4
            raise
        return ThreadingHTTPServer(("0.0.0.0", PORT), H)   # IPv6 indisponible sur cette machine


def drop_privileges():
    """Lancé via sudo (port < 1024) : une fois le port ouvert, repasse sous l'utilisateur d'origine
    pour que les fichiers reçus lui appartiennent (suppression/déplacement sans sudo)."""
    uid = os.environ.get("SUDO_UID")
    if os.geteuid() != 0 or not uid:
        return
    uid, gid = int(uid), int(os.environ.get("SUDO_GID", uid))
    for base, dirs, files in os.walk(ROOT):        # récupère aussi les fichiers déjà créés en root
        for n in [base] + [os.path.join(base, x) for x in dirs + files]:
            os.chown(n, uid, gid)
    os.setgroups([])
    os.setgid(gid)
    os.setuid(uid)
    print("Droits root abandonnés : fichiers créés au nom de l'utilisateur", uid)


if __name__ == "__main__":
    srv = make_server()
    if USE_TLS:
        crt, key = ensure_cert()
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(crt, key)
        # poignée de main dans le thread de la connexion (et non dans la boucle d'accueil)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True, do_handshake_on_connect=False)
    redirect = start_redirect(80) if USE_TLS and PORT == 443 else None
    drop_privileges()
    print("Dossier :", ROOT)
    scheme = "https" if USE_TLS else "http"
    suffix = "" if PORT == (443 if USE_TLS else 80) else ":%d" % PORT
    q = "?t=" + TOKEN if AUTH else ""
    print("Ouvrez depuis chaque appareil :\n   %s://%s.local%s/%s" % (scheme, socket.gethostname(), suffix, q))
    print("ou par l'adresse IP :\n   %s://%s%s/%s" % (scheme, lan_ip(), suffix, q))
    if USE_TLS:
        print("Pour supprimer l'avertissement du navigateur, installez une fois sur chaque appareil :\n"
              "   %s://%s.local%s/ca.crt" % (scheme, socket.gethostname(), suffix))
        if redirect:
            print("Le port 80 redirige vers HTTPS (http://%s.local fonctionne aussi)." % socket.gethostname())
    if not AUTH:
        print("Aucun jeton : toute personne du réseau peut lire, envoyer et supprimer des fichiers (TRANSFERT_TOKEN=... pour en exiger un).")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
