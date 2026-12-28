"""Provider-specific AI and streaming availability checks.

Detection strategy, country lists and endpoint choices are adapted from
yt1988/unlock-check (MIT, commit 4a68ad18966e17261a8b3c6de088880576f5155c).
The broader status semantics were informed by oneclickvirt/UnlockTests
(Apache-2.0, commit 34130f71192f8afe549ee1e1a9d07d29540c7fbb); no Go code
or external binary from that project is included. See THIRD_PARTY.md.
"""
import json, time
import re
import socket
import ssl
from urllib.parse import urlsplit

from tasks import guard


AI_SERVICES = ('ChatGPT', 'Claude', 'Gemini', 'Copilot', 'Grok')
VIDEO_SERVICES = ('Netflix', 'Disney+', 'YouTube', 'TikTok', 'Spotify')
OTHER_SERVICES = ('Google',)
SERVICE_ORDER = OTHER_SERVICES + AI_SERVICES + VIDEO_SERVICES

# Service-published availability lists. These are factual inputs rather than
# copied detection code; update them when the providers change their policies.
OPENAI = frozenset("""AL DZ AF AX AD AO AG AR AM AW AU AT AZ BS BH BD BB BE BZ BM BJ BT BO BA BW BR BN BG BF BI CV KH CM CA KY CF TD CL CO KM CG CD CR CI HR CY CZ DK DJ DM DO EC EG SV GQ ER EE SZ ET FO FJ FI FR GF PF TF GA GM GE DE GH GR GD GL GT GP GN GW GY HT VA HN HU IS IN ID IQ IE IL IT JM JO JP JO KZ KE KI KW KG LA LV LB LS LR LY LI LT LU MG MW MY MV ML MT MH MQ MR MU YT MX FM MD MC MN ME MA MZ MM NA NR NP NL NC NZ NI NE NG MK NO OM PK PW PS PA PG PY PE PH PL PT QA RE RO RW BL SH KN LC MF PM VC WS SM ST SA SN RS SC SL SG SK SI SB SO ZA KR SS ES LK SR SE CH SD SJ TW TJ TZ TH TL TG TO TT TN TR TM TV UG UA AE GB US UY UZ VU VN WF YE ZM ZW""".split())
ANTHROPIC = frozenset("""AL DZ AD AO AG AR AM AU AT AZ BS BH BD BB BE BZ BJ BT BO BA BW BR BN BG BF BI CV KH CM CA CF TD CL CO KM CG CD CR CI HR CY CZ DK DJ DM DO EC EG SV GQ ER EE SZ ET FJ FI FR GA GM GE GH GR GD GL GT HN HU IS IN ID IQ IE IL IT JM JO JP JO KZ KE KI KW KG LA LV LB LS LR LY LI LT LU MG MW MY MV ML MT MH MR MU MX FM MD MC MN ME MA MZ NA NR NP NL NZ NI NE NG MK NO OM PK PW PS PA PG PY PE PH PL PT QA RO RW KN LC VC WS SM ST SA SN RS SC SL SG SK SI SO SB ZA KR SS ES LK SD SR SE CH TW TJ TZ TH TL TG TO TT TN TR TM TV UG UA AE GB US UY UZ VU VE VN ZW""".split())
GEMINI = frozenset("""AX AL DZ AS AD AO AI AQ AG AR AM AW AU AT AZ BH BD BB BE BZ BJ BM BT BO BA BW BR IO VG BN BG BF BI CV KH CM CA BQ KY CF TD CL CX CC CO KM CK CR CI HR CW CZ CD DK DJ DM DO EC EG SV GQ ER EE SZ ET FK FO FJ FI FR GF PF TF GA GE DE GH GI GR GL GD GP GU GT GG GN GW GY HT HM HN HK HU IS IN ID IQ IE IM IL IT JM JP JE JO KZ KE KI XK KW KG LA LV LB LS LR LY LI LT LU MO MG MW MY MV ML MT MH MQ MR MU YT MX FM MD MC MN ME MS MA MZ MM NA NR NP NL NC NZ NI NE NG NU NF MK MP NO OM PK PW PS PA PG PY PE PH PN PL PT PR QA CY CG RE RO RW BL SH KN LC MF PM VC WS SM ST SA SN RS SC SL SG SX SK SI SB SO ZA GS KR SS ES LK SD SR SJ SE CH TW TJ TZ TH BS GM TL TG TK TO TT TN TR TM TC TV VI UG UA AE GB US UM UY UZ VU VA VE VN WF EH YE ZM ZW""".split())

NETFLIX_NO = frozenset('CN KP RU SY'.split())
TIKTOK_NO = frozenset('IN AF CN KP IR'.split())
GOOGLE_NO = frozenset('CN KP IR'.split())
GONE_RU = frozenset('CN RU BY CU IR KP SY'.split())
COPILOT_NO = frozenset('CN RU BY CU IR KP SY'.split())
GROK_NO = frozenset('CN CU IR KP SY'.split())


def parse_trace(text):
    data = {}
    for line in str(text).splitlines():
        if '=' in line:
            key, value = line.split('=', 1)
            data[key.strip()] = value.strip()
    return data


def _cc(value):
    value = str(value or '').strip().upper()
    return value if re.fullmatch(r'[A-Z]{2}', value) else ''


def _listed(cc, allow=None, deny=None, only=None):
    if not cc:
        return None
    if only:
        return cc == only
    if allow is not None:
        return cc in allow
    if deny is not None:
        return cc not in deny
    return None


def _trace(fetch, url, allow=None, deny=None):
    status, _, body = fetch(url)
    data = parse_trace(body)
    cc = _cc(data.get('loc'))
    if not cc:
        return f'未确认 · HTTP {status}'
    verdict = _listed(cc, allow=allow, deny=deny)
    if verdict is True:
        return f'可用（推断）· {cc}'
    if verdict is False:
        return f'受限 · {cc}'
    return f'可达 · {cc}'


def _reach(fetch, url, exit_cc, allow=None, deny=None):
    status, _, _ = fetch(url)
    if not 200 <= status < 400:
        return f'失败 · HTTP {status}'
    cc = _cc(exit_cc)
    verdict = _listed(cc, allow=allow, deny=deny)
    if verdict is True:
        return f'可用（推断）· {cc}'
    if verdict is False:
        return f'受限 · {cc}'
    return '可达 · 地区未知'


def _google(fetch, follow, exit_cc):
    return _reach(fetch, 'https://www.google.com/generate_204', exit_cc, deny=GOOGLE_NO)


def _chatgpt(fetch, follow, exit_cc):
    code,_,body = fetch('https://api.openai.com/compliance/cookie_requirements')
    if 'unsupported_country' in body.lower():
        return '受限 · OpenAI 地区限制'
    try:
        data=json.loads(body)
    except ValueError:
        data=None
    if code==200 and isinstance(data,dict) and data and 'error' not in data and any('cookie' in k.lower() for k in data):
        return '可用 · OpenAI 地区接口正常'
    return f'未确认 · OpenAI HTTP {code}'


def _page(follow,url,exit_cc,allow=None,deny=None):
    code,_,body,_,final=follow(url,limit=4,max_body=100000)
    text=body.lower()
    if any(s in final.lower() for s in ('app-unavailable-in-region','unsupported-country','/unavailable')) or any(
            s in text for s in ('not available in your country','not available in your region','unsupported_country')):
        return '受限 · 服务返回地区限制'
    if code in (403,429) or 'cf-chl-' in text or '<title>just a moment' in text or '/sorry/' in final:
        return f'未确认 · 验证或限流 HTTP {code}'
    if code!=200 or not text.strip():
        return f'未确认 · HTTP {code}'
    if urlsplit(final).hostname != urlsplit(url).hostname:
        return '可达 · 跳转到其他站点'
    cc=_cc(exit_cc)
    if _listed(cc,allow,deny) is True:
        return f'可用（推断）· {cc} 页面正常'
    return '可达 · 页面正常，地区未确认'


def _claude(fetch, follow, exit_cc):
    return _page(follow,'https://claude.ai/',exit_cc,allow=ANTHROPIC)


def _gemini(fetch, follow, exit_cc):
    return _page(follow,'https://gemini.google.com/app',exit_cc,allow=GEMINI)


def _copilot(fetch, follow, exit_cc):
    return _page(follow,'https://copilot.microsoft.com/',exit_cc,deny=COPILOT_NO)


def _grok(fetch, follow, exit_cc):
    return _page(follow,'https://grok.com/',exit_cc,deny=GROK_NO)


def _netflix_region(body, final_url):
    head = str(body or '')[:300000]
    match = re.search(r'"requestCountry"\s*:\s*\{[^{}]{0,500}"id"\s*:\s*"([A-Z]{2})"', head, re.S)
    if not match:
        match = re.search(r'"id"\s*:\s*"([A-Z]{2})"', head)
    if match:
        return match.group(1).upper()
    path = urlsplit(str(final_url or '')).path
    match = re.match(r'^/([a-z]{2})(?:-|/|$)', path)
    return match.group(1).upper() if match else ''


def _netflix_title(follow, url):
    status, _, body, _, final_url = follow(url, limit=5, max_body=300000)
    lower = str(body or '')[:50000].lower()
    unavailable = status in (403, 404) or 'nsez-403' in lower or '<title>not available</title>' in lower
    if len(lower) < 2000 and ('not available' in lower or 'unavailable' in lower):
        unavailable = True
    if not unavailable and ('/title/' not in urlsplit(final_url).path or 'netflix' not in lower or 'just a moment' in lower):
        return 0,False,''
    return status, unavailable, _netflix_region(body, final_url)


def _netflix(fetch, follow, exit_cc):
    status1, unavailable1, region1 = _netflix_title(follow, 'https://www.netflix.com/title/81280792')
    status2, unavailable2, region2 = _netflix_title(follow, 'https://www.netflix.com/title/70143836')
    region = region1 or region2 or _cc(exit_cc) or '地区未知'
    if unavailable1 and unavailable2:
        return f'不可用 · {region}'
    if not unavailable1 and not unavailable2 and 200 <= status1 < 400 and 200 <= status2 < 400:
        return f'可用 · {region} 两个片页可访问'
    if not unavailable1 and 200 <= status1 < 400:
        return f'仅原创 · {region}'
    return f'未确认 · HTTP {status1}/{status2}'


def _disney(fetch, follow, exit_cc):
    status, _, body, _, final_url = follow('https://www.disneyplus.com/', limit=5, max_body=100000)
    final_lower = str(final_url or '').lower()
    head = str(body or '')[:12000].lower()
    if '/unavailable' in final_lower or re.search(r'<title>[^<]*(unavailable|not available)', head):
        return '不可用 · 地区限制'
    if 200 <= status < 400:
        return '可达 · Disney+ 页面正常'
    if status in (403, 451):
        return f'受限 · HTTP {status}'
    return f'未确认 · HTTP {status}'


def _youtube(fetch, follow, exit_cc):
    return _page(follow, 'https://www.youtube.com/premium', exit_cc, deny=frozenset('CN KP IR TM'.split()))


def _tiktok(fetch, follow, exit_cc):
    return _page(follow, 'https://www.tiktok.com/', exit_cc, deny=TIKTOK_NO)


def _spotify(fetch, follow, exit_cc):
    return _page(follow, 'https://open.spotify.com/', exit_cc, deny=GONE_RU)


CHECKERS = {
    'Google': _google,
    'ChatGPT': _chatgpt,
    'Claude': _claude,
    'Gemini': _gemini,
    'Copilot': _copilot,
    'Grok': _grok,
    'Netflix': _netflix,
    'Disney+': _disney,
    'YouTube': _youtube,
    'TikTok': _tiktok,
    'Spotify': _spotify,
}


def failure_label(exc):
    text = str(exc or '').lower()
    if isinstance(exc, (TimeoutError, socket.timeout)) or 'timed out' in text or 'timeout' in text:
        return '失败 · 超时'
    if isinstance(exc, ssl.SSLError) or 'certificate' in text or 'ssl' in text or 'tls' in text:
        return '失败 · TLS'
    if isinstance(exc, ValueError) or 'json' in text or 'decode' in text:
        return '失败 · 解析'
    if isinstance(exc, (ConnectionError, OSError)) or any(word in text for word in ('refused', 'reset', 'eof', 'unreachable')):
        return '失败 · 连接'
    return '失败 · 网络'


def check_services(fetch, follow, exit_cc, selected, stop):
    selected = set(selected or ())
    values = {}
    for name in SERVICE_ORDER:
        if name not in selected or stop.is_set():
            values[name] = '未测'
            continue
        guard(stop)
        start=time.monotonic()
        try:
            values[name] = CHECKERS[name](fetch, follow, exit_cc)
        except InterruptedError:
            values[name] = '未测'
        except Exception as exc:
            values[name] = failure_label(exc)
        if values[name]!='未测':
            values[name]+=f' · {round((time.monotonic()-start)*1000)} ms'
    return [values[name] for name in SERVICE_ORDER]


def summarize(statuses, selected):
    selected = set(selected or ())
    if not selected:
        return '仅出口查询'
    ok = partial = bad = unknown = tested = 0
    for name, status in zip(SERVICE_ORDER, statuses):
        if name not in selected or status == '未测':
            continue
        tested += 1
        if status.startswith('可用（推断）'):partial+=1
        elif status.startswith('可用'):
            ok += 1
        elif status.startswith(('仅原创', '仅部分')):
            partial += 1
        elif status.startswith(('不可用', '受限', '失败')):
            bad += 1
        else:
            unknown += 1
    if not tested:
        return '未检测'
    return f'可用 {ok} · 部分 {partial} · 不可用 {bad} · 未确认 {unknown}'


def status_points(status):
    status=str(status or '未测')
    if status=='未测':return None
    if status.startswith('可用（推断）'):return 80
    if status.startswith('可用'):return 100
    if status.startswith(('仅原创','仅部分')):return 60
    if status.startswith('可达'):return 50
    if status.startswith('未确认'):return 35
    if status.startswith(('受限','不可用','失败')):return 0
    return 0


def status_reason(status):
    status=str(status or '未测')
    if status.startswith('可用（推断）'):return '页面或连通性实测，结合地区推断'
    if status.startswith('可用'):return '地区接口或片页响应，未验证登录或播放'
    if status.startswith('仅原创'):return 'Netflix 自制内容可用，完整地区目录受限'
    if status.startswith('仅部分'):return '仅部分内容可用'
    if status.startswith('受限'):return '当前出口不在服务支持范围或被拒绝'
    if status.startswith('不可用'):return '服务拒绝当前出口'
    if status.startswith('可达'):return '目标可达，但地区与解锁状态未确认'
    if status.startswith('未确认'):return '缺少可判定的服务信号'
    if status.startswith('失败'):return '探测失败，可稍后复测'
    return '本次未执行'


def score_breakdown(statuses, selected):
    selected=set(selected or ())
    by_name=dict(zip(SERVICE_ORDER,statuses))
    items=[]
    for name in AI_SERVICES+VIDEO_SERVICES:
        if name not in selected:continue
        status=by_name.get(name,'未测')
        points=status_points(status)
        if points is None:continue
        items.append(dict(name=name,category='AI' if name in AI_SERVICES else '影音',status=status,
                          points=points,reason=status_reason(status)))
    def average(category=None):
        chosen=[item['points'] for item in items if category is None or item['category']==category]
        return round(sum(chosen)/len(chosen)) if chosen else None
    score=average()
    if score is None:band='未评分'
    elif score>=85:band='优秀'
    elif score>=70:band='良好'
    elif score>=50:band='一般'
    elif score>0:band='较弱'
    else:band='不可用'
    expected=sum(1 for name in AI_SERVICES+VIDEO_SERVICES if name in selected)
    return dict(score=score,band=band,ai=average('AI'),video=average('影音'),items=items,
                measured=len(items),expected=expected)


def score_label(statuses, selected):
    result=score_breakdown(statuses,selected)
    return '—' if result['score'] is None else f'{result["score"]} 分 · {result["band"]}'


def detail(org, statuses, selected):
    selected = set(selected or ())
    lines = [f'出口组织：{org or "未知"}']
    by_name = dict(zip(SERVICE_ORDER, statuses))
    groups = (('AI 平台', AI_SERVICES), ('影音平台', VIDEO_SERVICES), ('其他', OTHER_SERVICES))
    found = False
    for title, names in groups:
        parts = [f'{name}：{by_name.get(name, "未测")}' for name in names if name in selected]
        if parts:
            found = True
            lines.append(title + '：' + ' ｜ '.join(parts))
    if not found:
        lines.append('当前为仅出口查询；选择 AI 服务、影音服务或全部服务可查看平台状态。')
    return '\n'.join(lines)
