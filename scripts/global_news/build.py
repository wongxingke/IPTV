#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GLOBAL_NEWS.m3u builder.

Pipeline: parse all source playlists -> match against curated media catalog
-> classify language lines -> merge multi-language under one media id
-> authority ordering -> write M3U + report.
"""
import re, json, glob, os, sys
from collections import OrderedDict

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, 'sources')
OUT = os.path.join(ROOT, 'GLOBAL_NEWS.m3u')
VERIFY = os.path.join(ROOT, 'verify.json')

# ---------------------------------------------------------------- parsing
def name_of(line):
    i = line.rfind('",')
    if i > 0:
        return line[i + 2:].strip()
    return line.split(',', 1)[1].strip() if ',' in line else ''

def parse_all():
    entries = []
    files = sorted(glob.glob(os.path.join(SRC, '*.m3u')))
    files += sorted(glob.glob(os.path.join(SRC, 'countries', '*.m3u')))
    for path in files:
        base = os.path.basename(path)[:-4]
        src = base if not path.endswith(os.path.join('countries', base + '.m3u')) else 'iptvorg_' + base
        if '/countries/' in path:
            src = 'iptvorg_' + base
        cur = None
        try:
            data = open(path, encoding='utf-8', errors='ignore').read().splitlines()
        except OSError:
            continue
        for line in data:
            if line.startswith('#EXTINF'):
                attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', line))
                cur = {'name': name_of(line), 'attrs': attrs, 'src': src}
            elif line.startswith('http') and cur:
                cur['url'] = line.strip()
                entries.append(cur)
                cur = None
    return entries

# ---------------------------------------------------------------- language
LANG_ORDER = ['English', 'German', 'French', 'Spanish', 'Arabic']

GENERIC_LANG = [
    (r'\bEnglish\b|\bIngl[eé]s\b|\bAnglais\b|\bENG\b', 'English'),
    (r'\bDeutsch\b|\bGerman\b|\bAllemand\b|\bAlem[aá]n\b', 'German'),
    (r'\bFrench\b|\bFran[cç]ais\b|\bFranc[eé]s\b', 'French'),
    (r'\bSpanish\b|\bEspa[nñ]ol\b|\bEspanol\b|\bEspagne\b', 'Spanish'),
    (r'\bArabic\b|\bArabi\b|\bArab\b|\bالعربية\b', 'Arabic'),
    (r'\bRussian\b|\bРусск', 'Russian'),
    (r'\bPortuguese\b|\bPortugu[eê]s\b', 'Portuguese'),
    (r'\bItalian\b|\bItaliano\b|\bin diretta\b', 'Italian'),
    (r'\bTurkish\b|\bT[uü]rk', 'Turkish'),
    (r'\bChinese\b|\b中文\b|\b國語\b', 'Chinese'),
    (r'\bHindi\b|\bहिन्दी\b', 'Hindi'),
    (r'\bPersian\b|\bFarsi\b', 'Persian'),
    (r'\bHebrew\b|\bIvrit\b', 'Hebrew'),
    (r'\bGreek\b|\bΕλλην', 'Greek'),
    (r'\bHungarian\b|\bMagyar\b', 'Hungarian'),
    (r'\bRomanian\b|\bRom[aâ]n', 'Romanian'),
    (r'\bGeorgian\b', 'Georgian'),
    (r'\bSerbian\b|\bBalkan\b', 'Serbian'),
]

def classify(name, vmap=None, default='English'):
    if vmap:
        for pat, label in vmap:
            if re.search(pat, name, re.I):
                return label
    for pat, label in GENERIC_LANG:
        if re.search(pat, name, re.I):
            return label
    return default

def lang_key(label):
    base = label.split(' (')[0]
    if base in LANG_ORDER:
        return (LANG_ORDER.index(base), label)
    return (len(LANG_ORDER), base + '\x00' + label)

# ---------------------------------------------------------------- quality
OFFICIAL = [r'akamaized\.net', r'\.cgtn\.com', r'medya\.trt\.com\.tr', r'getaj\.net',
            r'france24\.com', r'bloomberg\.com', r'nhkworld\.jp', r'bbc\.co\.uk',
            r'rtve\.es', r'alarabiya\.net', r'asharq\.com', r'skynewsarabia\.com',
            r'rainews', r'cnn', r'abcnews', r'cbsnews', r'cbsnstream', r'foxnews',
            r'telesur', r'cgtn', r'euronews', r'nhk', r'cbc\.ca', r'globalnews',
            r'rthk', r'hoy\.tv', r'medcom\.id', r'thaimomo', r'topnews\.co\.th',
            r'antenaplay', r'ciner-live', r'thaimomo', r'gbnews', r'amagi\.tv',
            r'thebrowser', r'reuters', r'live\.mnb\.mn', r'ktv\.go\.kr',
            r'tdm\.com\.mo', r'rthktv', r'tvchosun', r'v2h-cdn', r'iiptvcdn',
            r'now3\.amagi', r'qd\.je', r'skygo\.mn', r'tvri\.go\.id']

def res_of(name):
    m = re.search(r'\((\d{3,4})p\)', name)
    return int(m.group(1)) if m else 0

SRC_RANK = {'streamline_news': 0, 'streamline_business': 0, 'news_iptvorg': 1,
            'xumo': 2, 'samsung': 3, 'pluto': 4}

def score(e, idx):
    off = 0
    for i, p in enumerate(OFFICIAL):
        if re.search(p, e['url'], re.I):
            off = 1
            break
    return (-off, -res_of(e['name']), SRC_RANK.get(e['src'], 5), idx)

# ---------------------------------------------------------------- catalog
# cat: G = global influence, R = regional influence, B = business influence
M = []
def add(mid, name, cat, country, org, match, exclude=None, vmap=None, default_lang='English',
        cap=4, uinclude=None, uexclude=None):
    M.append(dict(id=mid, name=name, cat=cat, country=country, org=org, match=match,
                  exclude=exclude, vmap=vmap, default_lang=default_lang, cap=cap,
                  uinclude=uinclude, uexclude=uexclude))

BBC_V = [(r'Africa', 'English (Africa)'), (r'Europe', 'English (Europe)'),
         (r'North ?America', 'English (North America)'), (r'South ?Asia', 'English (South Asia)'),
         (r'UK HD|UK\b', 'English (UK)'), (r'Arabic', 'Arabic'), (r'Persian', 'Persian')]

# --- 1. GLOBAL -------------------------------------------------------------
add('BBCNews.uk', 'BBC News', 'G', 'United Kingdom', 'Public service broadcaster',
    r'^(BBC News|BBC Arabic|BBC Persian)', r'Radio|Weather|Sport', BBC_V)
add('CNN.us', 'CNN', 'G', 'United States', 'Commercial',
    r'^(CNN|CNNi)\b', r'Brasil|Portugal|Turk|Indonesia|News ?18|Prima|Originals|Headlines|Noticias|Money',
    [(r'en Espa', 'Spanish'), (r'International (Latin|North) America', 'English')])
add('AlJazeera.qa', 'Al Jazeera', 'G', 'Qatar', 'State-funded (Qatar Media Corp.)',
    r'^Al Jazeera', r'Mubasher|Documentary|Balkans',
    [(r'English', 'English'), (r'^Al Jazeera', 'Arabic')], 'Arabic')
add('Reuters.us', 'Reuters', 'G', 'United States', 'Wire service / news agency',
    r'^Reuters')
add('SkyNews.uk', 'Sky News', 'G', 'United Kingdom', 'Commercial',
    r'^Sky News', r'Arabia|Weather|Extra|Urdu|Australia|Sports')
add('DW.de', 'DW', 'G', 'Germany', 'Public international broadcaster',
    r'^DW\b', r'Documentary|Deutsch\+')
add('France24.fr', 'France 24', 'G', 'France', 'Public international broadcaster',
    r'^France ?24', r'(?<! )Business', None, 'English')
add('CGTN.cn', 'CGTN', 'G', 'China', 'State broadcaster (CMG)',
    r'^CGTN', r'Documentary|Africa|Global Business')
add('NHKWorld.jp', 'NHK World-Japan', 'G', 'Japan', 'Public broadcaster (NHK)',
    r'^NHK World')
add('Euronews.eu', 'Euronews', 'G', 'Europe (EU)', 'Commercial / multi-state',
    r'^Euronews', r'Georgia|Romania|Bulgaria|Albania|Serbia', None, 'English')
add('FoxNews.us', 'Fox News', 'G', 'United States', 'Commercial',
    r'^(Fox|FOX) News (Channel|International)', r'Radio|Weather|LOCAL|Business')
add('ABCNews.us', 'ABC News (US)', 'G', 'United States', 'Commercial',
    r'^ABC News', r'Australia|India|\(India\)', None, 'English', 4,
    uexclude=r'abc-news-dmd')
add('CBSNews.us', 'CBS News', 'G', 'United States', 'Commercial',
    r'^CBS News 24/7', r'Boston|Chicago|Bay Area|Colorado|Detroit|Los Angeles|Miami|Minnesota|New York|Philly|Pittsburgh|Sacramento|Baltimore|Texas|Philadelphia')
add('NBCNews.us', 'NBC News', 'G', 'United States', 'Commercial',
    r'^NBC News (NOW|Now)', r'Local')
add('TRTWorld.tr', 'TRT World', 'G', 'Türkiye', 'State broadcaster (TRT)',
    r'^TRT World')
add('RT.com', 'RT', 'G', 'Russia', 'State-funded',
    r'^RT (HD|DE|Arabic|France|en Espanol|India|\()|^RT$',
    r'RTHK|RTP|RTL|RTI|RTS|RTV',
    [(r'^RT DE', 'German'), (r'^RT Arabic', 'Arabic'),
     (r'^RT France', 'French'), (r'^RT en Espanol', 'Spanish'),
     (r'^RT India', 'English (India)')])
add('CNA.sg', 'CNA', 'G', 'Singapore', 'State-owned (Mediacorp)',
    r'^CNA \((Singapore|1080p)\)|^CNA International|^CNA$', r'Albania|Romania')
add('WION.in', 'WION', 'G', 'India', 'Commercial (Essel/Zee)',
    r'^WION')
add('i24NEWS.il', 'i24NEWS', 'G', 'Israel', 'Commercial',
    r'^i24 ?NEWS', r'Radio',
    [(r'English|English World', 'English'), (r'French', 'French'),
     (r'Arabic', 'Arabic'), (r'Hebrew', 'Hebrew')])

# --- 2. REGIONAL -----------------------------------------------------------
add('CCTV13.cn', 'CCTV-13 News', 'R', 'China', 'State broadcaster (CCTV/CMG)',
    r'^CCTV-13', None, None, 'Chinese')
add('PhoenixInfoNews.hk', 'Phoenix InfoNews', 'R', 'Hong Kong, China', 'Commercial (Phoenix TV)',
    r'^Phoenix InfoNews', None, None, 'Chinese')
add('Tagesschau24.de', 'tagesschau24', 'R', 'Germany', 'Public broadcaster (ARD)',
    r'^tagesschau24', None, None, 'German')
add('WELT.de', 'WELT', 'R', 'Germany', 'Commercial (Axel Springer)',
    r'^WELT$|^Welt$', None, None, 'German')
add('n-tv.de', 'n-tv', 'R', 'Germany', 'Commercial (RTL Group)',
    r'^n-tv', None, None, 'German')
add('Phoenix.de', 'phoenix', 'R', 'Germany', 'Public (ARD + ZDF joint)',
    r'^phoenix \(', None, None, 'German')
add('Franceinfo.fr', 'Franceinfo', 'R', 'France', 'Public (France Televisions / Radio France)',
    r'^franceinfo|^France Info', None, None, 'French')
add('LCI.fr', 'LCI', 'R', 'France', 'Commercial (TF1 Group)',
    r'^LCI', None, None, 'French')
add('BFMTV.fr', 'BFMTV', 'R', 'France', 'Commercial (Altice)',
    r'^BFM ?TV$|^BFMTV', None, None, 'French')
add('CNews.fr', 'CNews', 'R', 'France', 'Commercial (Canal+ Group)',
    r'^CNews \(', r'Bharat|PRIME', None, 'French')
add('RaiNews24.it', 'Rai News 24', 'R', 'Italy', 'Public broadcaster (RAI)',
    r'^Rai ?News ?24', None, None, 'Italian')
add('TGCom24.it', 'TGCom24', 'R', 'Italy', 'Commercial (Mediaset)',
    r'^TGCom ?24', None, None, 'Italian')
add('RTVE24h.es', 'RTVE 24h', 'R', 'Spain', 'Public broadcaster (RTVE)',
    r'^24 Horas \(Spain\)|^24h$', None, None, 'Spanish')
add('SICNoticias.pt', 'SIC Noticias', 'R', 'Portugal', 'Commercial (Impresa)',
    r'^SIC Not', None, None, 'Portuguese')
add('CNNPortugal.pt', 'CNN Portugal', 'R', 'Portugal', 'Commercial (Media Capital)',
    r'^CNN Portugal', None, None, 'Portuguese')
add('GBNews.uk', 'GB News', 'R', 'United Kingdom', 'Commercial',
    r'^GB News')
add('Newsmax.us', 'Newsmax', 'R', 'United States', 'Commercial',
    r'^Newsmax')
add('ScrippsNews.us', 'Scripps News', 'R', 'United States', 'Commercial (E.W. Scripps)',
    r'^Scripps News')
add('LiveNOW.us', 'LiveNOW from FOX', 'R', 'United States', 'Commercial (Fox)',
    r'^LiveNOW from FOX')
add('Russia24.ru', 'Russia 24', 'R', 'Russia', 'State broadcaster (VGTRK)',
    r'^Russia ?-?24', None, None, 'Russian')
add('Mir24.ru', 'Mir 24', 'R', 'CIS / Russia', 'Interstate broadcaster (MIR)',
    r'^Mir ?24', None, None, 'Russian')
add('CBCNews.ca', 'CBC News', 'R', 'Canada', 'Public broadcaster (CBC)',
    r'^CBC News$|^CBC News Network', r'CBC News (BC|Calgary|Edmonton|Manitoba|New Brunswick|Newfoundland|North|Nova Scotia|Ottawa|PEI|Quebec|Saskatchewan|Toronto|Windsor)')
add('CTVNews.ca', 'CTV News', 'R', 'Canada', 'Commercial (Bell Media)',
    r'^CTV News')
add('GlobalNews.ca', 'Global News', 'R', 'Canada', 'Commercial (Corus)',
    r'^Global News National')
add('CP24.ca', 'CP24', 'R', 'Canada', 'Commercial (Bell Media)',
    r'^CP24')
add('ICIRDI.ca', 'ICI RDI', 'R', 'Canada', 'Public broadcaster (Radio-Canada)',
    r'^Ici RDI|^ICI RDI', None, None, 'French')
add('LCN.ca', 'LCN', 'R', 'Canada', 'Commercial (TVA Group)',
    r'^LCN', None, None, 'French')
add('DDNews.in', 'DD News', 'R', 'India', 'Public broadcaster (Prasar Bharati)',
    r'^DD News', None, None, 'Hindi')
add('NDTV.in', 'NDTV 24x7', 'R', 'India', 'Commercial',
    r'^NDTV 24x7|^NDTV \(', r'India|Profit|Rajasthan|Madhya|Marathi')
add('TimesNow.in', 'Times Now', 'R', 'India', 'Commercial (Times Group)',
    r'^Times Now$|^Times Now \(', r'Navbharat|Mirror')
add('IndiaToday.in', 'India Today', 'R', 'India', 'Commercial (Living Media)',
    r'^India Today')
add('News18India.in', 'News18 India', 'R', 'India', 'Commercial (Network18)',
    r'^News18 India')
add('ABPNews.in', 'ABP News', 'R', 'India', 'Commercial (ABP Group)',
    r'^ABP News')
add('AajTak.in', 'Aaj Tak', 'R', 'India', 'Commercial (TV Today)',
    r'^Aaj Tak', None, None, 'Hindi')
add('MirrorNow.in', 'Mirror Now', 'R', 'India', 'Commercial (Times Group)',
    r'^Mirror Now')
add('AsianetNews.in', 'Asianet News', 'R', 'India', 'Commercial (Jain)',
    r'^Asianet News$', None, None, 'Malayalam')
add('IndiaTV.in', 'India TV', 'R', 'India', 'Commercial',
    r'^India TV$|^India TV \(', None, None, 'Hindi')
add('ZeeNews.in', 'Zee News', 'R', 'India', 'Commercial (Zee)',
    r'^Zee News$|^Zee News \(', None, None, 'Hindi')
add('RepublicTV.in', 'Republic TV', 'R', 'India', 'Commercial (ARG Outlier)',
    r'^Republic TV', None, None, 'English')
add('NewsNation.in', 'News Nation', 'R', 'India', 'Commercial',
    r'^News Nation$|^News Nation \(', None, None, 'Hindi')
add('NDTVIndia.in', 'NDTV India', 'R', 'India', 'Commercial',
    r'^NDTV India', None, None, 'Hindi')
add('GloboNews.br', 'GloboNews', 'R', 'Brazil', 'Commercial (Grupo Globo)',
    r'^GloboNews', None, None, 'Portuguese')
add('BandNews.br', 'BandNews', 'R', 'Brazil', 'Commercial (Bandeirantes)',
    r'^BandNews', None, None, 'Portuguese')
add('RecordNews.br', 'Record News', 'R', 'Brazil', 'Commercial (Record)',
    r'^Record News|Pluto TV Record News', None, None, 'Portuguese')
add('JovemPanNews.br', 'Jovem Pan News', 'R', 'Brazil', 'Commercial (Jovem Pan)',
    r'^Jovem Pan News', None, None, 'Portuguese')
add('TVSenado.br', 'TV Senado', 'R', 'Brazil', 'Legislative / public',
    r'^TV Senado', None, None, 'Portuguese')
add('SBTNews.br', 'SBT News', 'R', 'Brazil', 'Commercial (SBT)',
    r'^SBT News', None, None, 'Portuguese')
add('Arirang.kr', 'Arirang TV', 'R', 'South Korea', 'Public international broadcaster',
    r'^Arirang', None, None, 'English')
add('YTN.kr', 'YTN', 'R', 'South Korea', 'Commercial (news-only network)',
    r'^YTN$|^YTN \(', None, None, 'Korean')
add('TVChosun.kr', 'TV Chosun', 'R', 'South Korea', 'Commercial (Chosun Media)',
    r'^TV Chosun \(', None, None, 'Korean')
add('ChannelA.kr', 'Channel A', 'R', 'South Korea', 'Commercial (Dong-A Ilbo)',
    r'^Channel A($| \[)', None, None, 'Korean')
add('KTV.kr', 'KTV', 'R', 'South Korea', 'State (Korea Policy Broadcasting)',
    r'^KTV \(South Korea\)', None, None, 'Korean')
add('SBSNews.kr', 'SBS News', 'R', 'South Korea', 'Commercial (SBS)',
    r'^SBS (No\.1|News)', None, None, 'Korean')
add('MBNNews.kr', 'MBN News', 'R', 'South Korea', 'Commercial (Maeil Broadcasting)',
    r'^MBN (뉴스|News)', None, None, 'Korean')
add('JTBCNews.kr', 'JTBC News', 'R', 'South Korea', 'Commercial (JoongAng Group)',
    r'^JTBC (뉴스|News)', None, None, 'Korean')
add('YonhapTV.kr', 'Yonhap News TV', 'R', 'South Korea', 'News agency (Yonhap)',
    r'^(연합뉴스TV|Yonhap News TV)', None, None, 'Korean')
add('MNBWorld.mn', 'MNB World', 'R', 'Mongolia', 'Public broadcaster (MNB)',
    r'^MNB World')
add('MNB.mn', 'MNB', 'R', 'Mongolia', 'Public broadcaster (MNB)',
    r'^MNB$|^MNB \(|^MNB2', r'World|Sport', None, 'Mongolian')
add('UBS.mn', 'UBS', 'R', 'Mongolia', 'Commercial (UBS)',
    r'^UBS', None, None, 'Mongolian')
add('TV5.mn', 'TV5 Mongolia', 'R', 'Mongolia', 'Commercial (TV5)',
    r'^TV5 Mongolia', None, None, 'Mongolian')
add('NHKGen.jp', 'NHK General TV', 'R', 'Japan', 'Public broadcaster (NHK)',
    r'^NHK General TV', None, None, 'Japanese')
add('ABCNewsAU.au', 'ABC News (Australia)', 'R', 'Australia', 'Public broadcaster (ABC)',
    r'^ABC News \(Australia\)|^ABC News \(720p\)', uinclude=r'abc-news-dmd')
add('SkyNewsAU.au', 'Sky News Australia', 'R', 'Australia', 'Commercial (News Corp)',
    r'^Sky News Extra')
add('SRFinfo.ch', 'SRF info', 'R', 'Switzerland', 'Public broadcaster (SRG SSR)',
    r'^SRF info', None, None, 'German')
add('RTSinfo.ch', 'RTS Info', 'R', 'Switzerland', 'Public broadcaster (SRG SSR)',
    r'^RTS Info', None, None, 'French')
add('ORF.at', 'ORF', 'R', 'Austria', 'Public broadcaster (ORF)',
    r'^ORF (1|2|III)\b', None, None, 'German')
add('CT24.cz', 'CT24', 'R', 'Czechia', 'Public broadcaster (Ceska televize)',
    r'^CT ?24$|^CT24 \(|^.{1,2}T24 \(', None, None, 'Czech')
add('RTENews.ie', 'RTE News', 'R', 'Ireland', 'Public broadcaster (RTE)',
    r'^RT[EÉ] News', None, None, 'English')
add('TVPInfo.pl', 'TVP Info', 'R', 'Poland', 'Public broadcaster (TVP)',
    r'^TVP Info', None, None, 'Polish')
add('TVN24.pl', 'TVN24', 'R', 'Poland', 'Commercial (Warner Bros. Discovery)',
    r'^TVN24', None, None, 'Polish')
add('PolsatNews.pl', 'Polsat News', 'R', 'Poland', 'Commercial (Polsat)',
    r'^Polsat News \(', None, None, 'Polish')
add('ERTNews.gr', 'ERT News', 'R', 'Greece', 'Public broadcaster (ERT)',
    r'^ERT News', None, None, 'Greek')
add('Digi24.ro', 'Digi 24', 'R', 'Romania', 'Commercial (Digi)',
    r'^Digi ?24', None, None, 'Romanian')
add('M1.hu', 'M1', 'R', 'Hungary', 'Public broadcaster (MTVA)',
    r'^M1 \(Hungary\)', None, None, 'Hungarian')
add('TRTHaber.tr', 'TRT Haber', 'R', 'Türkiye', 'State broadcaster (TRT)',
    r'^TRT Haber', None, None, 'Turkish')
add('TRTArabi.tr', 'TRT Arabi', 'R', 'Türkiye', 'State broadcaster (TRT)',
    r'^TRT Arabi', None, None, 'Arabic')
add('CNNTurk.tr', 'CNN Türk', 'R', 'Türkiye', 'Commercial (Doğuş)',
    r'^CNN Turk', None, None, 'Turkish')
add('Haberturk.tr', 'Habertürk', 'R', 'Türkiye', 'Commercial (Ciner)',
    r'^Haberturk', None, None, 'Turkish')
add('NTV.tr', 'NTV', 'R', 'Türkiye', 'Commercial (Doğuş)',
    r'^ntv \(720p\)|^NTV \(Turkey\)', r'Telugu|India', None, 'Turkish')
add('AHaber.tr', 'A Haber', 'R', 'Türkiye', 'Commercial (Turkuvaz)',
    r'^A Haber', None, None, 'Turkish')
add('HaberGlobal.tr', 'Haber Global', 'R', 'Türkiye', 'Commercial',
    r'^Haber Global', None, None, 'Turkish')
add('AlArabiya.ae', 'Al Arabiya', 'R', 'Saudi Arabia', 'Commercial (MBC Group)',
    r'^Al Arabiya$|^Al Arabiya \(1080p\)|^Al Arabiya English$', r'Business|Programs',
    [(r'English', 'English'), (r'^Al Arabiya', 'Arabic')], 'Arabic')
add('AlHadath.ae', 'Al Hadath', 'R', 'Saudi Arabia', 'Commercial (MBC Group)',
    r'^Al Hadath', None, None, 'Arabic')
add('AlEkhbariya.sa', 'Al Ekhbariya', 'R', 'Saudi Arabia', 'State broadcaster (SRT)',
    r'^Al Ekhbariya', None, None, 'Arabic')
add('Asharq.sa', 'Asharq News', 'R', 'Saudi Arabia', 'Commercial (SRMG)',
    r'^Asharq News', None, None, 'Arabic')
add('SkyNewsArabia.ae', 'Sky News Arabia', 'R', 'United Arab Emirates', 'Commercial JV (Sky/ADMIC)',
    r'^Sky News Arabia', r'Vertical', None, 'Arabic')
add('AlMashhad.ae', 'Al Mashhad', 'R', 'United Arab Emirates', 'Commercial',
    r'^Al Mashhad', None, None, 'Arabic')
add('TVBSNews.tw', 'TVBS News', 'R', 'Taiwan, China', 'Commercial (TVBS)',
    r'^TVBS', None, None, 'Chinese')
add('SETNews.tw', 'SET News', 'R', 'Taiwan, China', 'Commercial (SET)',
    r'^SET News', None, None, 'Chinese')
add('TTVNews.tw', 'TTV News', 'R', 'Taiwan, China', 'Commercial (TTV)',
    r'^TTV News', None, None, 'Chinese')
add('CTSNews.tw', 'CTS News', 'R', 'Taiwan, China', 'Public-ish (Taiwan Broadcasting)',
    r'^CTS News', None, None, 'Chinese')
add('EBCNews.tw', 'EBC News', 'R', 'Taiwan, China', 'Commercial (EBC)',
    r'^EBC News', None, None, 'Chinese')
add('FTV.tw', 'FTV', 'R', 'Taiwan, China', 'Commercial (Formosa TV)',
    r'^FTV (\(Taiwan\)|Taiwan)', r'FTV One', None, 'Chinese')
add('RTHK31.hk', 'RTHK TV 31', 'R', 'Hong Kong, China', 'Public broadcaster (RTHK)',
    r'^RTHK TV 31', None, None, 'Chinese')
add('RTHK35.hk', 'RTHK TV 35', 'R', 'Hong Kong, China', 'Public broadcaster (RTHK)',
    r'^RTHK TV 35', None, None, 'Chinese')
add('HOYInfo.hk', 'HOY Infotainment', 'R', 'Hong Kong, China', 'Commercial (i-CABLE/HOY)',
    r'^HOY Infotainment', None, None, 'Chinese')
add('TDMInfo.mo', 'TDM Information', 'R', 'Macao, China', 'Public broadcaster (TDM)',
    r'^TDM Information', None, None, 'Chinese')
add('MetroTV.id', 'Metro TV', 'R', 'Indonesia', 'Commercial (Media Group)',
    r'^Metro TV \(Indonesia\)', None, None, 'Indonesian')
add('KompasTV.id', 'Kompas TV', 'R', 'Indonesia', 'Commercial (Kompas Gramedia)',
    r'^Kompas TV', None, None, 'Indonesian')
add('CNNIndonesia.id', 'CNN Indonesia', 'R', 'Indonesia', 'Commercial (Trans Media)',
    r'^CNN Indonesia', None, None, 'Indonesian')
add('BeritaSatu.id', 'BeritaSatu', 'R', 'Indonesia', 'Commercial (Lippo)',
    r'^BeritaSatu', None, None, 'Indonesian')
add('TVOne.id', 'TV One', 'R', 'Indonesia', 'Commercial (Viva)',
    r'^TV One \(576p\)', None, None, 'Indonesian')
add('NationTV.th', 'Nation TV', 'R', 'Thailand', 'Commercial (Nation Group)',
    r'^Nation TV', r'Marathi', None, 'Thai')
add('TopNews.th', 'Top News', 'R', 'Thailand', 'Commercial',
    r'^Top News \(720p\)', r'Marathi', None, 'Thai')
add('News1.th', 'News1', 'R', 'Thailand', 'Commercial',
    r'^News1 \(', r'News12|News18|News9', None, 'Thai')
add('ThaiPBS.th', 'Thai PBS', 'R', 'Thailand', 'Public broadcaster (Thai PBS)',
    r'^Thai PBS', None, None, 'Thai')
add('Thairath.th', 'Thairath TV', 'R', 'Thailand', 'Commercial (Thairath Group)',
    r'^Thairath TV', None, None, 'Thai')
add('TNN16.th', 'TNN 16', 'R', 'Thailand', 'Commercial (Thai News Network)',
    r'^TNN ?16', None, None, 'Thai')
add('JKN18.th', 'JKN 18', 'R', 'Thailand', 'Commercial (JKN Global)',
    r'^JKN ?18', None, None, 'Thai')
add('MCOTHD.th', 'MCOT HD', 'R', 'Thailand', 'State-owned (MCOT)',
    r'^MCOT HD', None, None, 'Thai')
add('NBT2.th', 'NBT 2 HD', 'R', 'Thailand', 'State (National Broadcasting Services)',
    r'^NBT ?2 HD', None, None, 'Thai')
add('CH7.th', 'Channel 7', 'R', 'Thailand', 'Commercial (Channel 7)',
    r'^Channel 7 \(Thailand\)', None, None, 'Thai')
add('CH3.th', 'Channel 3', 'R', 'Thailand', 'Commercial (BEC World)',
    r'^3HD', r'Bhangra|Punjabi', None, 'Thai')
add('Amarin.th', 'Amarin TV', 'R', 'Thailand', 'Commercial (Amarin Group)',
    r'^Amarin TV', None, None, 'Thai')
add('TVRIWorld.id', 'TVRI World', 'R', 'Indonesia', 'State broadcaster (TVRI)',
    r'^TVRI World')
add('BeritaRTM.my', 'Berita RTM', 'R', 'Malaysia', 'Public broadcaster (RTM)',
    r'^Berita RTM', None, None, 'Malay')
add('Channel5.sg', 'Channel 5', 'R', 'Singapore', 'State-owned (Mediacorp)',
    r'^Channel 5 \(Singapore\)')
add('Channel8.sg', 'Channel 8', 'R', 'Singapore', 'State-owned (Mediacorp)',
    r'^Channel 8 \(Singapore\)', None, None, 'Chinese')
add('Abante.ph', 'Abante TV', 'R', 'Philippines', 'Commercial (Abante)',
    r'^Abante TV', None, None, 'Filipino')
add('SMNI.ph', 'SMNI', 'R', 'Philippines', 'Commercial (SMNI)',
    r'^SMNI', None, None, 'Filipino')
add('Milenio.mx', 'Milenio Televisión', 'R', 'Mexico', 'Commercial (Grupo Milenio)',
    r'^Milenio Tel', None, None, 'Spanish')
add('Canal26.ar', 'Canal 26', 'R', 'Argentina', 'Commercial',
    r'^Canal 26 \(Argentina\)', None, None, 'Spanish')
add('RCNNoticias.co', 'RCN Noticias', 'R', 'Colombia', 'Commercial (RCN)',
    r'^RCN Noticias', None, None, 'Spanish')
add('TVPeru.pe', 'TV Peru Noticias', 'R', 'Peru', 'State broadcaster (IRTP)',
    r'^TV Peru Noticias', None, None, 'Spanish')
add('TV2News.dk', 'TV 2 News', 'R', 'Denmark', 'Commercial (TV 2 Denmark)',
    r'^TV ?2 News', None, None, 'Danish')
add('Africanews.af', 'Africanews', 'R', 'Africa (pan-regional)', 'Commercial (Euronews NBC)',
    r'^Africanews')
add('SABCNews.za', 'SABC News', 'R', 'South Africa', 'Public broadcaster (SABC)',
    r'^SABC News')
add('ChannelsTV.ng', 'Channels TV', 'R', 'Nigeria', 'Commercial',
    r'^Channels TV')
add('NewsCentral.ng', 'News Central', 'R', 'Nigeria', 'Commercial',
    r'^News Central', None, None, 'English')
add('Silverbird.ng', 'Silverbird News 24', 'R', 'Nigeria', 'Commercial',
    r'^Silverbird News', None, None, 'English')
add('AlGhadTV.eg', 'Al Ghad TV', 'R', 'Egypt', 'Commercial',
    r'^Al Ghad TV', None, None, 'Arabic')

add('2M.ma', '2M', 'R', 'Morocco', 'Public broadcaster (2M)',
    r'^2M$', None, None, 'Arabic')
add('Medi1TV.ma', 'Medi1TV', 'R', 'Morocco', 'Commercial',
    r'^Medi ?1TV Arabic', None, None, 'Arabic')
add('AL24.dz', 'AL24 News', 'R', 'Algeria', 'State-funded',
    r'^AL24', None, None, 'Arabic')
add('Ennahar.dz', 'Ennahar TV', 'R', 'Algeria', 'Commercial',
    r'^Ennahar TV', None, None, 'Arabic')
add('CRTV.cm', 'CRTV News', 'R', 'Cameroon', 'State broadcaster (CRTV)',
    r'^CRTV News', None, None, 'French')
add('ARYNews.pk', 'ARY News', 'R', 'Pakistan', 'Commercial',
    r'^ARY News', None, None, 'Urdu')
add('DunyaNews.pk', 'Dunya News', 'R', 'Pakistan', 'Commercial',
    r'^Dunya News$|^Dunya News \(720p\)', None, None, 'Urdu')
add('KTNNews.ke', 'KTN News', 'R', 'Kenya', 'Commercial (Standard Group)',
    r'^KTN News', None, None, 'English')

# --- 3. BUSINESS -----------------------------------------------------------
add('Bloomberg.us', 'Bloomberg', 'B', 'United States', 'Commercial (Bloomberg L.P.)',
    r'^Bloomberg (Television|TV|TV\+|Originals)', r'HT|Radio|Live Event|Politics')
add('CNBC.us', 'CNBC', 'B', 'United States', 'Commercial (NBCUniversal)',
    r'^CNBC$|^CNBC \((1080p|720p)\)|^CNBC UK|^CNBC Europe', r'Arabiya|Awaaz|Bajar|Bazaar|TV18|Indonesia|Mongolia|e\b')
add('FoxBusiness.us', 'Fox Business', 'B', 'United States', 'Commercial',
    r'^Fox Business')
add('CNBCArabiya.ae', 'CNBC Arabiya', 'B', 'United Arab Emirates', 'Commercial JV',
    r'^CNBC Arabiya', None, None, 'Arabic')
add('CNBCTV18.in', 'CNBC-TV18', 'B', 'India', 'Commercial JV (Network18)',
    r'^CNBC TV18', r'Prime')
add('CNBCAwaaz.in', 'CNBC Awaaz', 'B', 'India', 'Commercial JV (Network18)',
    r'^CNBC Awaaz', None, None, 'Hindi')
add('CNBCIndonesia.id', 'CNBC Indonesia', 'B', 'Indonesia', 'Commercial JV (Trans Media)',
    r'^CNBC Indonesia', None, None, 'Indonesian')
add('CNBCe.tr', 'CNBC-e', 'B', 'Türkiye', 'Commercial (Doğuş)',
    r'^CNBC-e', None, None, 'Turkish')
add('BloombergHT.tr', 'Bloomberg HT', 'B', 'Türkiye', 'Commercial JV',
    r'^Bloomberg HT', None, None, 'Turkish')
add('BFMBusiness.fr', 'BFM Business', 'B', 'France', 'Commercial (Altice)',
    r'^BFM Business', None, None, 'French')
add('Sole24Ore.it', 'Il Sole 24 Ore TV', 'B', 'Italy', 'Commercial (Il Sole 24 Ore)',
    r'^(Il Sole ?24 ?Ore|Il Sole24Ore)', None, None, 'Italian')
add('ClassCNBC.it', 'Class CNBC', 'B', 'Italy', 'Commercial JV',
    r'^Class CNBC', None, None, 'Italian')
add('ZeeBusiness.in', 'Zee Business', 'B', 'India', 'Commercial (Zee)',
    r'^Zee Business', None, None, 'Hindi')
add('TimesBrasilCNBC.br', 'Times Brasil | CNBC', 'B', 'Brazil', 'Commercial JV',
    r'^Times Brasil', None, None, 'Portuguese')
add('YahooFinance.us', 'Yahoo Finance', 'B', 'United States', 'Commercial (Yahoo)',
    r'^Yahoo Finance')
add('AlArabiyaBusiness.ae', 'Al Arabiya Business', 'B', 'Saudi Arabia', 'Commercial (MBC Group)',
    r'^Al Arabiya Business', None, None, 'Arabic')
add('BusinessInsider.us', 'Business Insider', 'B', 'United States', 'Commercial (Axel Springer)',
    r'^Business Insider')

CAT_NAME = {'G': '全球影响力', 'R': '地区影响力', 'B': '财经影响力'}

# ---------------------------------------------------------------- build
def build(entries, verify=None):
    verify = verify or {}
    used = set()
    channels = []
    for media in M:
        cands = []
        for i, e in enumerate(entries):
            nm = e['name']
            if not re.search(media['match'], nm, re.I):
                continue
            if media['exclude'] and re.search(media['exclude'], nm, re.I):
                continue
            if e['url'] in used:
                continue
            if media.get('uinclude') and not re.search(media['uinclude'], e['url'], re.I):
                continue
            if media.get('uexclude') and re.search(media['uexclude'], e['url'], re.I):
                continue
            low = e['url'].lower()
            if '.mpd' in low:
                continue
            # session-tokenised Pluto stitchers are IP-bound and expire -> useless offline
            if 'ipv4.pluto.tv' in low or 'service-stitcher.clusters.pluto.tv' in low or 'jwt=' in low:
                continue
            cands.append((e, i))
        if not cands:
            channels.append(dict(media, lines=[]))
            continue
        cands.sort(key=lambda t: score(t[0], t[1]))
        # choose primary logo: first candidate that has one
        logo = ''
        for e, _ in cands:
            if e['attrs'].get('tvg-logo'):
                logo = e['attrs']['tvg-logo']
                break
        # group by language
        groups = OrderedDict()
        for e, _ in cands:
            lab = classify(e['name'], media['vmap'], media['default_lang'])
            groups.setdefault(lab, []).append(e)
        lines = []
        for lab in sorted(groups, key=lang_key):
            for e in groups[lab][:media['cap']]:
                if e['url'] in used:
                    continue
                used.add(e['url'])
                tags = []
                gm = re.search(r'\[(Geo-blocked|Not 24/7)\]', e['name'])
                if gm:
                    tags.append(gm.group(1))
                st = verify.get(e['url'], 'unknown')
                if st == 'gone':
                    tags.append('Unverified')
                elif st == 'blocked' and 'Geo-blocked' not in tags:
                    tags.append('Geo-blocked')
                if len(lines) >= 18:
                    continue
                lines.append(dict(lang=lab, url=e['url'], src=e['src'],
                                  logo=e['attrs'].get('tvg-logo', ''), tags=tags))
        channels.append(dict(media, lines=lines, logo=logo))
    return channels

def m3u(channels):
    out = ['#EXTM3U']
    for ch in channels:
        if not ch['lines']:
            continue
        for ln in ch['lines']:
            attrs = [f'tvg-id="{ch["id"]}"', f'tvg-name="{ch["name"]}"']
            if ch['logo']:
                attrs.append(f'tvg-logo="{ch["logo"]}"')
            attrs.append(f'group-title="{CAT_NAME[ch["cat"]]}"')
            disp = f'{ch["name"]} ({ln["lang"]})'
            if ln['tags']:
                disp += ' [' + '] ['.join(ln['tags']) + ']'
            out.append('#EXTINF:-1 ' + ' '.join(attrs) + ',' + disp)
            out.append(ln['url'])
    return '\n'.join(out) + '\n'

def main():
    entries = parse_all()
    verify = {}
    if os.path.exists(VERIFY):
        verify = json.load(open(VERIFY))
    chs = build(entries, verify)
    open(OUT, 'w', encoding='utf-8').write(m3u(chs))
    # stats + report data
    stats = {'channels': 0, 'lines': 0, 'by_cat': {}, 'no_lines': [], 'unverified': 0}
    for ch in chs:
        if ch['lines']:
            stats['channels'] += 1
            stats['lines'] += len(ch['lines'])
            stats['by_cat'][ch['cat']] = stats['by_cat'].get(ch['cat'], 0) + 1
            stats['unverified'] += sum(1 for l in ch['lines'] if 'Unverified' in l['tags'])
        else:
            stats['no_lines'].append((ch['name'], ch['country'], ch['org']))
    json.dump(stats, open(os.path.join(ROOT, 'stats.json'), 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(stats, ensure_ascii=False, indent=1))

if __name__ == '__main__':
    main()
