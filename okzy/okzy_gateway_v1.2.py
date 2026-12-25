# -*- coding: utf-8 -*-
"""
OK影视 聚合网关 v1.2
--------------------------------
v1.2 改动：
  0) 站点从 18 家加到 23 家：新增 母鸡 / 电影天堂 / 影天5 / 九九 / 天天（2026-12-25 GitHub 深挖，ffmpeg 实解+片库重复度筛出）；
     统一分类补了短分类名别名（母鸡这类站分类叫「喜剧/陆剧/国综」而不是「喜剧片/国产剧/大陆综艺」）
  以下为 v1.1 相对 v1.0 的改动：
  1) 分类页不再按「每站一个分类」列 160 多个标签，改成统一的 31 个分类（动作片/喜剧片/国产剧/...），
     点开一个分类 = 18 家一起查、合并显示 —— 真正“一个站搜全部”
  2) 首页按更新时间倒序混排（原来按站顺序堆）
  3) 卡片角标（vod_remarks）加上站名，比如「非凡·更新至12集」，一眼知道这条来自哪家
  4) 搜索结果每个站保留前 20 条，按站优先级排（主用站在前）
用法：python okzy_gateway_v1.1.py   （监听 0.0.0.0:8686）
接口：http://<本机局域网IP>:8686/api.php/provide/vod
支持：?ac=list(首页)  ?t=u<分类号>&pg=  ?wd=<关键词>&pg=  ?ids=<id列表>
注意：源站挂了/超时只是少一部分结果，不会整页报错；分类里顶级「电影/电视剧」大区在源站多为空，
      所以统一分类直接用了源站有数据的子分类（动作片、国产剧、综艺…）。
"""
import json
import re
import sys
import time
import threading
import urllib.parse
import urllib.request
import ssl
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# ---------------- 配置区 ----------------
PORT = 8686
# 23 个实测可用的采集站（顺序=结果排序优先级，前 11 个是稳定主用；最后 5 个为 v1.2 新增）
SRC = [
    ('非凡', 'https://api.ffzyapi.com/api.php/provide/vod'),
    ('红牛', 'https://www.hongniuzy3.com/api.php/provide/vod'),
    ('360', 'https://360zy.com/api.php/provide/vod'),
    ('金鹰', 'https://jyzyapi.com/api.php/provide/vod'),
    ('豪华', 'https://hhzyapi.com/api.php/provide/vod'),
    ('速播', 'https://subocj.com/api.php/provide/vod'),
    ('暴风', 'https://apibfzy.com/api.php/provide/vod'),
    ('虎牙', 'https://www.huyaapi.com/api.php/provide/vod'),
    ('量子', 'https://lzzyapi.com/api.php/provide/vod'),
    ('百度', 'https://api.apibdzy.com/api.php/provide/vod'),
    ('西瓜', 'https://xiguazy.tv/api.php/provide/vod'),
    ('优质', 'https://api.yyzy-tv.vip/inc/apijson.php'),
    ('360备', 'https://360zyzz.com/api.php/provide/vod'),
    ('极速', 'https://jszyapicj.com/api.php/provide/vod'),
    ('光速', 'https://api.guangsuapi.com/api.php/provide/vod'),
    ('巨量', 'https://api.juliang.live/api/provide/vod'),
    ('淘片', 'https://taopianapi.com/cjapi/mc/vod/json.html'),
    ('U酷', 'https://api.ukuapi88.com/api.php/provide/vod'),
    ('母鸡', 'https://mujiziyuan.com/api.php/provide/vod'),
    ('电影天堂', 'https://api.dyttcj.com/api.php/provide/vod'),
    ('影天5', 'http://dyttzy5.tv/api.php/provide/vod'),
    ('九九', 'http://caiji.jjzyapi.com/api.php/provide/vod'),
    ('天天', 'http://www.zitv.cc/api.php/provide/vod'),
]
# 统一分类（展示名, 源站里可能叫的别名列表）；源站没有这个分类的就不参与这一档
UNI_TABS = [
    ('动作片', ['动作片', '动作']),
    ('喜剧片', ['喜剧片', '喜剧']),
    ('爱情片', ['爱情片', '爱情']),
    ('科幻片', ['科幻片', '科幻']),
    ('恐怖片', ['恐怖片', '恐怖']),
    ('剧情片', ['剧情片', '剧情']),
    ('战争片', ['战争片', '战争']),
    ('纪录片', ['纪录片', '记录片']),
    ('犯罪片', ['犯罪片', '犯罪']),
    ('悬疑片', ['悬疑片', '悬疑']),
    ('奇幻片', ['奇幻片']),
    ('惊悚片', ['惊悚片', '惊悚']),
    ('冒险片', ['冒险片']),
    ('灾难片', ['灾难片', '灾难']),
    ('历史片', ['历史片']),
    ('动画片', ['动画片', '动漫电影', '动画电影', '动画']),
    ('国产剧', ['国产剧', '内地剧', '大陆剧', '陆剧']),
    ('香港剧', ['香港剧', '港剧', '港台剧']),
    ('台湾剧', ['台湾剧', '台剧']),
    ('韩剧', ['韩剧', '韩国剧']),
    ('日剧', ['日剧', '日本剧']),
    ('欧美剧', ['欧美剧', '美国剧', '海外剧', '美剧']),
    ('泰国剧', ['泰国剧', '泰剧', '马泰剧']),
    ('大陆综艺', ['大陆综艺', '国综']),
    ('港台综艺', ['港台综艺', '港综', '台综']),
    ('日韩综艺', ['日韩综艺', '韩综', '日综']),
    ('欧美综艺', ['欧美综艺', '美综']),
    ('国产动漫', ['国产动漫', '中国动漫', '国创']),
    ('日本动漫', ['日本动漫', '日韩动漫', '日漫']),
    ('欧美动漫', ['欧美动漫', '海外动漫', '美漫']),
    ('短剧', ['短剧', '短剧大全', '爽文短剧']),
]
UA = 'Mozilla/5.0 (Linux; Android 9; TV) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/110.0 Mobile Safari/537.36'
MAX_HOME_PER_SRC = 6     # 首页每家最多出几条最新影片（合计 ~100 条，混排后再截断）
MAX_HOME_TOTAL = 60      # 首页最终最多给多少条
POOL = ThreadPoolExecutor(max_workers=24)

# 标题/分类里出现这些词就不往外吐（源站有伦理/擦边/体育等区，分类白名单已挡一层，这里是双保险）
BAD = ['伦理', '三级', '写真', '福利', '午夜', '激情', '私密', '成人', '情色', '无码', '有码',
       '女优', '禁片', '里番', '肉番', '裸', '艳', '淫', '嫖', '援交', '约炮', '偷拍', '走光',
       '限制级', '重口', '擦边', '两性', '情欲', '调教', '桃色', '床戏', '脱衣', '黑料', '吃瓜']
SAFE = ['三级警戒', '连升三级', '伦理学', '渡厄守则', '伦理教养']  # 正常片名里碰巧带敏感词的豁免

_ssl = ssl.create_default_context()
_ssl.check_hostname = False
_ssl.verify_mode = ssl.CERT_NONE


def risky(s):
    """判断一个片名/分类名是否属于要屏蔽的内容（带正常片名豁免）"""
    if not s:
        return False
    t = str(s)
    if any(k in t for k in SAFE):
        return False
    return any(k in t for k in BAD)


def fetch_json(url, timeout=4.0):
    """GET 一个 maccms JSON 接口；超时/非 JSON 一律返回 None，不抛异常（容错解析，去 BOM/脏字符）"""
    try:
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/json, text/plain, */*'})
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl) as r:
            if r.status >= 400:
                return None
            txt = r.read().decode('utf-8', 'ignore').lstrip('\ufeff').strip()
        s, e = txt.find('{'), txt.rfind('}')
        if s < 0 or e < 0:
            return None
        return json.loads(txt[s:e + 1])
    except Exception:
        return None


def call(idx, params, timeout=4.0):
    """按 (站序号, 参数字典) 调对应采集站，自动拼 query"""
    name, api = SRC[idx]
    sep = '&' if '?' in api else '?'
    q = urllib.parse.urlencode({k: v for k, v in params.items() if v not in (None, '')})
    return fetch_json(f'{api}{sep}{q}', timeout)


def fix(v, idx):
    """把源站的 vod 对象裁成 OK影视 要的字段；敏感内容丢弃；id 加 n<站号>- 前缀；角标加站名"""
    if not isinstance(v, dict):
        return None
    name = v.get('vod_name') or v.get('name') or ''
    if not name or risky(name):
        return None
    rem = str(v.get('vod_remarks') or '')
    tag = SRC[idx][0]
    o = {
        'vod_id': f'n{idx}-{v.get("vod_id", v.get("id", ""))}',
        'vod_name': name,
        'vod_pic': v.get('vod_pic') or '',
        'vod_remarks': (tag + '·' + rem) if rem else tag,
        'vod_year': str(v.get('vod_year') or ''),
        'vod_area': v.get('vod_area') or '',
        'vod_lang': v.get('vod_lang') or '',
        'vod_actor': str(v.get('vod_actor') or '')[:120],
        'vod_director': str(v.get('vod_director') or '')[:60],
        'vod_content': str(v.get('vod_content') or v.get('vod_blurb') or '')[:320],
        'vod_score': str(v.get('vod_score') or ''),
        'type_id': str(v.get('type_id', '')),
        'type_name': v.get('type_name') or '',
        'vod_time': v.get('vod_time') or '',
    }
    if v.get('vod_play_url'):
        o['vod_play_url'] = v['vod_play_url']
        # 线路名统一加「站名·」前缀，播放时一眼看出这条线路是哪家的
        froms = [f for f in str(v.get('vod_play_from') or '').split('$$$') if f]
        o['vod_play_from'] = '$$$'.join(f'{tag}·{f}' for f in froms)
    return o


def pack(lst, cls=None):
    """拼 maccms 标准的列表返回体"""
    return {'code': 1, 'msg': '数据列表', 'page': 1, 'pagecount': 9999, 'limit': 20,
            'total': len(lst), 'list': lst, 'class': cls or []}


# 分类缓存（10 分钟）：{站点序号: {分类名: type_id}}，顺便存一份各站首页最新
_cat = {'t': 0, 'map': None, 'latest': None}
_cat_lock = threading.Lock()


def get_cat_map():
    """拉 23 家的 ac=list 建「站→{分类名:type_id}」映射；10 分钟内复用缓存"""
    with _cat_lock:
        if _cat['map'] is not None and time.time() - _cat['t'] < 600:
            return _cat['map'], _cat['latest']
    futs = [POOL.submit(call, i, {'ac': 'list'}, 4.0) for i in range(len(SRC))]
    m, latest = {}, []
    for i, f in enumerate(futs):
        d = f.result()
        mp = {}
        if d:
            for c in d.get('class') or []:
                tn = str(c.get('type_name') or '').strip()
                if tn:
                    mp.setdefault(tn, str(c.get('type_id')))
            for v in (d.get('list') or [])[:MAX_HOME_PER_SRC]:
                o = fix(v, i)
                if o:
                    o['_i'] = i
                    latest.append(o)
        # 拿不到分类的站（本次超时）保留空 map，下次刷新再说
        m[i] = mp
    with _cat_lock:
        _cat.update({'t': time.time(), 'map': m, 'latest': latest})
    return m, latest


def parse_prefix(s):
    """解析 n<站号>-<原id> 前缀"""
    m = re.match(r'^n(\d+)-(.*)$', str(s or ''))
    if not m:
        return None, None
    return int(m.group(1)), m.group(2)


def do_home():
    """首页：统一分类表 + 各站最新影片按更新时间倒序混排"""
    cmap, latest = get_cat_map()
    classes = []
    for k, (disp, aliases) in enumerate(UNI_TABS):
        if any(a in cmap.get(i, {}) for i in range(len(SRC)) for a in aliases):
            classes.append({'type_id': f'u{k}', 'type_name': disp})
    latest = sorted(latest, key=lambda x: str(x.get('vod_time') or ''), reverse=True)[:MAX_HOME_TOTAL]
    for x in latest:
        x.pop('_i', None)
    return pack(latest, classes)


def do_browse(t, pg):
    """按统一分类翻页：23 家里有这个分类的一起查（ac=detail 才有内容），按站优先级合并"""
    m = re.match(r'^u(\d+)$', str(t or ''))
    if not m:
        return pack([])
    k = int(m.group(1))
    if k < 0 or k >= len(UNI_TABS):
        return pack([])
    aliases = UNI_TABS[k][1]
    cmap, _ = get_cat_map()
    jobs = []  # (站序号, 该站的 type_id)
    for i in range(len(SRC)):
        mp = cmap.get(i, {})
        for a in aliases:
            if a in mp:
                jobs.append((i, mp[a]))
                break
    futs = [(i, POOL.submit(call, i, {'ac': 'detail', 't': tid, 'pg': pg}, 5.0)) for i, tid in jobs]
    out = []
    for i, f in futs:
        d = f.result()
        for v in (d or {}).get('list') or []:
            o = fix(v, i)
            if o:
                out.append(o)
    res = pack(out)
    res['page'] = int(pg or 1)
    return res


def do_search(wd, pg):
    """搜索：23 家并发，每家最多取前 20 条；单家超时不影响整体"""
    futs = [POOL.submit(call, i, {'ac': 'list', 'wd': wd, 'pg': pg}, 4.5) for i in range(len(SRC))]
    out = []
    for i, f in enumerate(futs):
        d = f.result()
        for v in ((d or {}).get('list') or [])[:20]:
            o = fix(v, i)
            if o:
                out.append(o)
    res = pack(out)
    res['page'] = int(pg or 1)
    return res


def do_detail(ids):
    """详情：按站分组并发拉 ac=detail&ids=...（播放地址只有 detail 才有）"""
    groups = {}
    for x in str(ids).split(','):
        idx, vid = parse_prefix(x.strip())
        if idx is not None and idx < len(SRC) and vid:
            groups.setdefault(idx, []).append(vid)
    futs = {idx: POOL.submit(call, idx, {'ac': 'detail', 'ids': ','.join(vids)}, 6.0) for idx, vids in groups.items()}
    out = []
    for idx, f in futs.items():
        d = f.result()
        for v in (d or {}).get('list') or []:
            o = fix(v, idx)
            if o:
                out.append(o)
    res = pack(out)
    res['pagecount'] = 1
    return res


class Handler(BaseHTTPRequestHandler):
    """HTTP 入口：路径随意，只看 query 参数（兼容 /api.php/provide/vod?... 或 /?ac=detail...）"""
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *args):
        sys.stdout.write('[%s] %s\n' % (time.strftime('%H:%M:%S'), fmt % args))
        sys.stdout.flush()

    def _send(self, obj):
        body = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 'no-cache')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        g = lambda k, d='': (p.get(k) or [d])[0]
        wd, t, ids, pg = g('wd') or g('w') or '', g('t') or g('tid') or '', g('ids') or g('id') or '', g('pg') or g('page') or '1'
        try:
            if g('ping'):
                out = pack([], [])
                out['msg'] = 'pong'
            elif ids:
                out = do_detail(ids)
            elif wd:
                out = do_search(wd, pg)
            elif t:
                out = do_browse(t, pg)
            else:
                out = do_home()
        except Exception as e:  # 兜底：任何意外都返回空列表体，别让电视端干等
            out = pack([])
            out['msg'] = 'err:' + str(e)[:80]
        self._send(out)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    srv = ThreadingHTTPServer(('0.0.0.0', PORT), Handler)
    print(f'OK影视聚合网关 v1.2 已启动：http://0.0.0.0:{PORT}/api.php/provide/vod  共 {len(SRC)} 站 / {len(UNI_TABS)} 个统一分类', flush=True)
    srv.serve_forever()


if __name__ == '__main__':
    main()