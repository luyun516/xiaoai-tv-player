#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""voice_director_fn.py v16 — 飞牛本机常驻：语音片名 -> 通用语义解析(任意演员名/序数/残缺识别) -> 版本硬约束准入 -> 口语年份联网更正 -> 搜索词逐级降级兜底 -> detail层版本画像校验 -> 电视友好源搜索 -> 品类/版本分辨 -> 竖屏过滤 -> 解码适配选源(可解码优先) -> 电影单播/电视剧连播 -> VLC 可靠确认

v16 修复（2026-12-02 晚，用户"全面分析后要彻底解决、不再一二再而三改"）：
- 根因1 枚举法追不上自然语言：旧 ACTOR_HINTS 写死22人，名单外演员（如"济公游本昌版本"的游本昌）
  识别不出→带修饰词整串去搜→❌。改为百家姓+版本标记词的通用人名识别，任意演员名都能剥离。
- 根因2 改完不回归：新增 regression_parse.py（12条语音解析断言）+ regression_source.py（dry-run 选源断言），
  每次改动全量跑、全绿才算修复，不再靠猜。
- 根因3 版本软降权挡不住错版（"庆余年第一部"选成第二季）：点名序数/版本改为硬约束准入制，
  不符候选直接排除；搜索空再逐级降级兜底，保证既不选错也不搜不到。
- 残缺输入（"我想看八五年的"）：识别为缺片名，提示补全而非硬搜年份词。

v14 修复（2026-12-02 晚，用户提出"识别→更正版本→关联特征→抓源→核对源→选最好解码源推送"完整流程）：
- 事实：前5步 v13 已做，唯第6步旧逻辑只按分辨率宽度打分(4K+0.35)，未考虑本机电视解码能力。
- 实测：tcl_mt5879 32位 + OMX.google 软解、无硬件4K/H265；m3u8 无 CODECS 字段只有 RESOLUTION+BANDWIDTH；
  历史 4K 源多次"电视端未确认/重握手停止"。故"最高清≠最好解码源"。
- 改 quality_of 为解码适配评分：1080P+0.30 / 720P+0.25 / 2K-0.05 / 4K-0.15(高码率再-0.15)，
  4K/2K 仍为正候选可兜底，竖屏短视频-0.9丢弃。用户选定"可解码优先"策略。

v12 修复（2026-12-02 晚，用户要求"八六版西游记/封神榜/水浒传要正确完整播放，年份不准就联网查证更正"）：
- 口语年份：八六/九零/九八 -> 86/90/98（2位，采集站片名格式"西游记86版"）+ 1986/1990/1998（4位）。
- 联网校验：识别到口语年份后，先用内置经典剧权威库（已联网查证：西游记86版=1986准确、
  封神榜无86版经典=1990、水浒传无86版经典=1998）更正；库里没有则运行时搜狗联网查证年份词频。
- 更正后的年份直接生成修正搜索词（如"封神榜1990"、"西游记86"），双位/四位都搜，覆盖采集站命名习惯。

v11 修复（2026-12-02 晚，基于日志"选到短视频"）：
- 竖屏过滤：quality_of 实测 RESOLUTION 高>宽(如1080x1920)判为手机竖屏短视频，整组丢弃 + 强降权；
  修复 q_map 负值写入 bug（原初始0挡掉负分）。
- 合集降权：vod_remarks 含"合全集/短视频/切片"的条目候选打分 -0.5，BAD_VERSIONS 同步扩充。

v10 修复（2026-12-02 晚，基于日志识别错误）：
- 品类识别：语音明确说"电影/电影版"或"电视剧/剧集"时，提取品类意图并对候选硬筛，
  杜绝"我想看天若有情电影"被推成电视剧36集（旧版把品类词当垃圾删掉、只按集数反推）。
- 部/季归一化：语音"第一部/第二部"与候选片名"第一季/第二季"视为同义，
  杜绝"庆余年第一部"因命不中"第一季"而同分错选"第二季"。
- 口语年份：extract_hints 已将"一九九零/二零一七"等中文数字年份转阿拉伯数字，配合归一化打分。

v8 修复（2026-12-02 晚，基于实测日志）：
- 切换不及时：watch 主循环与播放解耦——搜索/预检/推送放后台线程，主循环持续 2s 轮询；
  用全局 gen 代次，新语音一到即 gen+1，旧任务在推送/确认阶段发现代次过期自动让位，不再阻塞新指令。
- 重启吞语音：last_ts 改为持久化到 ~/.voice_last_ts，重启后从文件恢复而非读传感器当前值；
  重启期间用户新说的话(ts 比文件新)会正常触发，不再被当历史跳过。
- 重复播放不重头：实测 VLC 按媒体 URI 记续播位，from_start/#fragment/RESUME_POSITION 均无效，
  唯一有效是改 URI —— 每次推送给 m3u8 URL 追加唯一 query(?_vt=毫秒_随机)，迫使 VLC 从头播。
  加 query 后 CDN 实测仍正常(state=3/position=0 从头)。
- 电视端误判：confirm 不再苛求前台 Activity——实测推送后 t=14s 已 state=3 但前台仍 TVActivity、
  t=18s 才切 VideoPlayerActivity；旧判据把正在播的判失败触发无谓换源。改为 state=3 即认为在播。

v4 新增（2026-12-02）：
- 多版本分辨：从语音提取版本词（年份/新版旧版/季部/语言/之XX衍生），
  用候选的 片名+别名(vod_sub)+年份(vod_year)+语言(vod_lang)+主演 综合打分，
  命中版本的优先；语音没带"之"时衍生片("之XX")降权，避免"西游记"播成"大圣归来"。
- 双路搜索：核心名（去版本词，防"第一版"搜不到）+ 完整名（带版本词，采集站片名常自带），合并候选。

v3 继承（2026-12-02）：
- 电影/电视剧分类：线路组集数=1 电影单播；>1 电视剧生成 m3u 播放列表推 VLC 原生连播。
- 播放中切换：检测新语音先 force-stop VLC 清队列再推新片。
- 电视剧确认宽松：state=3 且队列>0 即成功（单集失效 VLC 自动跳过）。

部署：systemd user service voice-director.service
"""
import json, urllib.request, urllib.parse, subprocess, os, re, difflib, time, sys, random, threading
from concurrent.futures import ThreadPoolExecutor, as_completed

# 环境相关配置：全部支持环境变量覆盖（默认值=作者环境，别人可零改代码部署）
HA = os.getenv("VD_HA_URL", "http://127.0.0.1:8123")  # HA 地址，部署时改成你的实际地址
SENSOR = os.getenv("VD_HA_SENSOR", "sensor.xiaomi_oh2p_1f58_conversation")
CRED = os.path.expanduser("~/.ha_admin.json")
ADB = os.path.expanduser("~/tvadbtask/platform-tools/adb")
TV = os.getenv("VD_TV_ADB", "192.168.1.xxx:5555")  # 电视 ADB 地址，改成你的电视 IP
VLC = "org.videolan.vlc"
VLC_START = "org.videolan.vlc/org.videolan.vlc.StartActivity"
POLL = 2
TRIGGERS = ("播放", "我要看", "我想看", "放一下", "来一部", "看电影", "看电视剧", "搜片", "换一部", "另一部")

# v15: 采集站从独立配置加载（由 voice_apis_update.py 定时探测更新），失效自动剔除。
# 配置缺失/损坏时回退到默认核心站，保证服务永远可用。
APIS_FILE = os.path.expanduser("~/.voice_apis.json")
DEFAULT_APIS = [
    ("360zy",   "https://360zy.com/api.php/provide/vod/at/json"),
    ("360zyzz", "https://360zyzz.com/api.php/provide/vod/at/json"),
    ("hongniu", "https://www.hongniuzy2.com/api.php/provide/vod/at/json"),
    ("maoyan",  "https://api.maoyanapi.top/api.php/provide/vod/at/json"),
    ("量子",    "https://lzizy1.com/api.php/provide/vod/at/json"),
    ("暴风",    "https://app.bfzyapi.com/api.php/provide/vod/at/json"),
]
def load_apis():
    try:
        d = json.load(open(APIS_FILE, encoding="utf-8"))
        apis = [(x["name"], x["api"]) for x in d["apis"] if x.get("ok", True)]
        return apis if len(apis) >= 3 else DEFAULT_APIS
    except Exception:
        return DEFAULT_APIS
APIS = load_apis()
UA = {"User-Agent": "Mozilla/5.0"}
M3U_DIR  = os.getenv("VD_M3U_DIR", "/path/to/your/m3u")
M3U_URL  = os.getenv("VD_M3U_URL", "http://YOUR_NAS_IP:1906/_voice_playlist.m3u")
M3U_FILE = os.path.join(M3U_DIR, "_voice_playlist.m3u")

# 版本词提取模式
VERSION_PATTERNS = [
    r"(?:19|20)\d{2}",                       # 1994, 2017, 2025
    r"\d{2,4}版",                             # 83版, 94版, 2017版
    r"第[一二三四五六七八九十百\d]+[版部季集]",  # 第一版, 第2部, 第一季
    r"新版|老版|旧版|经典版|剧场版|电影版|电视剧版|TV版|原版|重置版|重制版|特别版",
    r"粤语版?|普通话|国语|原声|配音|汉语",
    r"(?<=[\u4e00-\u9fa5])[二三四五六七八九十2-9]$",  # 口语化部数: 庆余年二/唐人街探案3
]
# 口语数字部数 -> 中文（用于命中候选片名里的"第二季/第二部"）
NUM2ZH = {"2": "二", "3": "三", "4": "四", "5": "五", "6": "六", "7": "七", "8": "八", "9": "九"}
BAD_VERSIONS = ("抢先版", "预告", "解说", "花絮", "幕后", "片段", "枪版", "TC版", "样片",
                "合全集", "短视频", "短剧", "切片", "卡点", "混剪", "速看")
# 品类意图词：用户点名电影/电视剧时硬筛候选，防止"天若有情电影"推成电视剧36集
CATEGORY_MOVIE = ("电影", "电影版", "影片", "片子", "剧场版")
CATEGORY_SERIES = ("电视剧", "电视版", "连续剧", "剧集")
# 中文数字 -> 阿拉伯（口语年份/部数归一化）
CN_DIGIT = {"零": "0", "〇": "0", "一": "1", "二": "2", "两": "2", "三": "3",
            "四": "4", "五": "5", "六": "6", "七": "7", "八": "8", "九": "9"}
# v15: 口语简称 -> 采集站正式片名别名（用户说"三国/水浒"，采集站片名多为"三国演义/水浒传"）
TITLE_ALIAS = {
    "三国": "三国演义", "水浒": "水浒传", "红楼": "红楼梦", "西游": "西游记",
    "封神": "封神榜", "射雕": "射雕英雄传", "神雕": "神雕侠侣",
}
# v16: 通用演员名识别——不再写死名单。百家姓覆盖单/复姓；任意"姓+1~2字"后接版本标记
# （版/版本/主演/演的/主演的/饰演）都识别为演员版本线索。名单外演员（游本昌等）同样生效。
SURNAMES = ("赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜"
            "戚谢邹喻柏水窦章云苏潘葛奚范彭郎鲁韦昌马苗凤花方俞任袁柳酆鲍史唐"
            "费廉岑薛雷贺倪汤滕殷罗毕郝邬安常乐于时傅皮卞齐康伍余元卜顾孟平黄"
            "和穆萧尹姚邵湛汪祁毛禹狄米贝明臧计伏成戴谈宋茅庞熊纪舒屈项祝董梁"
            "杜阮蓝闵席季麻强贾路娄危江童颜郭梅盛林刁钟徐邱骆高夏蔡田樊胡凌霍"
            "虞万支柯昝管卢莫经房裘缪干解应宗丁宣贲邓郁单杭洪包诸左石崔吉钮龚"
            "程嵇邢滑裴陆荣翁荀羊於惠甄曲家封芮羿储靳汲邴糜松井段富巫乌焦巴弓"
            "牧隗山谷车侯宓蓬全郗班仰秋仲伊宫宁仇栾暴甘钭厉戎祖武刘景詹束龙叶"
            "幸司韶郜黎蓟薄印宿白怀蒲邰从鄂索咸籍赖卓蔺屠蒙池乔阴鬱胥能苍双闻"
            "莘党翟谭贡劳逄姬申扶堵冉宰郦雍郤璩桑桂濮牛寿通边扈燕冀郏浦尚农温"
            "别庄晏柴瞿阎充慕连茹习宦艾鱼容向古易慎戈廖庾终暨居衡步都耿满弘匡"
            "国文寇广禄阙东欧殳沃利蔚越夔隆师巩厍聂晁勾敖融冷訾辛阚那简饶空曾"
            "毋沙乜养鞠须丰巢关蒯相查后荆红游竺权逯盖益桓公万俟司马上官欧阳夏侯"
            "诸葛东方尉迟公孙慕容司徒令狐徐离宇文长孙万俟")
# 版本标记词：跟在人名后，标识"这是某某演的版本"
ACTOR_MARK = r"(主演的|主演|演的|饰演|扮演|版电视剧|版电影|版本|版)"

def _looks_like_actor_name(seg):
    """判断一段 2~4 字中文是否像人名：以百家姓(或复姓)开头，后接1~3字。"""
    if not (2 <= len(seg) <= 4): return False
    if not all("\u4e00" <= c <= "\u9fa5" for c in seg): return False
    # 复姓优先(2字姓)，再单字姓
    for x in ("欧阳", "司马", "上官", "诸葛", "尉迟", "公孙", "慕容", "司徒", "令狐", "宇文", "长孙", "万俟", "夏侯", "东方", "徐离"):
        if seg.startswith(x) and len(seg) >= 3: return True
    return seg[0] in SURNAMES

def detect_actor(text):
    """v16通用：扫描全文，找出"人名+版本标记"片段，返回(人名, 起始, 结束)；无则 None。
    支持前缀式(陈建斌版三国)与嵌入/后缀式(我想看济公游本昌版本 / 三国演义陈建斌版本)。"""
    hits = []
    for m in re.finditer(ACTOR_MARK, text):
        tail = m.start()  # 人名紧邻标记词之前
        # 从 tail 往前试 3/2/4 字：中文人名绝大多数2-3字，4字仅复姓+双名兜底。
        # 先短后长可避免"济公游本昌版本"把"公游本昌"当人名（应取"游本昌"）。
        cands = []
        for L in (3, 2, 4):
            s = tail - L
            if s < 0: continue
            seg = text[s:tail]
            if _looks_like_actor_name(seg):
                cands.append((seg, s, m.end(), L))
        if cands:
            # 若更长候选只是"多带了一个也能当姓的字"（如公+游本昌），取更短那个
            hits.append(cands[0])
    if not hits: return None
    # 多标记词时取字最多的人名（信息最全）
    hits.sort(key=lambda h: (h[3], h[1]), reverse=True)
    return hits[0][0], hits[0][1], hits[0][2]

def strip_actor_version(text):
    """v16通用：剥掉任意"人名+版本标记"片段，返回(纯片名文本, 演员名或'')。
    彻底替代 v15 写死22人名单——名单外演员（游本昌等）同样识别并剥离。"""
    hit = detect_actor(text)
    if not hit:
        return text, ""
    actor, s, e = hit
    cleaned = text[:s] + text[e:]
    # 清掉触发词/语气残留与孤立"的"
    cleaned = re.sub(r"^(我想看|播放|我要看|看|搜片|来一部|来一部|放一下)+", "", cleaned).strip("的地")
    cleaned = re.sub(r"的$", "", cleaned).strip()
    return cleaned, actor

def cn_num(s):
    """中文数字串转整数：一九九零->1990 / 十->10 / 十二->12 / 二一->21"""
    if not s: return None
    if s.isdigit(): return int(s)
    if all(c in CN_DIGIT for c in s):
        return int("".join(CN_DIGIT[c] for c in s))
    if "十" in s:
        a, _, b = s.partition("十")
        hi = CN_DIGIT.get(a, "1") if a else "1"
        lo = CN_DIGIT.get(b, "0") if b else "0"
        return int(hi) * 10 + int(lo)
    return None

def extract_category(content):
    """返回 'movie'/'series'/None；None=自动（旧逻辑：按集数>1判电视剧）。"""
    if any(k in content for k in CATEGORY_MOVIE): return "movie"
    if any(k in content for k in CATEGORY_SERIES): return "series"
    return None

def order_num(h):
    """第X部/第X季/第X版/第X集 -> 序数(int)；否则 None"""
    m = re.match(r"第([一二三四五六七八九十百\d]+)[版部季集]", h)
    return cn_num(m.group(1)) if m else None

def wanted_order(content, hints):
    """v16: 提取用户点名的部/季序数作为硬约束。
    支持"第一部/第二季"、"庆余年二/庆余年2"（口语尾数）、"第3部"。返回 int 或 None。"""
    for h in hints:
        on = order_num(h)
        if on is not None: return on
    # 口语尾数：庆余年二 / 唐人街探案3 / 庆余年第二部 已在上面覆盖
    name = re.sub(r"^(我想看|播放|我要看|看|放一下|来一部|换一部|另一部)", "", content.strip())
    m = re.search(r"([二三四五六七八九2-9])$", name)
    if m:
        s = m.group(1)
        return int(s) if s.isdigit() else int(CN_DIGIT.get(s, 0)) or None
    return None

def is_incomplete(content):
    """v16: 识别语义不完整的语音——只有年份/版本词、没有有效片名。
    如"我想看八五年的"→True（缺片名），应提示补全而非硬搜年份词。返回 bool。"""
    name = content.strip()
    for t in TRIGGERS:
        if name.startswith(t): name = name[len(t):].strip(); break
    # 去演员名片段
    hit = detect_actor(name)
    if hit: name = name[:hit[1]] + name[hit[2]:]
    # 去年份（4位阿拉伯/中文、2位口语年份+的/版）
    name = re.sub(r"(?:19|20)\d{2}年?版?", "", name)
    name = re.sub(r"[零〇一二三四五六七八九]{4}年?版?", "", name)
    name = re.sub(r"[零〇一二三四五六七八九]{2}年的?版?", "", name)
    name = re.sub(r"\d{2,4}版?", "", name)
    # 去版本词与残余语气
    for p in VERSION_PATTERNS: name = re.sub(p, "", name)
    name = re.sub(r"第[一二三四五六七八九十百\d]+[版部季集]", "", name)
    name = re.sub(r"(的|了|吧|啊|年|版|版本|电影|电视剧|的)$", "", name)
    name = name.strip("的地得了啊吧 ")
    return len(name) < 2

# ---------- v12: 口语年份识别 + 联网校验更正版本 ----------
# 经典剧权威版本库（2026-12-02 联网查证：央视网/人民网/百度百科/搜狗百科）
# key=片名, value=(经典版本年份, 说明)。用户说"八六版"但年份不符时据此更正。
CLASSIC_VERSIONS = {
    "西游记": (1986, "六小龄童版1986年25集"),
    "封神榜": (1990, "傅艺伟版1990年36集，无86版"),
    "水浒传": (1998, "央视李雪健版1998年43集"),
    "红楼梦": (1987, "央视1987版"),
    "三国演义": (1994, "央视1994版"),
    "射雕英雄传": (1983, "83版射雕"),
    "神雕侠侣": (1983, "83版神雕"),
    "天龙八部": (1997, "TVB97版"),
}

# v13 版本画像：search 接口不给年份/演员/导演字段，只有 detail 有。
# 用户说口语年份时，用画像在 detail 层校验候选是否真为目标经典版（完整集数/主演/年份）。
# eps=经典版标准集数；actors=主演/导演关键词（detail 的 vod_actor/vod_director 命中即强信号）。
VERSION_PROFILES = {
    "红楼梦":     {"year": 1987, "eps": 36, "actors": ["陈晓旭", "欧阳奋强", "王扶林"]},
    "西游记":     {"year": 1986, "eps": 25, "actors": ["六小龄童", "徐少华", "迟重瑞", "杨洁"]},
    "封神榜":     {"year": 1990, "eps": 36, "actors": ["傅艺伟", "蓝天野", "汤镇宗"]},
    "水浒传":     {"year": 1998, "eps": 43, "actors": ["李雪健", "宋丹丹", "张绍林"]},
    "三国演义":   {"year": 1994, "eps": 84, "actors": ["唐国强", "鲍国安", "王扶林"]},
    "射雕英雄传": {"year": 1983, "eps": 59, "actors": ["黄日华", "翁美玲"]},
    "神雕侠侣":   {"year": 1983, "eps": 50, "actors": ["刘德华", "陈玉莲"]},
    "天龙八部":   {"year": 1997, "eps": 45, "actors": ["黄日华", "樊少皇", "陈浩民"]},
}
# 派生/恶搞/色情擦边片：目标经典剧时强降权，避免"红楼梦淫史""小戏骨"混入
BAD_TITLE_TOKENS = ("淫史", "金玉良缘", "小戏骨", "天真派", "妖灭", "之", "新红楼梦", "禁果", "成人", "色情")

def profile_of(name):
    """取剧名的版本画像：先精确，再包含匹配。"""
    if not name: return None
    if name in VERSION_PROFILES: return VERSION_PROFILES[name]
    for k, p in VERSION_PROFILES.items():
        if k in name or name in k: return p
    return None

def detail_version_score(profile, detail_v, groups):
    """用 detail 元数据(年份/导演/主演)+单线路最大集数校验候选是否目标经典版。
    只在用户说口语年份且命中画像时启用，返回(分数, 说明)。"""
    if not profile or not detail_v: return 0.0, ""
    s = 0.0; notes = []
    vy = str(detail_v.get("vod_year", "") or "")
    if vy.isdigit() and len(vy) == 4:
        if abs(int(vy) - profile["year"]) <= 1:
            s += 0.5; notes.append(f"年份{vy}✓")
        else:
            s -= 1.0; notes.append(f"年份{vy}不符✗")
    meta = str(detail_v.get("vod_actor", "")) + " " + str(detail_v.get("vod_director", ""))
    hit = [a for a in profile["actors"] if a and a in meta]
    if hit:
        s += 0.6; notes.append("主演:" + "/".join(hit[:2]))
    maxeps = max((len(eps) for _, eps in groups), default=0)  # 按单线路，不用总和(多线路翻倍)
    std = profile.get("eps", 0)
    if std and maxeps:
        ratio = maxeps / std
        if ratio >= 0.9: s += 0.8; notes.append(f"{maxeps}集≈标准{std}✓完整")
        elif ratio >= 0.75: s -= 0.2; notes.append(f"{maxeps}集<{std}删减")
        else: s -= 0.8; notes.append(f"{maxeps}集远少{std}片段✗")
    nm = str(detail_v.get("vod_name", ""))
    if any(t in nm for t in BAD_TITLE_TOKENS):
        s -= 1.2; notes.append("派生/擦边片✗")
    return s, " ".join(notes)

# 口语年份：八六/九零/九八/零一 ... -> 86/90/98/01（2位）
CN_YEAR_WORDS = re.compile(r"([零〇一二三四五六七八九]{2})(?=版|年的?|年版)")

def spoken_year(content):
    """提取口语2位年份：八六版->86, 九零版->90。返回int或None。"""
    for m in CN_YEAR_WORDS.finditer(content):
        n = cn_num(m.group(1))
        if n is not None and 0 <= n <= 99:
            return n
    # 也支持阿拉伯 "86版"
    m = re.search(r"(\d{2})版", content)
    if m:
        n = int(m.group(1))
        if 0 <= n <= 99: return n
    return None

def verify_version_online(title, year2):
    """运行时联网校验年份版本：搜狗搜"片名 + 年份0版 + 经典 首播"，取结果里年份词频最高的。
    返回更正后的4位年份int，失败返回None。用于权威库未覆盖的片名。"""
    if not (title and year2): return None
    try:
        full = 1900 + year2 if year2 >= 30 else 2000 + year2
        q = f"{title} {full}版 经典 首播年份"
        url = "https://www.sogou.com/web?query=" + urllib.parse.quote(q)
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        htmltxt = urllib.request.urlopen(req, timeout=8).read().decode("utf-8", "ignore")
        htmltxt = re.sub(r"<script.*?</script>|<style.*?</style>", " ", htmltxt, flags=re.S)
        txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", htmltxt))
        # 只统计 query 年份附近的年份词频，取出现最多且落在1900-2025的
        yrs = re.findall(r"(?:19|20)\d{2}", txt)
        from collections import Counter
        common = [y for y, _ in Counter(yrs).most_common(5) if 1900 <= int(y) <= 2025]
        if common:
            return int(common[0])
    except Exception:
        pass
    return None

def resolve_year(title, year2):
    """版本年份更正：权威库优先，联网兜底。返回(最终4位年份, 来源说明)。"""
    if not year2: return None, ""
    raw = 1900 + year2 if year2 >= 30 else 2000 + year2
    # 权威库：口语年份与经典年份不符 -> 更正
    if title in CLASSIC_VERSIONS:
        classic, note = CLASSIC_VERSIONS[title]
        if classic != raw:
            log(f"  版本更正: 你说的'{year2}版{title}'实际经典版是{classic}({note})，按{classic}搜索")
            return classic, "权威库更正"
        return raw, "权威库确认"
    # 库里没有 -> 联网校验
    online = verify_version_online(title, year2)
    if online and online != raw:
        log(f"  联网更正: '{year2}版{title}'经联网查证更正为{online}")
        return online, "联网更正"
    if online == raw:
        return raw, "联网确认"
    return raw, "未校验(按口语)"

def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)

# ---------- 语音解析：搜索词 + 版本提示 ----------
def extract_hints(content):
    """从完整语音提取版本词（用于候选打分），返回去重列表"""
    hints = []
    for p in VERSION_PATTERNS:
        hints += re.findall(p, content)
    # 口语中文年份：一九九零/二零一七 -> 1990/2017（原正则只认阿拉伯年份）
    for m in re.findall(r"[零〇一二三四五六七八九]{4}(?=年?)", content):
        y = cn_num(m)
        if y and 1900 <= y <= 2099: hints.append(str(y))
    # v12 口语2位年份：八六版/九零版 -> 同时给 86 和 1986（覆盖两种片名格式）
    y2 = spoken_year(content)
    if y2 is not None:
        hints.append(str(y2))
        hints.append(str(1900 + y2 if y2 >= 30 else 2000 + y2))
    return list(dict.fromkeys(h.strip() for h in hints if h.strip()))

def build_search_terms(content):
    """返回 [(搜索词, 权重)]：核心名(去版本词) + 完整名 + 别名 + 演员名版本词（v15）。"""
    name = content.strip()
    for t in TRIGGERS:
        if name.startswith(t): name = name[len(t):].strip(); break
    name = re.sub(r"^(一部|另一部|换一部|再一部|这个|那个|给我|帮我)", "", name).strip()
    # v15: 演员名剥离（"陈建斌版三国" -> "三国"，演员名另行作为版本线索）
    cleaned, actor = strip_actor_version(name)
    if actor:
        log(f"  演员版本线索: {actor}（按纯片名搜索+演员名校验）")
        name = cleaned
    full = re.sub(r"(的电影|的电视剧|电影|电视剧|全集|吧|啊|的)$", "", name).strip()
    terms = []
    if full: terms.append((full, 1.0))
    core = full
    for p in VERSION_PATTERNS:
        core = re.sub(p, "", core)
    core = re.sub(r"第[一二三四五六七八九十百\d]+版", "", core)
    # 口语/阿拉伯年份串剥掉，保留纯片名兜底（年份打分交给 hints，避免"封神榜一九九零年版"搜不到）
    core = re.sub(r"[零〇一二三四五六七八九]{4}年版?", "", core)
    core = re.sub(r"(?:19|20)\d{2}年版?", "", core)
    core = re.sub(r"[零〇一二三四五六七八九]{2}年?版?", "", core)  # v12 八六版/九零版(年可选，词首词尾都剥)
    core = re.sub(r"\d{2}版?", "", core)
    core = re.sub(r"^的|的$|的(?=[^\d])", "", core).strip()  # 清掉版本词残留的"的"
    if core and core != full and len(core) >= 2: terms.append((core, 0.9))
    # v15: 别名扩展 —— "三国"同时搜"三国演义"，"水浒"同时搜"水浒传"
    for short, formal in TITLE_ALIAS.items():
        if core == short or (core and formal.startswith(core) and len(core) <= 2):
            terms.append((formal, 0.85))
        elif full and short in full and formal not in full:
            terms.append((full.replace(short, formal), 0.8))
    out = list(dict.fromkeys(terms))
    # 演员名线索附在返回词表尾（search_and_pick 用末位特殊项识别）——用独立全局，避免污染搜索词
    return out

def build_corrected_terms(content):
    """v12核心：口语年份 -> 联网/权威库校验更正 -> 生成采集站能搜到的修正搜索词。
    返回 (terms, year_info)。如"八六版封神榜" -> [('封神榜1990',1.0),('封神榜90',0.95),('封神榜',0.8),...]"""
    base = build_search_terms(content)
    y2 = spoken_year(content)
    if y2 is None:
        return base, None
    # 取核心片名（最短的那个词，通常是纯片名）
    core = min((t for t, _ in base), key=len) if base else ""
    if not core:
        return base, None
    final_year, source = resolve_year(core, y2)
    if not final_year:
        return base, None
    y4 = final_year
    y2c = final_year % 100
    # 修正搜索词：4位年份 + 2位年份 + 纯片名，覆盖采集站两种命名("封神榜1990"/"西游记86版")
    corrected = [
        (f"{core}{y4}", 1.0),
        (f"{core}{y2c:02d}", 0.95),
        (core, 0.8),
    ]
    # 保留原始词（若口语年份准确，原词也可能命中）
    corrected += [(t, w * 0.7) for t, w in base if t != core]
    seen = set(); out = []
    for t, w in corrected:
        if t not in seen:
            seen.add(t); out.append((t, w))
    log(f"  年份校验: 口语{y2}版 -> {y4}版 [{source}]，修正搜索词={[t for t,_ in out[:3]]}")
    return out, {"spoken": y2, "final": y4, "source": source}

def similarity(query, name, want_derivative=False):
    orig = name
    a = re.sub(r"[（(\[【].*?[)）\]】]", "", query).strip()
    b = re.sub(r"[（(\[【].*?[)）\]】]", "", name).strip()
    ratio = difflib.SequenceMatcher(None, a, b).ratio()
    if a == b: ratio = 1.0
    elif a in b and len(b) <= len(a) + 3: ratio = max(ratio, 0.9)
    elif a in b: ratio = max(ratio, 0.75)
    # 衍生片降权：语音没说"之"，候选带"之" → 不是同一部
    if "之" in b and "之" not in a and not want_derivative:
        ratio -= 0.35
    for bad in BAD_VERSIONS:
        if bad in orig: ratio -= 0.4
    return ratio

def language_score(hints, v):
    """默认国语：粤语候选强降权；用户明确说粤语时放行加分。
    判据覆盖 片名/别名/备注/语言字段；片名带国语版反标则视为国语。"""
    name = str(v.get("vod_name", "")) + " " + str(v.get("vod_sub", ""))
    lang = str(v.get("vod_lang", ""))
    remarks = str(v.get("vod_remarks", ""))
    want_cantonese = any(h in ("粤语", "粤语版", "粵語") for h in hints)
    # 片名/别名明确国语反标 → 国语，不降权
    if "国语" in name or "普通话" in name or "国语版" in name:
        return 0.35 if want_cantonese else 0.0
    is_cantonese = any(k in (name + " " + lang + " " + remarks) for k in ("粤语", "粵語"))
    if not is_cantonese:
        return 0.0
    return 0.35 if want_cantonese else -0.6  # 默认排除粤语；点名要粤语则加分

def version_score(hints, v):
    """版本词命中打分：命中候选 片名/别名/年份/语言/主演/备注 则加分"""
    if not hints: return 0.0
    blob = " ".join(str(v.get(k, "")) for k in
                    ("vod_name", "vod_sub", "vod_tag", "vod_year", "vod_lang",
                     "vod_version", "vod_remarks", "vod_director", "vod_actor", "vod_pubdate"))
    score = 0.0
    # 候选片名/备注里所有"第X部/季/集"的序数集合，用于部季归一化比对
    ords_in_blob = set()
    for mm in re.finditer(r"第([一二三四五六七八九十百\d]+)[部季集]", blob):
        n = cn_num(mm.group(1))
        if n: ords_in_blob.add(n)
    for h in hints:
        # 口语数字部数 2->二: "庆余年二"命中候选"第二季/第二部"
        h = NUM2ZH.get(h, h)
        code = h.rstrip("版")
        # 第X部/季：部与季视为同义（第一部↔第一季），且明确降权其它序数
        on = order_num(h)
        if on is not None and ords_in_blob:
            if on in ords_in_blob:
                score += 0.55
            else:
                score -= 0.35   # 用户要第一部但候选是第二季 → 强降权
            continue
        # 年份/数字版：强信号。2位(86)只认片名里的2位，4位(1986)只认4位，避免子串误命中
        if re.fullmatch(r"(?:19|20)\d{2}|\d{2,4}", code):
            name_only = " ".join(str(v.get(k, "")) for k in ("vod_name", "vod_sub"))
            if len(code) == 4:
                if code in blob or code in name_only: score += 0.5
            elif len(code) == 2:
                # 2位年份：命中片名的"86版/86"或备注年份末两位
                if re.search(code + r"(?:版|年|$)", name_only) or re.search(r"[^0-9]" + code + r"(?:[^0-9]|$)", blob):
                    score += 0.5
        # 语言版
        elif h in ("粤语", "普通话", "国语", "原声", "配音", "汉语"):
            if h in blob: score += 0.25
        # 其它版本词（新版/第一季/剧场版...）
        else:
            if h in blob or code in blob: score += 0.3
    return score

# ---------- 搜索 / 预检 ----------
def fetch(url, timeout=8):
    try:
        return json.loads(urllib.request.urlopen(
            urllib.request.Request(url, headers=UA), timeout=timeout).read())
    except Exception:
        return None

def api_url(api, params):
    return api + ("&" if "?" in api else "?") + urllib.parse.urlencode(params)

def probe(url, timeout=6):
    try:
        req = urllib.request.Request(url, headers={**UA, "Range": "bytes=0-2048"})
        r = urllib.request.urlopen(req, timeout=timeout)
        code = r.getcode(); head = r.read(2048).decode("utf-8", "ignore"); r.close()
        if code not in (200, 206): return False
        low = head[:300].lower()
        if "<!doctype" in low or "<html" in low or "<title>404" in low: return False
        if ".m3u8" in url.lower():
            return ("#extm3u" in low or "#extinf" in low or ".ts" in low)
        return True
    except Exception:
        return False

RESOLUTION_RE = re.compile(r"RESOLUTION\s*=\s*(\d+)\s*x\s*(\d+)", re.I)

def quality_of(url, timeout=6):
    """v16.1 清晰度优先评分（2026-12-03 用户定：4K优先）：
    实测 m3u8 的 RESOLUTION+BANDWIDTH，按分辨率打分，4K 最高。
    注意：旧规则是"可解码优先"（1080P/720P最高，4K降权），因 tcl_mt5879 软解4K易卡；
    用户改为4K优先后，若4K播放卡顿，需再调回。
    m3u8 无 CODECS 字段，用分辨率+码率近似推断解码压力。
    返回(宽度, 标签, 加分)。竖屏(高>宽)强降权 -0.9 丢弃。"""
    try:
        req = urllib.request.Request(url, headers={**UA, "Range": "bytes=0-4096"})
        r = urllib.request.urlopen(req, timeout=timeout)
        head = r.read(4096).decode("utf-8", "ignore"); r.close()
        m = RESOLUTION_RE.search(head)
        if not m: return 0, "", 0.0
        w, h = int(m.group(1)), int(m.group(2))
        # 竖屏判定：高度明显大于宽度 = 手机短视频，不是电影
        if h > w * 1.15:
            return w, "竖屏%d.x%d短视频" % (w, h), -0.9
        # 码率(bps)：master 里 BANDWIDTH；单流 m3u8 无此字段则 0
        bm = re.search(r"BANDWIDTH\s*=\s*(\d+)", head, re.I)
        bw = int(bm.group(1)) if bm else 0
        # 4K优先评分（2026-12-03 用户定：挑最清晰的）：
        #   分辨率越高分越高，4K 最高；4K 不吃码率降权，保证 4K 优先
        if w >= 3800:
            label, base = "4K", 0.35
        elif w >= 2500:
            label, base = "2K", 0.30
        elif w >= 1900:
            label, base = "1080P", 0.25
        elif w >= 1200:
            label, base = "720P", 0.20
        else:
            label, base = "%dx%d" % (w, h), 0.10
        # 码率修正：4K 不降权；其余过高(>8Mbps)再降权；1-4Mbps 最佳不动
        if w < 3800 and bw > 8000000:
            base -= 0.15; label += "/%.1fMbps高码率" % (bw / 1e6)
        elif bw >= 1000000:
            label += "/%.1fMbps" % (bw / 1e6)
        return w, label, base
    except Exception:
        return 0, "", 0.0

def parse_groups(v):
    """解析线路组，保留集结构：[(组名, [(集名,url),...]), ...]"""
    pf = str(v.get("vod_play_from", "")).split("$$$")
    pu = str(v.get("vod_play_url", "")).split("$$$")
    groups = []
    for gi, g in enumerate(pf):
        if gi >= len(pu): break
        eps = []
        for ep in pu[gi].split("#"):
            nm, u = ep.split("$", 1) if "$" in ep else ("", ep)
            u = u.strip()
            if u.startswith("http"): eps.append((nm.strip(), u))
        if eps: groups.append((g, eps))
    groups.sort(key=lambda x: 0 if any(".m3u8" in u.lower() for _, u in x[1]) else 1)
    return groups

def order_admission(want_order, v):
    """v16版本硬约束：候选若明确标注了别的部/季序数，直接排除（准入制，非软降权）。
    只筛'候选明确带序数且不符'的情况；候选没标序数则保留（可能正是对的版本只是没标）。
    返回 True=准入 / False=排除。"""
    if want_order is None: return True
    blob = " ".join(str(v.get(k, "")) for k in
                    ("vod_name", "vod_sub", "vod_remarks", "vod_tag"))
    ords = set()
    for m in re.finditer(r"第([一二三四五六七八九十百\d]+)[部季集]", blob):
        n = cn_num(m.group(1))
        if n: ords.add(n)
    if ords and want_order not in ords:
        return False   # 候选明确是别的部/季 → 排除
    return True

def search_and_pick(terms, hints, max_cands=6, category=None, profile=None, want_order=None):
    """terms=[(词,权重)]，hints=版本词，category=movie/series/None。
    profile=版本画像，用于detail层校验完整版/主演。
    want_order=v16硬约束：用户点名的部/季序数，不符候选直接排除。
    返回 [(片名,分,源,线路组列表,清晰度标签), ...]。"""
    results = []
    jobs = []
    for term, w in terms:
        for src, api in APIS:
            jobs.append((term, w, src, api))
    with ThreadPoolExecutor(max_workers=min(len(jobs), 24)) as ex:
        futs = {ex.submit(fetch, api_url(api, {"ac": "search", "wd": term}), 8): (term, w, src, api)
                for term, w, src, api in jobs}
        for f in as_completed(futs):
            term, w, src, api = futs[f]
            try: d = f.result()
            except Exception: d = None
            if d and d.get("list"):
                for v in d["list"]: results.append((term, w, src, api, v))
    priority = {n: i for i, (n, _) in enumerate(APIS)}
    cands = {}; seen = set()
    for term, w, src, api, v in results:
        nm = v.get("vod_name", ""); key = (nm, v.get("vod_id"))
        if key in seen: continue
        seen.add(key)
        # v16版本硬约束：候选明确标了别的部/季 → 直接排除（修"庆余年第一部"选成第二季）
        if not order_admission(want_order, v):
            log(f"    [版本准入] 排除 {nm}（用户点名第{want_order}部/季）")
            continue
        s = similarity(term, nm, want_derivative=("之" in term))
        # 备注里的"合全集/短视频"标记：这类是切片合集，强降权避免被当正片选中
        remarks = str(v.get("vod_remarks", ""))
        if any(k in remarks for k in ("合全集", "短视频", "短剧", "切片", "速看", "卡点")):
            s -= 0.5
        s = s * w + version_score(hints, v) + language_score(hints, v)  # 版本词命中 + 默认国语(粤语降权)
        if s > 0.5:
            cands[key] = (s, priority.get(src, 99), src, api, v)
    # 指定品类时候选池放大到 3 倍：电影版往往匹配度低于同名电视剧，若仍截取 top6 会被挤掉
    pool_n = max_cands * 3 if category else max_cands
    ranked = sorted(cands.values(), key=lambda x: (-x[0], x[1]))[:pool_n]
    details = {}
    with ThreadPoolExecutor(max_workers=max(len(ranked), 1)) as ex:
        futs = {ex.submit(fetch, api_url(api, {"ac": "detail", "ids": str(v.get("vod_id"))}), 8): i
                for i, (s, pr, src, api, v) in enumerate(ranked)}
        for f in as_completed(futs):
            i = futs[f]
            try: details[i] = f.result()
            except Exception: details[i] = None
    probe_jobs = []
    for i, (s, pr, src, api, v) in enumerate(ranked):
        d = details.get(i)
        if not d or not d.get("list"): continue
        groups = parse_groups(d["list"][0])
        for gi, (gname, eps) in enumerate(groups):
            n = len(eps); idxs = list(range(n)) if n <= 2 else [0, 1]
            probe_jobs.append((i, gi, gname, [eps[k][1] for k in idxs], eps))
    ok_map = {}
    with ThreadPoolExecutor(max_workers=16) as ex:
        futs = {ex.submit(probe, u, 6): (i, gi, u) for i, gi, gn, sm, eps in probe_jobs for u in sm}
        for f in as_completed(futs):
            i, gi, u = futs[f]
            try: ok_map[(i, gi, u)] = f.result()
            except Exception: ok_map[(i, gi, u)] = False
    # 对通过预检的样本 URL 实测清晰度（4K/2K/1080P/720P）
    q_map = {}
    q_urls = [(i, gi, u) for (i, gi, u), ok in ok_map.items() if ok]
    if q_urls:
        with ThreadPoolExecutor(max_workers=16) as ex:
            futs = {ex.submit(quality_of, u, 6): (i, gi, u) for i, gi, u in q_urls}
            for f in as_completed(futs):
                i, gi, u = futs[f]
                try: h, label, bonus = f.result()
                except Exception: h, label, bonus = 0, "", 0.0
                k = (i, gi)
                # 竖屏降权分是负值(-0.9)，必须让首次写入生效，否则被初始0挡掉
                if k not in q_map or bonus > q_map[k][2]:
                    q_map[k] = (h, label, bonus)
    playable = []
    for i, (s, pr, src, api, v) in enumerate(ranked):
        good_groups = []
        best = (0, "", 0.0)  # 该源最佳清晰度
        for (ii, gi, gname, sample, eps) in probe_jobs:
            if ii == i and any(ok_map.get((i, gi, u)) for u in sample):
                q = q_map.get((i, gi), (0, "", 0.0))
                # 竖屏短视频切片整组丢弃（手机竖屏不是电影/电视剧）
                if "竖屏" in q[1]:
                    continue
                good_groups.append((gname, eps))
                if q[2] > best[2]: best = q
        if good_groups:
            # 品类硬筛：点名电影只留单集组，点名电视剧只留多集组（按集数反推品类）
            if category == "movie":
                good_groups = [g for g in good_groups if len(g[1]) == 1]
            elif category == "series":
                good_groups = [g for g in good_groups if len(g[1]) > 1]
            if not good_groups:
                continue
            # v13 版本校验（detail层）：用户说口语年份且命中画像时，用真实集数/主演/年份核对候选
            dscore = 0.0; dnote = ""
            if profile:
                dv = details.get(i)
                dv = dv["list"][0] if dv and dv.get("list") else None
                dscore, dnote = detail_version_score(profile, dv, good_groups)
                if dnote:
                    log(f"    [版本校验] {src} {v.get('vod_name')}: {dnote} ({dscore:+.2f})")
            # 清晰度+版本校验分并入分数（同名不同源时完整版反超删减版）
            playable.append((v.get("vod_name"), s + best[2] + dscore, src, good_groups, best[1]))
    # 按含清晰度+版本校验加分后的分数重新排序
    playable.sort(key=lambda x: -x[1])
    return playable

# ---------- URI 唯一化（强制从头播）----------
def uniq_uri(u):
    """VLC 按媒体 URI 记续播位，重复播同一 URL 会接着上次位置。
    实测 from_start/#fragment/RESUME_POSITION extra 均无效，唯一有效是改 URI 本身。
    追加 ?_vt=<毫秒随机> 让每次都是新 URI → VLC 从头播；CDN 实测仍正常返回。"""
    if not u or not u.startswith("http"): return u
    sep = "&" if "?" in u else "?"
    return u + sep + "_vt=" + str(int(time.time() * 1000)) + str(random.randint(10, 99))

# ---------- m3u 播放列表 ----------
def write_m3u(eps, unique=True):
    lines = ["#EXTM3U"]
    for nm, u in eps:
        lines.append("#EXTINF:-1," + (nm or "剧集"))
        lines.append(uniq_uri(u) if unique else u)
    try:
        with open(M3U_FILE, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        return M3U_URL
    except Exception as e:
        log(f"写m3u失败: {repr(e)[:80]}"); return None

# ---------- VLC 推送 / 可靠确认 ----------
def run(cmd, timeout=30):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout).stdout
    except Exception:
        return ""

def push_to_tv(url):
    """强制停止当前 VLC（清掉播放队列=及时切换），再推新 URL"""
    return run(f'{ADB} connect {TV} >/dev/null 2>&1; '
               f'{ADB} logcat -c 2>/dev/null; '
               f'{ADB} shell am force-stop {VLC} 2>/dev/null; sleep 1; '
               f'{ADB} shell "am start -n {VLC_START} -a android.intent.action.VIEW -d \'{url}\'" 2>&1')

def tv_status():
    out = run(f'{ADB} shell "dumpsys activity activities 2>/dev/null | grep mResumedActivity" | head -1; '
              f'echo ===STATE===; '
              f'{ADB} shell "dumpsys media_session 2>/dev/null | grep -A9 {VLC}" | grep -oE "state=[0-9]|size=[0-9]+" | head -2; '
              f'echo ===QUEUE===; '
              f'{ADB} shell "dumpsys media_session 2>/dev/null | grep queueTitle" | head -1; '
              f'echo ===ERR===; '
              f'{ADB} logcat -d 2>/dev/null | grep -cE "HTTP 404|HTTP 403|Invalid location"')
    try:
        act, rest = out.split("===STATE===")
        stp, rest2 = rest.split("===QUEUE===")
        qtp, errp = rest2.split("===ERR===")
        in_player = "VideoPlayerActivity" in act or "org.videolan.vlc" in act
        m = re.search(r"state=(\d)", stp); state = m.group(1) if m else "?"
        # 队列集数只认 queueTitle 行的 size（metadata 也有 size 会干扰）
        q = re.search(r"size=(\d+)", qtp); qsize = int(q.group(1)) if q else 0
        lines = errp.strip().splitlines()
        errs = int(lines[0]) if lines and lines[0].strip().isdigit() else 0
        return {"in_player": in_player, "state": state, "qsize": qsize, "errs": errs}
    except Exception:
        return {"in_player": False, "state": "?", "qsize": 0, "errs": 0, "raw": out[:120]}

def confirm(st, expect_series):
    # 实测：推送后 t=14s 已 state=3 正在播，但前台仍 TVActivity，t=18s 才切 VideoPlayerActivity。
    # 旧判据要求 in_player 会把"正在起播"误判失败→无谓换源→重复 force-stop，显得切换很慢。
    # 新判据：media_session state=3 且无 404/403 即认为在播，不强求前台 Activity。
    if st["state"] != "3":
        return False, f"VLC未起播 state={st['state']}"
    if st["errs"] > 0:
        return False, f"播放有错误 err={st['errs']}"
    if expect_series:
        if st["qsize"] >= 1: return True, f"电视剧连播 state=3 队列={st['qsize']}集"
        return False, "电视剧队列为空"
    return True, "电影单播 state=3 err=0"

def do_play(title, src, groups, dry=False, gen=0):
    gname, eps = groups[0]
    n = len(eps); is_series = n > 1
    kind = "电视剧" if is_series else "电影"
    log(f"首选: {title} | {src} | {gname} | {kind} | {n}集")
    if dry:
        log(f"[dry] {kind} {n}集, 首集: {eps[0][0]} {eps[0][1][:90]}"); return True
    # 每次推送都给 URI 加唯一参数，强制 VLC 从头播（重复播放同一部也能从头）
    url = write_m3u(eps, unique=True) if is_series else uniq_uri(eps[0][1])
    if not url: log("❌ 生成播放列表失败"); return False
    log(f"推送{kind}({n}集): {url[:110] if is_series else url[:100]}")
    out = push_to_tv(url)
    if "Error" in out and "am start" not in out:
        log(f"  推送失败: {out[:80]}"); return False
    # confirm 已放宽为 state=3 判定，起播实测约 10-14s；轮询 5s×3 次足够，减少卡顿
    ok = False
    for _ in range(3):
        if gen and gen != GEN["v"]:
            log("  检测到新语音，让位切换"); return None  # None=被新指令抢占
        time.sleep(5)
        st = tv_status()
        ok, why = confirm(st, is_series)
        if ok: break
    if ok: log(f"✅ 已在电视播放: {title} | {src} | {kind} ({why})"); return True
    log(f"  电视端未确认({why})"); return False

def play_once(raw_voice, dry=False, gen=0):
    # v16: 语义不完整（只有年份/版本词没片名）→ 提示补全，不硬搜年份词
    if is_incomplete(raw_voice):
        log(f"⚠️ 语音'{raw_voice}'缺少片名（只有年份/版本词），请说完整片名，如'我想看八五年的XX'")
        return False
    # v16通用: 演员名版本线索（任意演员名），注入 hints 让 version_score 命中候选演员字段
    _, actor = strip_actor_version(raw_voice)
    # v12：口语年份先经联网/权威库校验更正，生成修正搜索词
    terms, year_info = build_corrected_terms(raw_voice)
    hints = extract_hints(raw_voice)
    if actor and actor not in hints:
        hints.append(actor)
        log(f"  演员版本线索: {actor}（hints参与校验，按纯片名搜索）")
    # 把更正后的年份注入 hints（覆盖口语年份），保证打分按正确版本
    if year_info:
        y4, y2 = str(year_info["final"]), str(year_info["final"] % 100)
        spoken = year_info["spoken"]
        old4 = str(1900 + spoken if spoken >= 30 else 2000 + spoken)
        # 移除口语派生的2位/4位年份，避免旧年份(如1986)残留干扰打分
        hints = [h for h in hints if h not in (str(spoken), old4)]
        for h in (y4, y2):
            if h not in hints: hints.append(h)
    category = extract_category(raw_voice)
    want_order = wanted_order(raw_voice, hints)   # v16: 部/季硬约束
    # v13：用户说口语年份 -> 取版本画像，让 detail 层校验候选是不是目标经典完整版
    profile = None
    if year_info:
        core = min((t for t, _ in terms), key=len) if terms else ""
        profile = profile_of(core)
        if profile:
            log(f"  版本画像: {core} -> 标准{profile['year']}年/{profile['eps']}集/{profile['actors'][0]}")
    log(f"解析语音: 搜索词={[t for t,_ in terms]} 版本词={hints} 品类={category or '自动'} 部季约束={want_order or '无'}")
    playable = search_and_pick(terms, hints, category=category, profile=profile, want_order=want_order)
    # v16改动三：搜索词逐级降级兜底——精确词(带演员/年份)无结果时，退到纯片名再搜
    if not playable:
        core = min((t for t, _ in terms), key=len) if terms else ""
        if core and len(terms) > 1:
            log(f"  精确词无结果，降级用纯片名'{core}'重搜")
            playable = search_and_pick([(core, 1.0)], hints, category=category, profile=profile, want_order=want_order)
    if gen and gen != GEN["v"]:
        log(f"  代次{gen}已过期（新语音已到），放弃本次结果"); return None
    if not playable:
        log("❌ 无匹配或全部候选预检失败"); return False
    for item in playable[:3]:
        title, s, src, groups = item[0], item[1], item[2], item[3]
        qlabel = item[4] if len(item) > 4 else ""
        total = sum(len(e) for _, e in groups)
        log(f"  [{s:.2f}] {title} | {src} | {len(groups)}线路 最多{total}集" + (f" | {qlabel}" if qlabel else ""))
    # 首选失败自动换次优候选（脚本内部静默换，用户感知=一次说就播出来）
    for item in playable[:3]:
        if gen and gen != GEN["v"]:
            log(f"  代次{gen}已过期，让位新语音"); return None
        title, s, src, groups = item[0], item[1], item[2], item[3]
        qlabel = item[4] if len(item) > 4 else ""
        log(f"  尝试播放: {title} | {src} | {qlabel}")
        r = do_play(title, src, groups, dry, gen)
        if r is None: return None   # 被新语音抢占
        if r: return True
        log(f"  该源电视端未成功，自动换下一个")
    log("❌ 所有候选源均未在电视端成功播放")
    return False

# ---------- HA 监听 ----------
def get_token():
    return json.load(open(CRED)).get("access_token", "")

def read_sensor(token):
    req = urllib.request.Request(HA + "/api/states/" + SENSOR,
                                 headers={"Authorization": "Bearer " + token})
    d = json.load(urllib.request.urlopen(req, timeout=10))
    a = d.get("attributes", {})
    hist = a.get("history", []) or []
    if isinstance(hist, str):
        try: hist = json.loads(hist)
        except Exception: hist = []
    return a.get("content", ""), a.get("timestamp", ""), list(hist)

def is_play_command(content):
    return any(content.startswith(t) for t in TRIGGERS)

LASTTS_FILE = os.path.expanduser("~/.voice_last_ts")
SEEN_FILE   = os.path.expanduser("~/.voice_seen")     # 已处理语音指纹(history补漏去重)
GEN = {"v": 0}   # 播放代次：每来一条新播放指令 +1，旧任务发现过期即让位

def load_last_ts():
    try:
        return open(LASTTS_FILE, encoding="utf-8").read().strip()
    except Exception:
        return ""

def save_last_ts(ts):
    try:
        open(LASTTS_FILE, "w", encoding="utf-8").write(ts or "")
    except Exception:
        pass

def load_seen():
    try:
        return set(json.load(open(SEEN_FILE, encoding="utf-8")))
    except Exception:
        return set()

def save_seen(seen):
    try:
        json.dump(list(seen)[-200:], open(SEEN_FILE, "w", encoding="utf-8"))
    except Exception:
        pass

def voice_fp(content, ts=""):
    """语音指纹：文本为主。同一句重复说(ts变)仍算新指令→靠 content 判定；
    这里指纹仅用于 history 补漏去重，避免把历史里的老搜片句反复补播。"""
    return re.sub(r"\s+", "", str(content)).strip()

def handle_voice(content, gen):
    """后台执行：搜索+预检+推送。gen 过期则放弃，保证切换及时。"""
    try:
        play_once(content, gen=gen)
    except Exception as e:
        log(f"播放异常: {repr(e)[:120]}")

def dispatch(content, why=""):
    """统一分发一条播放指令：代次+1、停当前、后台搜索推送。"""
    GEN["v"] += 1
    my_gen = GEN["v"]
    log(f"  {why}代次+1={my_gen}，停掉当前播放并后台处理: {content}")
    try: run(f"{ADB} shell am force-stop {VLC} 2>/dev/null")
    except Exception: pass
    threading.Thread(target=handle_voice, args=(content, my_gen), daemon=True).start()

def watch():
    token = get_token()
    log("语音督导v16启动（通用语义解析/版本硬约束准入/搜索词降级兜底/残缺识别/解码适配选源/口语年份/竖屏过滤/history补漏/切换及时/从头播）")
    # 断点恢复
    last_ts = load_last_ts()
    seen = load_seen()
    if last_ts:
        log(f"已从断点恢复语音时间戳: {last_ts}")
    else:
        try:
            _, cur_ts, _ = read_sensor(token)
            save_last_ts(cur_ts); last_ts = cur_ts
            log(f"首次运行建立基线: {cur_ts}")
        except Exception:
            last_ts = ""
    # 首次部署(seen为空)：把 history 现有搜片句标记为已处理，避免冷启动重播几小时前的历史。
    if not seen:
        try:
            _, _, init_hist = read_sensor(token)
            for h in init_hist:
                if is_play_command(h): seen.add(voice_fp(h))
            if init_hist: save_seen(seen); log(f"history基线建立({len(init_hist)}条)，忽略冷启动历史")
        except Exception:
            pass
    while True:
        try:
            content, ts, history = read_sensor(token)
            newly = bool(ts and ts != last_ts and content)
            # ===== 补漏：扫 history，把被 2 秒轮询错过的搜片句补上 =====
            # 实测事故：用户连说"我想看封神榜"+"一九九零年的"，2秒内第一句被覆盖，
            # content 只剩后句(非搜片)，导致封神榜漏播。history 里仍保留前句，这里补回。
            for h in history:
                if is_play_command(h) and voice_fp(h) not in seen:
                    # 若这句正是本轮 content，交给下面的主路径处理，避免重复分发
                    if newly and h == content: continue
                    log(f"history补漏: {h}")
                    dispatch(h, why="补漏 ")
                    seen.add(voice_fp(h)); save_seen(seen)
            # ===== 主路径：当前 content 最新，最后分发→最终意图生效 =====
            if newly:
                last_ts = ts
                save_last_ts(ts)   # 每条新语音立即落盘，重启不丢
                log(f"检测到语音: {content} (ts={ts})")
                fp = voice_fp(content)
                if is_play_command(content):
                    dispatch(content)
                    seen.add(fp); save_seen(seen)
                else:
                    seen.add(fp); save_seen(seen)
                    log("非搜片指令，忽略")
            time.sleep(POLL)
        except Exception as e:
            emsg = repr(e)
            if "401" in emsg or "Unauthorized" in emsg:
                import urllib.parse
                d = json.load(open(CRED))
                data = urllib.parse.urlencode({"grant_type": "refresh_token",
                    "refresh_token": d.get("refresh_token", ""),
                    "client_id": d.get("client_id", "")}).encode()
                try:
                    req = urllib.request.Request(HA + "/auth/token", data=data,
                          headers={"Content-Type": "application/x-www-form-urlencoded"})
                    r = json.load(urllib.request.urlopen(req, timeout=15))
                    d["access_token"] = r["access_token"]
                    d["refresh_token"] = r.get("refresh_token", d.get("refresh_token", ""))
                    json.dump(d, open(CRED, "w")); token = r["access_token"]
                    log("令牌已刷新")
                except Exception as ee: log(f"令牌刷新失败: {repr(ee)[:60]}")
            else:
                log(f"轮询异常: {emsg[:80]}")
            time.sleep(5)

if __name__ == "__main__":
    args = sys.argv[1:]
    if not args: print(__doc__); sys.exit(1)
    if args[0] == "once":
        raw = " ".join([a for a in args[1:] if not a.startswith("--")])
        play_once(raw, dry="--dry" in args)
    elif args[0] == "watch":
        watch()
    elif args[0] == "status":
        print(json.dumps(tv_status(), ensure_ascii=False))
    elif args[0] == "parse":
        raw = " ".join(args[1:])
        print(json.dumps({"terms": build_search_terms(raw), "hints": extract_hints(raw),
                          "actor": strip_actor_version(raw)[1], "cleaned": strip_actor_version(raw)[0],
                          "want_order": wanted_order(raw, extract_hints(raw)),
                          "incomplete": is_incomplete(raw),
                          "category": extract_category(raw)}, ensure_ascii=False))
    else:
        print(__doc__)
