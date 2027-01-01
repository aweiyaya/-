# -*- coding: utf-8 -*-
"""
build_epg.py —— 生成「河北全能源」专用合并 XMLTV：epg/epg_v1.xml

背景：
  112114（taksssss 镜像）卫视/央视2~17 都对，但库里没有 CCTV1；51zmt 的 CCTV1 是对的。
  酷9 只认 display-name 精确匹配，而 112114 里央视叫 "CCTV2"，我们的 m3u 叫 "CCTV-2 财经"。
做法：
  以 m3u 里的 61 个直播频道名为唯一标准（channel id = display-name = m3u 频道名），
  · 卫视/河北本地/央视2~17/5+ 取 112114；
  · "CCTV-1 综合" 取 51zmt 的 CCTV1；
  · 同一频道重复节目按 (start, stop, title) 去重。
运行：GitHub Actions 定时（每 3 小时）。本地跑：python scripts/build_epg.py
坑：
  · 112114 的 programme 有重复条目（同 start/stop/title 出现两次），必须去重，否则酷9里一档节目显示两遍；
  · 取源要带超时/重试，jsDelivr 偶发慢时换 raw.githubusercontent；
  · channel id 里有空格与 + 号（"CCTV-5+ 体育赛事"），写 XML 属性时要做转义。
"""
import os, re, sys, time, urllib.request, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
M3U = os.path.join(ROOT, 'hebei_all_v3.5.m3u')
OUT = os.path.join(ROOT, 'epg', 'epg_v1.xml')

UA = 'Mozilla/5.0 (epg-builder)'

# 112114 的频道名 → 我们 m3u 的频道名（卫视等名字相同的不列）
MAP_112114 = {
    'CCTV2': 'CCTV-2 财经', 'CCTV3': 'CCTV-3 综艺', 'CCTV4': 'CCTV-4 中文国际',
    'CCTV5': 'CCTV-5 体育', 'CCTV5+': 'CCTV-5+ 体育赛事', 'CCTV6': 'CCTV-6 电影',
    'CCTV7': 'CCTV-7 国防军事', 'CCTV8': 'CCTV-8 电视剧', 'CCTV9': 'CCTV-9 纪录',
    'CCTV10': 'CCTV-10 科教', 'CCTV11': 'CCTV-11 戏曲', 'CCTV12': 'CCTV-12 社会与法',
    'CCTV13': 'CCTV-13 新闻', 'CCTV14': 'CCTV-14 少儿', 'CCTV15': 'CCTV-15 音乐',
    'CCTV16': 'CCTV-16 奥林匹克', 'CCTV17': 'CCTV-17 农业农村',
}
# 51zmt 的补充：display-name 'CCTV1' → 我们名字
MAP_51ZMT = {'CCTV1': 'CCTV-1 综合'}


def fetch(url, timeout=90, tries=3):
    """带重试的下载，返回 bytes；失败返回 None"""
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                b = r.read()
            if b and len(b) > 1000:
                return b
        except Exception as e:
            print('fetch fail', url, e, flush=True)
        time.sleep(3)
    return None


def load_source(name, urls):
    """按候选地址顺序取源，返回解码后的 xml 文本"""
    for u in urls:
        b = fetch(u)
        if b:
            if b[:2] == b'\x1f\x8b':
                import gzip
                b = gzip.decompress(b)
            return b.decode('utf-8', 'ignore')
    raise SystemExit(f'源 {name} 全部地址都取不到')


def our_channels():
    """从 m3u 里拿出 61 个直播频道名（按出现顺序，去重）"""
    out = []
    for l in open(M3U, encoding='utf-8-sig'):
        if l.startswith('#EXTINF') and '仅直播' in l:
            n = l.rsplit(',', 1)[-1].strip()
            if n not in out:
                out.append(n)
    return out


def parse_channels(t):
    """display-name → (id)。112114 里 id 与 display-name 往往相同；51zmt 里 id 是数字。"""
    m = {}
    for x in re.finditer(r'<channel\b[^>]*id="([^"]+)"[^>]*>(.*?)</channel>', t, re.S):
        d = re.search(r'<display-name[^>]*>(.*?)</display-name>', x.group(2), re.S)
        if d:
            m.setdefault(d.group(1).strip(), x.group(1))
    return m


def programmes_of(t):
    """{channel_id: [(sort_key, programme_xml), ...]}（原样保留 programme 块，稍后再改 channel 属性）"""
    out = {}
    for x in re.finditer(r'<programme\b([^>]*)>(.*?)</programme>', t, re.S):
        attr = x.group(1)
        c = re.search(r'channel="([^"]+)"', attr)
        s = re.search(r'start="(\d+)', attr)
        if not c or not s:
            continue
        out.setdefault(c.group(1), []).append((s.group(1), x.group(0)))
    return out


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def main():
    ours = our_channels()
    ours_set = set(ours)
    print('m3u 直播频道数', len(ours), flush=True)

    t112 = load_source('112114', [
        'https://gcore.jsdelivr.net/gh/taksssss/tv@main/epg/112114.xml',
        'https://raw.githubusercontent.com/taksssss/tv/main/epg/112114.xml',
    ])
    t51 = load_source('51zmt', [
        'https://raw.githubusercontent.com/taksssss/tv/main/epg/51zmt.xml',
        'https://gcore.jsdelivr.net/gh/taksssss/tv@main/epg/51zmt.xml',
    ])

    ch112 = parse_channels(t112); pg112 = programmes_of(t112)
    ch51 = parse_channels(t51); pg51 = programmes_of(t51)

    # 我们频道 → (源文本里的 channel_id, programme 列表)
    picked = {}
    # 1) 112114：同名 或 映射（央视）
    rev = {v: k for k, v in MAP_112114.items()}
    for name in ours:
        src_name = rev.get(name, name)
        cid = ch112.get(src_name)
        if cid and pg112.get(cid):
            picked[name] = pg112[cid]
    # 2) 51zmt 补 CCTV1
    for nm51, ourname in MAP_51ZMT.items():
        if ourname in picked:
            continue
        cid = ch51.get(nm51)
        if cid and pg51.get(cid):
            picked[ourname] = pg51[cid]

    # 组装：去重 + 排序 + 改 channel id 为我们的频道名
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<tv generator-info-name="aweiyaya merged epg (112114 + 51zmt)" generator-info-url="https://github.com/aweiyaya/-">']
    for name in ours:
        if name not in picked:
            continue
        lines.append(f'  <channel id="{esc(name)}"><display-name lang="zh">{esc(name)}</display-name></channel>')
    total = 0
    for name in ours:
        if name not in picked:
            continue
        seen = set(); items = []
        for skey, blk in picked[name]:
            blk2 = re.sub(r'channel="[^"]+"', 'channel="' + esc(name) + '"', blk, count=1)
            # 标题去重键
            tm = re.search(r'<title[^>]*>(.*?)</title>', blk2, re.S)
            key = (skey, tm.group(1).strip() if tm else '')
            if key in seen:
                continue
            seen.add(key); items.append((skey, blk2))
        items.sort(key=lambda x: x[0])
        for _, blk in items:
            lines.append('  ' + blk.strip())
            total += 1
    lines.append('</tv>')

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8', newline='\n') as fp:
        fp.write('\n'.join(lines) + '\n')

    miss = [n for n in ours if n not in picked]
    print(f'写出 {OUT}: 覆盖频道 {len(picked)}/{len(ours)}，节目 {total} 条', flush=True)
    print('无节目单频道:', '、'.join(miss) if miss else '无', flush=True)


if __name__ == '__main__':
    main()
