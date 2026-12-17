"""Longest-prefix geographic hints and sampling without expanding networks."""
import bisect
import csv
import io
import ipaddress
import random
import re
from pathlib import Path
from endpoints import fmt,endpoint
import storage
from tasks import guard

DEFAULT='https://api.cloudflare.com/local-ip-ranges.csv'
COUNTRIES={code:cc for cc,values in {
    'HK':'HKG','JP':'NRT HND KIX FUK NGO OKA CTS','SG':'SIN','KR':'ICN GMP PUS','TW':'TPE KHH',
    'US':'LAX SJC SFO SEA','TH':'BKK','MY':'KUL','PH':'MNL','ID':'CGK','VN':'SGN HAN',
    'DE':'FRA','NL':'AMS','GB':'LHR','FR':'CDG','AU':'SYD','IN':'BOM DEL'
}.items() for code in values.split()}


def read(text):
    rows={}
    for line in csv.reader(io.StringIO(text)):
        if len(line)<2 or line[0].strip().startswith('#'):
            continue
        try:
            n=ipaddress.ip_network(line[0].strip(),strict=False)
        except ValueError:
            continue
        country=line[1].strip().upper()
        if not re.fullmatch('[A-Z]{2}',country) or not n.is_global or n.is_multicast:
            continue
        rows[n]=(country,*[(x.strip()[:80]) for x in (line[2:4]+['',''])[:2]])
    if not rows:
        raise ValueError('没有有效的公网 GeoFeed 记录，保留原缓存')
    return rows


def feed_path():
    return storage.ROOT/'geofeed.csv'


def encode(rows):
    out=io.StringIO()
    writer=csv.writer(out)
    for n,fields in rows.items():
        writer.writerow([str(n),*fields])
    return out.getvalue()


def intersect(nets,rows,countries):
    if not countries:
        return list(ipaddress.collapse_addresses(nets))
    # Split on feed boundaries. Subprefixes override broader country labels.
    segments=[]
    for parent in ipaddress.collapse_addresses(nets):
        events={}
        for n,(cc,*_) in rows.items():
            if n.version!=parent.version or not n.overlaps(parent):
                continue
            lo=max(int(n.network_address),int(parent.network_address))
            hi=min(int(n.broadcast_address),int(parent.broadcast_address))+1
            events.setdefault(lo,[]).append((n.prefixlen,cc))
            events.setdefault(hi,[]).append((n.prefixlen,None))
        active={}
        previous=None
        cls=parent.network_address.__class__
        for x in sorted(events):
            if active and active[max(active)] in countries:
                segments.extend(ipaddress.summarize_address_range(cls(previous),cls(x-1)))
            for length,code in sorted(events[x],key=lambda e:e[1] is not None):
                if code:
                    active[length]=code
                else:
                    active.pop(length,None)
            previous=x
    return list(ipaddress.collapse_addresses(segments))


def previous_addresses(version,stop):
    used=set()
    for path in (storage.ROOT/'results').glob('*/result.csv'):
        guard(stop)
        for file in (path,path.with_name('failed.csv')):
            if file.exists():
                with file.open(encoding='utf-8-sig',newline='') as f:
                    for row in csv.reader(f):
                        try:
                            addr=ipaddress.ip_address(endpoint(row[0])[0])
                            if addr.version==version:
                                used.add(int(addr))
                        except (ValueError,IndexError):
                            continue
    return sorted(used)


def sample(nets,count,port,balanced,excluded,stop):
    # Sparse Fisher-Yates: O(number drawn) space, supports >64 bit ranges.
    pools=[]
    for n in nets:
        lo=int(n.network_address)
        hi=lo+n.num_addresses
        skip=excluded[bisect.bisect_left(excluded,lo):bisect.bisect_left(excluded,hi)]
        if n.num_addresses>len(skip):
            pools.append((n,lo,[x-lo-i for i,x in enumerate(skip)],n.num_addresses-len(skip)))
    if not pools:
        raise ValueError('无可抽样地址，请核对地区、地址族及历史排除')
    out=set()
    def draw(size):
        swaps={}
        while size:
            i=random.randrange(size)
            size-=1
            yield swaps.get(i,i)
            swaps[i]=swaps.get(size,size)
    def add(pool,i):
        guard(stop)
        n,lo,skip,_=pool
        addr=n.network_address.__class__(lo+i+bisect.bisect_right(skip,i))
        out.add(fmt(str(addr),port))
    if balanced:
        random.shuffle(pools)
        active=[(p,draw(p[3])) for p in pools]
        while active and len(out)<count:
            remaining=[]
            for p,g in active:
                i=next(g,None)
                if i is not None:
                    add(p,i)
                    remaining.append((p,g))
                if len(out)>=count:
                    break
            active=remaining
    else:
        bounds=[0]
        for pool in pools:
            bounds.append(bounds[-1]+pool[3])
        for j in draw(bounds[-1]):
            k=bisect.bisect_right(bounds,j)-1
            add(pools[k],j-bounds[k])
            if len(out)>=count:
                break
    return out


def generate(text,codes,count,port,balanced,exclude,stop):
    nets=[ipaddress.ip_network(x) for x in text.replace(',',' ').split()]
    if not nets or len({n.version for n in nets})!=1 or any(not n.is_global or n.is_multicast for n in nets):
        raise ValueError('请填同一地址族的公网 CIDR')
    if not 1<=count<=50000 or not 1<=port<=65535:
        raise ValueError('数量范围 1–50000，端口范围 1–65535')
    countries=set(codes.replace(',',' ').upper().split())
    if countries:
        if not feed_path().exists():
            raise ValueError('请先导入或在线更新 GeoFeed')
        nets=intersect(nets,read(feed_path().read_text('utf-8-sig')),countries)
    else:
        reduced=[]
        for n in sorted(set(nets),key=lambda n:(int(n.network_address),n.prefixlen)):
            if not reduced or not n.subnet_of(reduced[-1]):
                reduced.append(n)
        nets=reduced
    used=previous_addresses(nets[0].version,stop) if exclude and nets else []
    return sample(nets,count,port,balanced,used,stop)


COUNTRIES.update({'AMS': 'NL', 'AMM': 'JO', 'ADL': 'AU', 'QWJ': 'BR', 'ACC': 'GH', 'AMD': 'IN', 'ABQ': 'US', 'AKL': 'NZ', 'ATH': 'GR', 'ARI': 'CL', 'ALG': 'DZ', 'ALA': 'KZ', 'LLK': 'AZ', 'ANC': 'US', 'IAD': 'US', 'BNE': 'AU', 'BCN': 'ES', 'BGW': 'IQ', 'ASU': 'PY', 'AAE': 'DZ', 'ATL': 'US', 'BEG': 'RS', 'GYD': 'AZ', 'BLR': 'IN', 'TNR': 'MG', 'CBR': 'AU', 'BEL': 'BR', 'TXL': 'DE', 'BKK': 'TH', 'CPT': 'ZA', 'CNF': 'BR', 'BSR': 'IQ', 'CHC': 'NZ', 'AUS': 'US', 'BEY': 'LB', 'BWN': 'BN', 'GUM': 'GU', 'BGR': 'US', 'BOD': 'FR', 'BOS': 'US', 'BOG': 'CO', 'DKR': 'SN', 'DMM': 'SA', 'BTS': 'SK', 'MEL': 'AU', 'DOH': 'QA', 'BRU': 'BE', 'DAR': 'TZ', 'BSB': 'BR', 'EZE': 'AR', 'OTP': 'RO', 'DXB': 'AE', 'JIB': 'DJ', 'YYC': 'CA', 'CEB': 'PH', 'NOU': 'NC', 'PER': 'AU', 'BUD': 'HU', 'DUR': 'ZA', 'CLT': 'US', 'CFC': 'BR', 'EBL': 'IQ', 'IXC': 'IN', 'ORD': 'US', 'SYD': 'AU', 'KIV': 'MD', 'VCP': 'BR', 'CGD': 'CN', 'HFA': 'IL', 'GBE': 'BW', 'CPH': 'DK', 'MAA': 'IN', 'HRE': 'ZW', 'JED': 'SA', 'PPT': 'PF', 'CLE': 'US', 'JNB': 'ZA', 'KWI': 'KW', 'DUB': 'IE', 'CMH': 'US', 'COR': 'AR', 'SUV': 'FJ', 'DFW': 'US', 'DUS': 'DE', 'BAH': 'BH', 'KGL': 'RW', 'CGP': 'BD', 'HBA': 'AU', 'FRA': 'DE', 'MCT': 'OM', 'DEN': 'US', 'CMB': 'LK', 'LOS': 'NG', 'CWB': 'BR', 'WLG': 'NZ', 'LAD': 'AO', 'DTW': 'US', 'GVA': 'CH', 'DAC': 'BD', 'FLN': 'BR', 'NJF': 'IQ', 'FOR': 'BR', 'GOT': 'SE', 'MPM': 'MZ', 'FUO': 'CN', 'XNH': 'IQ', 'RDU': 'US', 'MBA': 'KE', 'HAM': 'DE', 'ZDM': 'PS', 'GEO': 'GY', 'FUK': 'JP', 'GDL': 'MX', 'HEL': 'FI', 'RUH': 'SA', 'NBO': 'KE', 'GYN': 'BR', 'FOC': 'CN', 'YHZ': 'CA', 'CAN': 'CN', 'IST': 'TR', 'GUA': 'GT', 'HNL': 'US', 'ISU': 'IQ', 'ORN': 'DZ', 'TLV': 'IL', 'IAH': 'US', 'GYE': 'EC', 'HAK': 'CN', 'OUA': 'BF', 'ADB': 'TR', 'KBP': 'UA', 'MRU': 'MU', 'IND': 'US', 'HAN': 'VN', 'LIS': 'PT', 'JAX': 'US', 'SJW': 'CN', 'JOI': 'BR', 'LHR': 'GB', 'MCI': 'US', 'SGN': 'VN', 'TUN': 'TN', 'JDO': 'BR', 'HKG': 'HK', 'LIM': 'PE', 'LUX': 'LU', 'KIN': 'JM', 'FIH': 'CD', 'LAS': 'US', 'HYD': 'IN', 'MAO': 'BR', 'LYS': 'FR', 'CAI': 'EG', 'LAX': 'US', 'MAD': 'ES', 'MDE': 'CO', 'ISB': 'PK', 'WDH': 'NA', 'MAN': 'GB', 'MEM': 'US', 'CGK': 'ID', 'NQN': 'AR', 'ASK': 'CI', 'MRS': 'FR', 'PTY': 'PA', 'MEX': 'MX', 'ABJ': 'CI', 'MIA': 'US', 'MXP': 'IT', 'TNA': 'CN', 'PBM': 'SR', 'EBB': 'UG', 'MSP': 'US', 'POA': 'BR', 'MSQ': 'BY', 'YUL': 'CA', 'DME': 'RU', 'JHB': 'MY', 'RUN': 'RE', 'UIO': 'EC', 'MUC': 'DE', 'KNU': 'IN', 'BNA': 'US', 'EWR': 'US', 'LCA': 'CY', 'KHH': 'TW', 'REC': 'BR', 'OSL': 'NO', 'ORF': 'US', 'KHI': 'PK', 'RAO': 'BR', 'GIG': 'BR', 'KTM': 'NP', 'PMO': 'IT', 'OKC': 'US', 'CDG': 'FR', 'OMA': 'US', 'PRG': 'CZ', 'CCU': 'IN', 'SJO': 'CR', 'SCL': 'CL', 'KEF': 'IS', 'PHL': 'US', 'LUN': 'ZM', 'KUL': 'MY', 'PHX': 'US', 'RIX': 'LV', 'SDQ': 'DO', 'ADD': 'ET', 'FCO': 'IT', 'PIT': 'US', 'SJP': 'BR', 'PDX': 'US', 'LED': 'RU', 'PKX': 'CN', 'SJK': 'BR', 'CZL': 'DZ', 'GRU': 'BR', 'QRO': 'MX', 'MLA': 'MT', 'DLA': 'CM', 'RIC': 'US', 'SOD': 'BR', 'SKP': 'MK', 'LLW': 'MW', 'SOF': 'BG', 'MFM': 'MO', 'SMF': 'US', 'ARN': 'SE', 'SLC': 'US', 'MLE': 'MV', 'TGU': 'HN', 'NVT': 'BR', 'STR': 'DE', 'SAT': 'US', 'MNL': 'PH', 'SAN': 'US', 'TLL': 'EE', 'UDI': 'BR', 'BOM': 'IN', 'TBS': 'GE', 'SFO': 'US', 'VIX': 'BR', 'SJC': 'US', 'SKG': 'GR', 'NAG': 'IN', 'YXE': 'CA', 'OKA': 'JP', 'TIA': 'AL', 'CAW': 'BR', 'SEA': 'US', 'VIE': 'AT', 'DEL': 'IN', 'XAP': 'BR', 'KIX': 'JP', 'VNO': 'LT', 'FSD': 'US', 'BGI': 'BB', 'WAW': 'PL', 'STL': 'US', 'PAT': 'IN', 'GND': 'GD', 'PNH': 'KH', 'TLH': 'US', 'STI': 'DO', 'WRO': 'PL', 'ZAG': 'HR', 'TAO': 'CN', 'TPA': 'US', 'LPB': 'BO', 'YYZ': 'CA', 'ICN': 'KR', 'ZRH': 'CH', 'YVR': 'CA', 'SHA': 'CN', 'SJU': 'PR', 'SIN': 'SG', 'YWG': 'CA', 'BAQ': 'CO', 'URT': 'TH', 'PMW': 'BR', 'CVG': 'US', 'TPE': 'TW', 'ARU': 'BR', 'MTY': 'MX', 'POS': 'TT', 'SSA': 'BR', 'NRT': 'JP', 'ULN': 'MN', 'VTE': 'LA', 'KHN': 'CN', 'EVN': 'AM', 'JOG': 'ID', 'CGY': 'PH', 'LJU': 'SI', 'PRN': 'XK', 'COK': 'IN', 'CGB': 'BR', 'DPS': 'ID', 'CNN': 'IN', 'CLO': 'CO', 'SAP': 'HN'})
