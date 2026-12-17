import os, json, tempfile
from pathlib import Path
from urllib.parse import urlsplit
ROOT = Path(__file__).resolve().parent
BASE='https://bestcf.pages.dev/'
SOURCES={r:[BASE+f'{p}/{r}.txt' for p in ('tiancheng','tiancheng2')] for r in ('hk','jp','sg','kr','tw','us')}
SOURCES['sg'].append(BASE+'gslege/SG.txt')
SOURCES['亚洲']=['https://raw.githubusercontent.com/burylove-baby/cf-ips/refs/heads/main/asia.txt']
SOURCES['移动']=['https://raw.githubusercontent.com/svip-s/cloudflare_ip/refs/heads/main/best_ips.txt','https://raw.githubusercontent.com/meishero/cf-bestip/refs/heads/main/best_ip_yidong.txt']
SOURCES['全球']=[BASE+p for p in ('wetest/ipv4.txt','uouin/all.txt','cfyes/ipv4.txt','tiancheng/all.txt','tiancheng2/all.txt','vvhan/ipv4.txt','zhixuanwang/ipv4-onlyip.txt')]+['https://raw.githubusercontent.com/ymyuuu/IPDB/refs/heads/main/BestCF/bestcfv4.txt','https://raw.githubusercontent.com/joname1/BestCFip/refs/heads/main/ipv4.txt']
SOURCES['全球'] += [BASE+x for x in ('xinyitang3/ipv4.txt','lzj/all.txt','gslege/Cfxyz.txt','cmliu/all.txt','nirevil/ipv4.txt')]
SOURCES['全球'] += ['https://raw.githubusercontent.com/'+x for x in ('yuanxiawan/cfipv4db/refs/heads/main/cfip.txt','yuanxiawan/ipscan-pages/refs/heads/main/output/ips.txt','LancelotRar/best-cf-ips/refs/heads/main/best-cf-ip-scanned-top400.txt','ahang39/router/refs/heads/main/all.txt','cdngogo/CFIP/refs/heads/main/best_ips.txt','bigshark1024/cfip/refs/heads/main/best_ips.txt','Romaluo/cf-ip/refs/heads/main/IP.txt','xianyuyimu/cfip/refs/heads/main/results/ip.txt')]
CONFIG=Path(__file__).resolve().parent/'sources.json'
DEFAULTS={u:k for k,urls in SOURCES.items() for u in urls}
CITIES=dict(zip('SIN NRT HND KIX HKG ICN GMP TPE KHH BKK KUL MNL CGK SGN HAN LAX SJC SFO SEA FRA AMS LHR CDG SYD BOM DEL'.split(),'新加坡 东京 东京 大阪 香港 首尔 首尔 台北 高雄 曼谷 吉隆坡 马尼拉 雅加达 胡志明 河内 洛杉矶 圣何塞 旧金山 西雅图 法兰克福 阿姆斯特丹 伦敦 巴黎 悉尼 孟买 德里'.split()))
ASIA=set('HKG NRT HND KIX SIN ICN GMP TPE KHH MNL BKK KUL CGK SGN HAN PNH VTE RGN MAA BOM DEL BLR HYD DAC CMB KTM KHI LHE ISB'.split())
REG={'hk':{'HKG'},'jp':{'NRT','HND','KIX','FUK','NGO','OKA','CTS'},'sg':{'SIN'},'kr':{'ICN','GMP','PUS'},'tw':{'TPE','KHH'},'us':set('LAX SJC SFO SEA PDX DEN DFW IAH ORD ATL MIA IAD EWR JFK BOS PHX LAS MSP DTW CLT SLC SAN AUS BNA MCI STL PHL PIT CLE RDU'.split())}

CITIES.update(FUK='福冈',NGO='名古屋',OKA='冲绳',CTS='札幌',PUS='釜山')
ASIA.update(*(REG[k] for k in ('hk','jp','sg','kr','tw')))
PREFS = ROOT/'settings.json'
DEFAULT = dict(host='www.cloudflare.com', workers=50, region='亚洲', proxy='system', core='')


def atomic(path, text):
    with tempfile.NamedTemporaryFile('w', encoding='utf8', dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_text(text,encoding='utf8')
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)


def load(path, defaults):
    obj = defaults.copy()
    if path.exists():
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(data,dict):
            raise ValueError('需要 JSON 对象')
        obj.update(data)
    return obj


def load_sources():
    data=load(CONFIG,{u:dict(group=k, enabled=True) for u,k in DEFAULTS.items()})
    for url, item in data.items():
        u=urlsplit(url)
        if (u.scheme not in ('http','https') or not u.hostname or not isinstance(item,dict)
            or item.get('group') not in SOURCES or type(item.get('enabled')) is not bool):
            raise ValueError('数据源配置格式错误')
    return data


def save(path, obj):
    atomic(path,json.dumps(obj,ensure_ascii=False,indent=2))
