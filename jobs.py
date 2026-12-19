"""Background ownership of candidates and batch state."""
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit
import downloads
import catalog
import uuid
from datetime import datetime
import probe
import storage
from endpoints import parse
from settings import SOURCES
from tasks import guard, bounded


@dataclass
class Batch:
    tags: dict = field(default_factory=dict)
    rows: list = field(default_factory=list)
    stats: list = field(default_factory=list)
    failed: list = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    scope: list = field(default_factory=list)
    directory: Path = None
    origins: dict = field(default_factory=dict)

    def save(self):
        self.meta['sources_by_endpoint']=self.origins
        self.directory=storage.snapshot(self.tags,self.rows,self.stats,self.failed,self.meta,self.scope)


def warning(errors):
    return f'，异常 {len(errors)} 条，行或记录 {errors[:5]}' if errors else ''


def run(old,mode,options,sources,group,arg,stop,emit):
    batch=Batch(dict(old.tags),origins={x:list(v) for x,v in old.origins.items()})
    network=options.get('network','')
    sets={}
    notes=[]
    try:
        proxy=options['proxy']
        region=options['region']
        host=options['host']
        try:timeout=max(1,min(20,int(options.get('probe_timeout',4))))
        except (TypeError,ValueError):timeout=4
        try:attempts=max(1,min(5,int(options.get('probe_attempts',2))))
        except (TypeError,ValueError):attempts=2
        testing=mode in ('测速','一键优选')
        batch.meta=dict(mode=mode,group=group,region=region,host=host,network=options.get("network",""),
                        probe_timeout=timeout,probe_attempts=attempts,run_id=uuid.uuid4().hex)
        def merge(items,tag):
            for item in items:
                guard(stop)
                batch.tags[item]=batch.tags.get(item,set()) | {tag}

        if mode=='加入候选':
            for tag,items,origin in arg:
                merge(items,tag)
                for ip in items:
                    ids=batch.origins.setdefault(ip,[])
                    if origin not in ids:
                        ids.append(origin)
            notes.append(f'当前共 {len(batch.tags)} 个端点')
        if mode=='导入':
            errors=[]
            data=parse(Path(arg).read_text('utf-8-sig',errors='replace'),errors,stop)
            if not data:
                raise ValueError('没有有效端点'+warning(errors))
            merge(data,'本地')
            notes.append(f'导入 {len(data)}'+warning(errors))
        if mode=='官方随机':
            data,note=downloads.official(*arg,proxy,stop)
            merge(data,'官方随机')
            notes.append(f'抽样 {len(data)} {note}')
        reuse=mode=='一键优选' and bool(old.tags)
        if reuse:
            notes.append('复用当前候选，未拉取')
            batch.meta['reuse']=True
        if mode=='拉取' or (mode=='一键优选' and not reuse):
            keys=set(SOURCES) if region=='全球' else (
                set(SOURCES)-{'us'} if region=='亚洲' else {region})
            urls=catalog.available(sources,network,keys)
            if not urls:
                raise ValueError('没有到期的匹配源，请查看数据中心或手动复查')
            ok=0
            for url,job in bounded(urls,lambda u:downloads.fetch(u,proxy,stop),16,stop,pausable=True):
                k=catalog.key(url)
                sets[k]=set()
                try:
                    data,errors=job.result()
                    sets[k]=data
                    if data:
                        try:
                            catalog.cache(k,data)
                        except OSError:
                            if '部分缓存写入失败' not in notes:
                                notes.append('部分缓存写入失败')
                    for ip in data:
                        ids=batch.origins.setdefault(ip,[])
                        if k not in ids:
                            ids.append(k)
                    merge(data,sources[url]['group'])
                    ok+=bool(data)
                    status=('成功' if data else '无IP')+warning(errors)
                    count=len(data)
                except InterruptedError:
                    raise
                except Exception as exc:
                    status=str(exc) if isinstance(exc,(ValueError,OSError)) else type(exc).__name__
                    count=0
                label=f'#{list(sources).index(url)+1} {urlsplit(url).hostname}'
                batch.stats.append((label,count,status))
                emit('status',f'已拉取 {len(batch.stats)}/{len(urls)}，有效 {ok}')
            guard(stop)
            if not ok:
                catalog.record(network,sets,{},set(),set())
                emit('stats',batch.stats)
                raise ValueError('所有来源均失败或无有效端点，请查看数据源统计')
            notes.append(f'有效来源 {ok}/{len(urls)}')
            if ok<len(urls):
                notes.append('部分来源失败或为空')
        guard(stop)
        if testing:
            batch.scope=storage.select(batch.tags,group)
            if mode=='测速' and isinstance(arg,Batch):
                batch.scope=list(dict.fromkeys(ip for ip in (arg.scope or sorted(arg.tags)) if ip in arg.tags))
                batch.meta.update(mode='历史复测',parent=arg.directory.name)
                notes.append('历史复测，未拉取')
            if not batch.scope and (mode=='测速' or reuse):
                raise ValueError('当前筛选无待测候选，请调整候选来源')
            if not batch.scope:
                notes.append('当前筛选无匹配，已保留拉取结果')
            total=len(batch.scope)
            if total:
                emit('begin',total)
            def check(ip):
                return probe.measure(ip,host,None,stop,timeout,attempts)
            for i,(ip,job) in enumerate(bounded(batch.scope,check,options['workers'],stop,pausable=True),1):
                try:
                    row=job.result()
                    batch.meta.setdefault('_observations',[]).append((ip,row[1],datetime.now().astimezone().isoformat(timespec='seconds')))
                    probe.require_region(row[1],region)
                    batch.rows.append(row)
                    emit('row',row)
                except InterruptedError:
                    break
                except Exception as exc:
                    batch.failed.append((ip,str(exc) or type(exc).__name__))
                    emit('failed',batch.failed[-1])
                if i%20==0 or i==1:
                    emit('status',f'已测 {i}/{total} | 可用 {len(batch.rows)}')
            batch.rows.sort(key=lambda r:r[2])
            notes.append(f'已测 {len(batch.rows)+len(batch.failed)}/{total}，可用 {len(batch.rows)}')
        else:
            guard(stop)
        if sets or (testing and batch.origins):
            try:
                catalog.record(network,sets,batch.origins,{r[0] for r in batch.rows},{r[0] for r in batch.failed})
            except OSError:
                notes.append('健康统计写入失败')
        batch.meta['cancelled']=stop.is_set()
        batch.meta['attempted']=len(batch.rows)+len(batch.failed)
        summary=('已停止' if stop.is_set() else mode+'结束')+' | '+' · '.join(notes)
        try:
            batch.save()
        except OSError as exc:
            summary+=' | 保存失败，可重新导出：'+str(exc)
        emit('batch',(batch,summary))
    except InterruptedError:
        emit('status','已停止，保留原批次')
    except Exception as exc:
        emit('status',f'{mode}失败：{exc}')
    finally:
        emit('done',None)
