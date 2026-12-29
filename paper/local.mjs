// Single-user, loopback-only entry point. Never trust a supplied identity header.
import {createServer} from 'node:http';
import {mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {execFile} from 'node:child_process';
import {database,loadObserver} from './runner.mjs';
import {makeServer} from './server.mjs';

const read=name=>readFileSync(new URL(name,import.meta.url),'utf8');
function assets(){
  const bundle=JSON.parse(read('../fno/report.json'));
  for(const name of ['latest','robustness','extended','friction','patterns','lab','walkforward','accuracy','chart_check']){
    bundle[name]=JSON.parse(read('../fno/'+name+'.json'));
  }
  bundle.observer=loadObserver();
  if(bundle.options.ml_pick!=='ML profit'||bundle.protocol.size!==65)throw Error('Incompatible model');
  return {bundle,resources:{page:read('index.html'),css:read('desk.css'),client:read('review.js')+'\n'+read('desk.js')}};
}

function localDesk(dir,{request=fetch,time=Date.now}={}){
  const {bundle,resources}=assets();
  const site=makeServer(bundle,resources,request,time);
  const DB=database(dir);
  const server=createServer(async (req,res)=>{
    function reject(code){res.writeHead(code);res.end()}
    try{
      const host='127.0.0.1:'+server.address().port;
      const origin='http://'+host;
      if(req.headers.host!==host||!/^\/[a-z.]*$/.test(req.url)||
         !['same-origin','none',undefined].includes(req.headers['sec-fetch-site'])||
         (req.headers.origin&&req.headers.origin!==origin))return reject(403);
      if(!['GET','POST'].includes(req.method))return reject(405);
      const headers=new Headers({'oai-authenticated-user-id':'local'});
      for(const key of ['origin','content-type','x-paper-desk']){
        if(req.headers[key])headers.set(key,req.headers[key]);
      }
      const chunks=[];
      let size=0;
      for await(const part of req){
        size+=part.length;
        if(size>10000)return reject(413);
        chunks.push(part);
      }
      const body=req.method==='POST'?Buffer.concat(chunks):undefined;
      const result=await site.fetch(new Request(origin+req.url,{method:req.method,headers,body}),{DB});
      res.writeHead(result.status,Object.fromEntries(result.headers));
      res.end(Buffer.from(await result.arrayBuffer()));
    }catch{reject(500)}
  });
  server.on('close',()=>DB.close());
  return server;
}

async function offline(file){
  const {bundle,resources}=assets();
  const site=makeServer(bundle,resources);
  const res=await site.fetch(new Request('https://offline.invalid/research',{
    headers:{'oai-authenticated-user-id':'offline'}
  }),{});
  if(!res.ok)throw Error('Cannot load research');
  const data=(await res.text()).replaceAll('<','\\u003c');
  const page=resources.page.replace(/<link rel="stylesheet".*<\/script>/,()=>
    '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; script-src \'unsafe-inline\'; img-src data:; form-action \'none\'">'+
    '<style>'+resources.css+'</style>').replace('</body>',()=>
    '<script type="application/json" id="snapshot">'+data+'</script><script>'+resources.client+'</script></body>');
  mkdirSync(dirname(file),{recursive:true});
  writeFileSync(file,page);
}

if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  if(process.argv[2]==='--offline'){
    await offline(process.argv[3]||'out/AlgoBot.html');
  }else{
    const server=localDesk(resolve('out/fno/paper'));
    server.listen(0,'127.0.0.1',()=>{
      const url='http://127.0.0.1:'+server.address().port+'/';
      console.log('Local paper desk',url,'\nKeep this terminal open. Press Ctrl+C to stop.');
      if(process.platform==='win32')execFile('rundll32.exe',['url.dll,FileProtocolHandler',url]);
    });
  }
}
export {localDesk,offline};
