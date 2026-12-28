from pathlib import Path
import hashlib,json,os,re,shutil,sys,time,urllib.request,zipfile,subprocess
start=time.monotonic()
pack=Path('pack').resolve()
base='https://github.com/Kewz4/Cobble-Music/releases/download/'
stage='input'
def mark(event,*values):
 print(int(time.monotonic()-start),event,*values,flush=True)
def check(ok):
 if not ok: raise ValueError()
def get(url):
 with urllib.request.urlopen(url,timeout=60) as response:return response.read()
def diagnose(path):
 if not Path(path).exists():return
 lines=Path(path).read_text(errors='replace').lower().splitlines()
 for i,line in enumerate(lines):
  if 'true vulkan could not be set up' in line:
   for k in ('renderer-store','renderer-state','staging','transaction','payload','backup','native-','jar-','.tmp','.jar','.zip','mods/','parts/','config/'):
    if k in line:mark('reason','renderer',k.rstrip('/'),'line',i+1)
  status=re.search(r'http (\d{3})\b',line)
  if status and ('github api' in line or 'rate limit remaining' in line):
   remaining=re.search(r'rate limit remaining (\d+)',line)
   if status[1]!='200' or (remaining and int(remaining[1])==0):
    mark('reason','HTTP',int(status[1]),'remaining',int(remaining[1]) if remaining else 'unknown','line',i+1)
 for phrase in ('rate limit remaining 0','offline launch','no signed modpack','no file was changed','unavailable','skipping','not installed','no update','blocked','timed out','invalid','untrusted','forbidden','signature verification failed','cannot','stopped','unable','not found','not supported','no space left','signature verification failed','incompatible mods','requires version','which is missing','mod resolution encountered','outofmemoryerror','unsatisfiedlinkerror','mixin apply failed','could not execute entrypoint','exception in thread','caused by:','fatal error','failed','true vulkan could not be set up','renderer cache skipped','renderer storage full','no matching standard jar','extra file at','invalid renderer entry','missing embedded','true vulkan ready','nosuchfileexception','filenotfoundexception','nullpointerexception','ioexception','invaliddataexception','download failed','hash mismatch','accessdeniedexception','argumentexception','illegalstateexception','runtimeexception','runtime error','network failure','transaction','rolled back','integrity check failed','update installed','renderer capabilities','no pack release','missing','no such file','outofmemoryerror','network','download verified','connection reset','connection closed','timeout','timed out','verify updates','exception'):
  for i in range(len(lines)-1,-1,-1):
   if phrase in lines[i]:
    mark('reason',phrase,'line',i+1)
    break
def loader():
 floors=[]
 for jar in (pack/'mods').glob('*.jar'):
  with zipfile.ZipFile(jar) as z:
   if 'fabric.mod.json' not in z.namelist():continue
   try:dep=json.loads(z.read('fabric.mod.json')).get('depends',{}).get('fabricloader',[])
   except json.JSONDecodeError:continue
   bounds=[tuple(map(int,m.groups())) for s in ([dep] if isinstance(dep,str) else dep)
           if (m:=re.match(r'^\s*(?:>=|=|~|\^)?\s*(\d+)\.(\d+)\.(\d+)',s))]
   if bounds:floors.append(min(bounds))
 return '.'.join(map(str,max(floors)))
def prepare(v,mode):
 global stage
 first=v=='first'
 check(first or re.fullmatch(r'\d+\.\d+\.\d+',v))
 version='1.0.6'
 name='kewz-cobblemon-updater-'+version+'.jar'
 tag='linux-updater-v'+version
 stage='updater-release'
 sha='e348c6bc104a9063d4151f7a4436f04d28fcc2789920b03000651dc1c72d0c64'
 inst=pack/'cobble-music-updater'
 inst.mkdir(parents=True)
 if first:
  stage='first-manifest'
  v=json.loads(get(base+'modpack-first/cobble-music-update.json'))['version']
  check(re.fullmatch(r'\d+\.\d+\.\d+',v))
  (inst/'lane.txt').write_text('first\n')
 stage='updater-digest'
 candidate=os.getenv('CANDIDATE','')
 pin=os.getenv('CANDIDATE_SHA','')
 oldname=name
 oldsha=sha
 oldtag=tag
 if candidate or pin:
  check(not first and (candidate,pin)==('linux-updater-1.0.7-rc1','5932a115664f83c8bd229f492ee878c483a1101368ce0fc0b740a54487a4afc4'))
  version='1.0.7'
  name='kewz-cobblemon-updater-1.0.7.jar'
  sha=pin
  data=get('https://github.com/Kewz4/pack-checks/releases/download/'+candidate+'/'+name)
 else:
  data=get(base+tag+'/'+name)
 check(hashlib.sha256(data).hexdigest()==sha)
 jar=inst/name
 jar.write_bytes(data)
 (pack/'config').mkdir()
 (pack/'config/kewz-renderer.json').write_text(json.dumps(dict(renderer=mode,by='player')))
 import minecraft_launcher_lib as lib
 from concurrent.futures import ThreadPoolExecutor
 home=Path('base').resolve()
 home.mkdir()
 pool=ThreadPoolExecutor(1)
 vanilla=pool.submit(lib.install.install_minecraft_version,'1.21.1',str(home))
 stage='install'
 mark(stage,version,v,mode,shutil.disk_usage('.').free)
 def monitor(stream):
  seen=set()
  with open('installer.log','wb') as f:
   for line in stream:
    f.write(line)
    for token,label in ((b'Installing verified files','download-complete'),(b'committed and verified:','files-in-place')):
     if label not in seen and token in line:
      seen.add(label)
      mark(label)
  return seen
 with subprocess.Popen(['java','-cp',str(jar),'com.kewz.cobblemon.updater.PreLaunchMain',str(pack)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT) as proc, ThreadPoolExecutor(1) as watch:
  marks=watch.submit(monitor,proc.stdout)
  try:rc=proc.wait(timeout=1200)
  except subprocess.TimeoutExpired:
   proc.kill()
   raise
  seen=marks.result()
  check(rc==0)
 stage='installed-version'
 check(json.loads((pack/'config/cobble-music-pack-version.json').read_text())['version']==v)
 if 'files-in-place' not in seen:mark('files-in-place')
 if candidate:
  stage='warm'
  previous=get(base+oldtag+'/'+oldname)
  check(hashlib.sha256(previous).hexdigest()==oldsha)
  oldjar=Path(oldname).resolve()
  oldjar.write_bytes(previous)
  for executable in (oldjar,jar):
   # The installer creates a start marker before each launch. Here no game has started yet.
   (inst/'true-vulkan-trying.json').unlink(missing_ok=True)
   result=subprocess.run(['java','-cp',str(executable),'com.kewz.cobblemon.updater.PreLaunchMain',str(pack)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=300)
   check(result.returncode==0)
   from datetime import datetime
   lines=(inst/'updater.log').read_text(errors='replace').splitlines()
   i=max(i for i,line in enumerate(lines) if 'Checking GitHub Releases...' in line)
   actual=json.loads((pack/'config/cobble-music-pack-version.json').read_text())['version']
   if actual!=v:
    mark('release-changed')
    raise ValueError()
   j=next((j for j in range(i,len(lines)) if 'Verified release '+v+' inventory' in lines[j]),None)
   if j is None:
    for key in ['Converging directly','committed and verified','Repair needed','Checking only newest','Checking all published','unavailable','could not finish','fallback','Exception','no signed']:
     mark('diagnosis',key,sum(key in x for x in lines[i:]))
    raise ValueError()
   stamp=lambda line:datetime.fromisoformat(line.split()[0])
   elapsed=(stamp(lines[j])-stamp(lines[i])).total_seconds()
   fast=any('Checking only newest signed manifest' in line for line in lines[i:j])
   full=any('Checking all published releases...' in line for line in lines[i:j])
   mark('warm-seconds',version if executable==jar else '1.0.6',round(elapsed,3),'newest' if fast else 'catalog')
   if executable==jar:check(fast and not full)
 stage='renderer'
 mark('inventory',len(list((pack/'mods').glob('*.jar'))),int((inst/'capabilities.json').exists()),int((inst/'renderer-state.json').exists()))
 if (inst/'capabilities.json').exists():
  caps=json.loads((inst/'capabilities.json').read_text())
  mark('offered',int('true_vulkan' in caps.get('rendererSets',[])),int(caps.get('active')=='true_vulkan'))
 native=pack/'mods/kewz-tv-linux-1.0.0.jar'
 state=inst/'renderer-state.json'
 if mode=='true_vulkan':
  if not state.exists():mark('renderer-selection-failed',len(list((inst/'renderer-store').glob('*.jar'))))
  check(json.loads(state.read_text())['active']==mode)
  check(hashlib.sha256(native.read_bytes()).hexdigest()=='34ec76d3ff8531a1ca2f78beb16f78a12278193b3c1bce042e0bc6b07fab4cd4')
 else:check(not native.exists() and (not state.exists() or json.loads(state.read_text()).get('active')!= 'true_vulkan'))
 stage='loader'
 lv=loader()
 mark('installed',v,mode,lv)
 stage='runtime'
 vanilla.result()
 pool.shutdown()
 mark('runtime')
 lib.fabric.install_fabric('1.21.1',str(home),loader_version=lv,java='java')
 args=lib.command.get_minecraft_command(f'fabric-loader-{lv}-1.21.1',str(home),dict(username='Test',uuid='00000000-0000-4000-8000-000000000001',token='',executablePath='java',gameDirectory=str(Path('pack').resolve()),jvmArguments=['-Xmx8G','-Xms512M','-XX:ActiveProcessorCount=4','-Djava.awt.headless=false']))
 check(str(Path('pack').resolve()) in args)
 Path('args.json').write_text(json.dumps(args+['--demo']))
 mark('ready',shutil.disk_usage('.').free)
def healthy():
 if any((pack/'crash-reports').glob('*')) or any(pack.glob('hs_err_pid*')):
  mark('reason','crash report')
  raise RuntimeError()
 for i,line in enumerate(Path('private.log').read_bytes().lower().splitlines(),1):
  for token in (b'incompatible mods',b'mod resolution encountered an incompatible mod set',b'could not execute entrypoint stage',b'exception in thread "render thread"'):
   if token in line:
    mark('reason',token.decode(),'line',i)
    raise RuntimeError()
  if b'which is missing' in line and re.search(rb'\brequires\b',line):
   mark('reason','missing required dependency','line',i)
   raise RuntimeError()
def launch(mode):
 global stage
 stage='graphics'
 mark('starting',mode)
 args=json.loads(Path('args.json').read_text())
 if mode=='true_vulkan':
  icd=next(Path('/usr/share/vulkan/icd.d').glob('lvp*.json'))
  os.environ['VK_DRIVER_FILES']=str(icd)
  subprocess.run(['vulkaninfo','--summary'],check=True,capture_output=True,timeout=20)
  mark('lavapipe-available')
 stage='title'
 with open('private.log','wb') as log:
  proc=subprocess.Popen(args,stdout=log,stderr=log,cwd='pack')
  try:
   peak=0;passes=0
   for sec in range(480):
    time.sleep(1)
    if proc.poll() is not None:break
    try:
     rss=int(re.search(r'VmRSS:\s+(\d+)',Path('/proc/%d/status'%proc.pid).read_text())[1]);peak=max(peak,rss)
    except Exception:continue
    if sec%10==9:
     logbytes=Path('private.log').read_bytes().lower()
     healthy()
    if sec%30==29:
     hist=subprocess.run(['jcmd',str(proc.pid),'GC.class_histogram'],capture_output=True,timeout=45).stdout
     title=b'net.minecraft.class_442 ' in hist or b'net.minecraft.class_442\n' in hist
     splash=b'net.minecraft.class_425 ' in hist or b'net.minecraft.class_425\n' in hist
     mark('sample',sec+1,peak,int(title),int(splash),len(hist),len(logbytes))
     if sec==149 and peak<2000000:raise TimeoutError()
     passes=passes+1 if title and not splash else 0
     if passes>=2:
      raw=subprocess.run(['import','-window','root','-resize','64x36!','-depth','8','rgb:-'],capture_output=True,timeout=10,check=True).stdout
      count=len(set(zip(raw[::3],raw[1::3],raw[2::3])))
      mark('title-candidate',mode,peak,count)
      check(count>16)
      healthy()
      check(proc.poll() is None)
      mark('GREEN',mode)
      return

   healthy()
   if proc.poll() is None:raise TimeoutError()
   diagnose('private.log')
   raise RuntimeError()
  finally:
   if proc.poll() is None:
    proc.terminate()
    try:proc.wait(timeout=15)
    except subprocess.TimeoutExpired:proc.kill();proc.wait()

try:
 mode=sys.argv[2]
 check(mode in ('standard','true_vulkan'))
 if sys.argv[1]=='prepare':prepare(sys.argv[3],mode)
 else:launch(mode)
except (TimeoutError,subprocess.TimeoutExpired):
 mark('SLOW',stage)
 sys.exit(2)
except Exception as e:
 mark('RED',stage,type(e).__name__,getattr(e,'code',0))
 if stage in ('renderer','installed-version','install'):diagnose(pack/'cobble-music-updater/updater.log')
 if Path('private.log').exists() and stage!='title':diagnose('private.log')
 elif stage in ('renderer','installed-version','install'):diagnose('installer.log')
 sys.exit(1)




