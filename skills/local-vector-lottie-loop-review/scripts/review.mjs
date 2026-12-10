import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync } from 'node:fs';
import { mkdir, mkdtemp, readFile, rename, rm, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';

const packageRoot = fileURLToPath(new URL('../', import.meta.url));
const playerHash = '9588432bec30c8ef8200bac4a67d8aaad881047bc2a6c9fa624d90ec96402410';
const sha256 = bytes => createHash('sha256').update(bytes).digest('hex');

function validate(doc) {
  if (!Number.isInteger(doc.w) || !Number.isInteger(doc.h) || doc.w < 1 || doc.h < 1 ||
      !Number.isFinite(doc.fr) || doc.fr <= 0 || !Number.isFinite(doc.ip) || !Number.isFinite(doc.op) ||
      Math.floor(doc.op - doc.ip) < 1 || !Array.isArray(doc.layers))
    throw Error('Expected a Lottie composition with dimensions, a positive frame rate, and visible frame range.');
  if (doc.segments?.length || doc.fonts?.list?.length || doc.slots && Object.keys(doc.slots).length)
    throw Error('Provide a standalone vector composition without external segments, font resources, or dynamic slots.');
  const assets = doc.assets ?? [];
  if (!Array.isArray(assets) || assets.some(a => !Array.isArray(a.layers) || a.p || a.u))
    throw Error('Only internal vector precomposition assets are supported.');
  const ids = new Set(assets.map(a => a.id));
  for (const layers of [doc.layers, ...assets.map(a => a.layers)]) {
    for (const l of layers) {
      if (![0,1,3,4].includes(l.ty) || l.ddd || l.ef?.length || l.ty === 0 && !ids.has(l.refId))
        throw Error('Unsupported layer or unresolved precomposition; use 2D shape, solid, null or local precomp layers.');
    }
  }
  const nodes = [doc];
  while (nodes.length) {
    const node = nodes.pop();
    if (typeof node.x === 'string') throw Error('Expressions require another player; use keyframed vector properties.');
    for (const value of Object.values(node)) if (value && typeof value === 'object') nodes.push(value);
  }
}

// Chrome DevTools uses NUL-delimited JSON on two inherited pipes. No network port is opened.
function chromiumPipe(executable, folder) {
  const child = spawn(executable, ['--headless=new','--no-first-run','--no-default-browser-check',
    '--disable-background-networking','--disable-component-update','--disable-sync','--disable-crash-reporter',
    '--remote-debugging-pipe','--user-data-dir='+path.join(folder,'profile'),'about:blank'],
    {stdio:['ignore','ignore','ignore','pipe','pipe'], windowsHide:true,
     env:{...process.env,TEMP:folder,TMP:folder,TMPDIR:folder}});
  const waiting = new Map();
  let sequence = 0, buffer = '', networkRequests = 0;
  const exited = new Promise(resolve => child.once('close', resolve));
  function fail(error) { for (const w of waiting.values()) w.reject(error); waiting.clear(); }
  child.on('error', fail);
  child.on('close', () => fail(Error('Chromium closed the debugging pipe.')));
  child.stdio[3].on('error', fail);
  child.stdio[4].setEncoding('utf8');
  child.stdio[4].on('data', chunk => {
    buffer += chunk;
    for (let end; (end = buffer.indexOf('\0')) >= 0;) {
      const msg = JSON.parse(buffer.slice(0,end));
      buffer = buffer.slice(end+1);
      if (msg.method === 'Network.requestWillBeSent' && /^https?:/i.test(msg.params.request.url)) networkRequests++;
      const pending = waiting.get(msg.id);
      if (!pending) continue;
      waiting.delete(msg.id);
      if (msg.error) pending.reject(Error(msg.error.message)); else pending.resolve(msg.result);
    }
  });
  function send(method, params={}, sessionId) {
    return new Promise((resolve,reject) => {
      const id = ++sequence;
      waiting.set(id,{resolve,reject});
      child.stdio[3].write(JSON.stringify({id,method,params,sessionId})+'\0');
    });
  }
  return {send,child,exited,networkRequests:() => networkRequests};
}

async function render(doc, digest, executable, maxEdge, timeout, scratch) {
  const player = await readFile(path.join(packageRoot,'runtime','lottie_light.min.js'));
  if (sha256(player) !== playerHash) throw Error('Bundled player SHA-256 mismatch.');
  const frames = await readFile(path.join(packageRoot,'scripts','frames.js'),'utf8');
  const chrome = chromiumPipe(executable,scratch);
  const timer = setTimeout(() => chrome.child.kill(),timeout*1000);
  try {
    const version = await chrome.send('Browser.getVersion');
    const {targetId} = await chrome.send('Target.createTarget',{url:'about:blank'});
    const {sessionId} = await chrome.send('Target.attachToTarget',{targetId,flatten:true});
    const send = (method,params) => chrome.send(method,params,sessionId);
    await send('Network.enable');
    await send('Network.emulateNetworkConditions',{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
    const {frameTree} = await send('Page.getFrameTree');
    await send('Page.setDocumentContent',{frameId:frameTree.frame.id,html:
      '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src blob: data:; style-src \'unsafe-inline\'"><body></body>'});
    async function evaluate(expression) {
      const reply = await send('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});
      if (reply.exceptionDetails) throw Error(reply.exceptionDetails.exception?.description || reply.exceptionDetails.text);
      return reply.result.value;
    }
    await evaluate(player.toString('utf8')+'\n;0');
    const encoded = Buffer.from(JSON.stringify(doc),'utf8').toString('base64');
    const {result,images} = await evaluate(frames + '\nreviewFrames(JSON.parse(new TextDecoder().decode(' +
      'Uint8Array.from(atob("'+encoded+'"), c => c.charCodeAt(0)))),'+maxEdge+')');
    if (chrome.networkRequests()) throw Error('Input attempted an external web request.');
    return {images, report:{...result,inputSHA256:digest,playerSHA256:playerHash,chromium:version.product,externalWebRequests:0}};
  } finally {
    clearTimeout(timer);
    if (chrome.child.exitCode === null && !chrome.child.killed) {
      const force = setTimeout(() => chrome.child.kill(),3000);
      try { await chrome.send('Browser.close'); } catch {}
      await chrome.exited;
      clearTimeout(force);
    } else await chrome.exited;
  }
}

async function main() {
  const {values, positionals} = parseArgs({allowPositionals:true,options:{
    chrome:{type:'string'}, 'max-edge':{type:'string',default:'512'}, timeout:{type:'string',default:'240'}
  }});
  if (positionals.length !== 2) throw Error('Usage: node review.mjs INPUT.json NEW_OUTPUT_DIRECTORY [--chrome PATH] [--max-edge N] [--timeout SECONDS]');
  const [input,output] = positionals.map(p => path.resolve(p));
  if (existsSync(output)) throw Error('Choose a new output directory.');
  const maxEdge = Number(values['max-edge']), timeout = Number(values.timeout);
  if (!Number.isInteger(maxEdge) || maxEdge < 1 || !Number.isSafeInteger(timeout) || timeout <= 0 || timeout > 2147483)
    throw Error('max-edge and timeout must be positive integers within the platform timer range.');
  const chrome = values.chrome || [process.env.LOTTIE_CHROMIUM,
    process.env.ProgramFiles && path.join(process.env.ProgramFiles,'Google/Chrome/Application/chrome.exe'),
    process.env['ProgramFiles(x86)'] && path.join(process.env['ProgramFiles(x86)'],'Microsoft/Edge/Application/msedge.exe'),
    '/usr/bin/chromium','/usr/bin/google-chrome','/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'].find(p=>p && existsSync(p));
  if (!chrome || !existsSync(chrome)) throw Error('Set --chrome to an installed Chromium executable.');
  const raw = await readFile(input);
  const doc = JSON.parse(raw.toString('utf8').replace(/^\uFEFF/,''));
  validate(doc);
  const parent = path.dirname(output);
  await mkdir(parent,{recursive:true});
  const scratch = await mkdtemp(path.join(parent,'.lottie-review-'));
  try {
    const {report,images} = await render(doc,sha256(raw),chrome,maxEdge,timeout,scratch);
    const ready = path.join(scratch,'result');
    await mkdir(ready);
    for (const [name,data] of Object.entries(images)) await writeFile(path.join(ready,name),Buffer.from(data,'base64'));
    await writeFile(path.join(ready,'report.json'),JSON.stringify(report,null,2)+'\n');
    await rename(ready,output);
    console.log(report.observation+'  '+path.join(output,'report.json'));
  } finally { await rm(scratch,{recursive:true,force:true,maxRetries:8,retryDelay:200}); }
}

main().catch(e => { console.error(e.message);process.exitCode=1; });
