import json, re, sys
from pathlib import Path
import mwparserfromhell as mw

JOB = Path('runs/backlog-q9778-electronic-music-20261225-a1')
SRC = JOB / 'assembly' / 'draft.wiki'
OUTDIR = JOB / 'assembly-clean'
OUTDIR.mkdir(exist_ok=False)
ARCHIVE_RE = re.compile(r'(?i)(?:https?:)?//(?:[a-z0-9-]+\.)*(?:archive\.(?:org|today|is|fo|ph|li|md|vn|rubicon-foundation\.org)|ghostarchive\.org|webcitation\.org)(?::\d+)?(?=[/?#\s"\'<>\[\]{}|]|$)')
WRAPPER = re.compile(r'(?:https?:)?//(?:web\.archive\.org/web/|archive\.(?:today|is|ph)/)\d{8,14}(?:[a-z]+_)?/(https?://[^\s<>\[\]{}|]+)$', re.I)
WEBCIT = re.compile(r'(?:https?:)?//(?:www\.)?webcitation\.org/[^?]+\?url=([^&\s]+)$', re.I)

def original_from_archive(url: str) -> str:
    u = url.strip()
    m = WRAPPER.fullmatch(u)
    if m and not ARCHIVE_RE.search(m.group(1)):
        return m.group(1)
    m = WEBCIT.fullmatch(u)
    if m:
        from urllib.parse import unquote
        orig = unquote(m.group(1))
        if orig.startswith(('http://','https://')):
            return orig
    return ''

def is_archive(url: str) -> bool:
    return bool(ARCHIVE_RE.search(url or ''))

def norm_name(name: str) -> str:
    n = str(name).strip().replace('_',' ')
    n = re.sub(r'^(?:endrika|template)\s*:\s*', '', n, flags=re.I)
    return n.casefold()

CITATION_NAMES = {'citation','cite web','cite book','cite news','cite journal','cite magazine','cite patent'}

log = {'templates': {}, 'archives_removed': [], 'notes': []}

def note(kind, val=''):
    log['templates'][kind] = log['templates'].get(kind,0)+1
    if kind == 'archive_clean':
        log['archives_removed'].append(val[:300])

def convert_harv(t, paren):
    authors=[]; year=''; page=None; page_prefix='p.'; loc=''
    for p in t.params:
        name=str(p.name).strip()
        val=str(p.value).strip().replace('&nbsp;',' ')
        if (not p.showkey) or name.isdigit():
            if not year and re.fullmatch(r'\d{4}[a-z]?(?:\s*[–—-]\s*\d{4}[a-z]?)?', val):
                year=val
            elif val:
                authors.append(val)
        else:
            key=name.replace('_','-').lower()
            if key=='ref':
                continue
            if key in ('p','page'):
                page=val; page_prefix='p.'
            elif key in ('pp',):
                page=val; page_prefix='pp.'
            elif key in ('pages',):
                page=val; page_prefix='pp.' if any(c in val for c in '–-,') or 'and' in val else 'p.'
            elif key in ('loc',):
                loc=val
    author_text=''
    if len(authors)==1: author_text=authors[0]
    elif len(authors)==2: author_text=authors[0]+' & '+authors[1]
    elif len(authors)>2: author_text=', '.join(authors[:-1])+' & '+authors[-1]
    base=' '.join(x for x in [author_text, year] if x)
    if page and 'tsy voamarika' not in page:
        base += f', {page_prefix} {page}'
    elif page and 'tsy voamarika' in page:
        base += f', {page_prefix} {page}'
    if loc:
        if re.fullmatch(r'\d+', loc):
            base += f', p. {loc}'
        else:
            base += f', {loc}'
    return f'({base})' if paren else base

def handle_template(t):
    name=norm_name(t.name)
    # Already-present local citation templates: clean archive params later in separate pass
    if name in ('webarchive','webarchive'):
        note('webarchive_removed')
        return ''
    if name == 'wikicite':
        note('wikicite_converted')
        try:
            ref = t.get('reference').value
            return str(ref)
        except Exception:
            return ''
    if name in ('harvnb','sfn'):
        note(name+'_converted')
        return convert_harv(t, paren=(name=='sfn'))
    if name in ('harvid','anchor'):
        note(name+'_removed')
        return ''
    if name == 'page needed':
        note('page_needed_converted')
        return '[tsy voamarika]'
    if name == 'em':
        note('em_converted')
        try:
            return "''"+str(t.get(1).value)+"''"
        except Exception:
            return ''
    if name == 'doi':
        note('doi_converted')
        try: return 'doi:'+str(t.get(1).value)
        except Exception: return ''
    if name in ('jstor',):
        note('jstor_converted')
        try: return 'JSTOR '+str(t.get(1).value)
        except Exception: return ''
    if name in ('discogs release',):
        note('discogs_converted')
        vals=[]
        for p in t.params:
            vals.append(str(p.value).strip())
        if len(vals)>=2:
            return f"{vals[1]} (Discogs, release {vals[0]})"
        return 'Discogs'
    if name in ('allmusic',):
        note('allmusic_placeholder')
        return 'ALLMUSICPLACEHOLDER'
    if name == 'cite magazine':
        note('cite_magazine_to_citation')
        t.name='citation'
        return None
    if name == 'cite patent':
        note('cite_patent_converted')
        d={}
        for p in t.params:
            d[str(p.name).strip().lower()]=str(p.value).strip()
        country=d.get('country','US')
        number=d.get('number','')
        title=d.get('title','')
        inventor=d.get('inventor','')
        fdate=d.get('fdate','')
        gdate=d.get('gdate','')
        parts=[f"US patent {number}" if number else "US patent"]
        if title: parts[0]+=f": {title}"
        if inventor: parts.append(inventor)
        if fdate: parts.append(f"filed {fdate}")
        if gdate: parts.append(f"granted {gdate}")
        return ', '.join(parts)+'.'
    return None

def walk_templates(code):
    for node in list(code.nodes):
        if isinstance(node, mw.nodes.Template):
            for p in list(node.params):
                if isinstance(p.value, mw.wikicode.Wikicode):
                    walk_templates(p.value)
            repl=handle_template(node)
            if repl is not None:
                code.replace(node, repl)
            continue
        if isinstance(node, mw.nodes.Tag):
            if isinstance(node.contents, mw.wikicode.Wikicode):
                walk_templates(node.contents)
            continue
        if isinstance(node, mw.nodes.Wikilink):
            if node.text is not None and isinstance(node.text, mw.wikicode.Wikicode):
                walk_templates(node.text)
            continue
        if hasattr(node,'contents') and isinstance(node.contents, mw.wikicode.Wikicode):
            walk_templates(node.contents)

def clean_ext_in_code(code):
    for node in list(code.nodes):
        if isinstance(node, mw.nodes.ExternalLink):
            url=str(node.url)
            if is_archive(url):
                orig=original_from_archive(url)
                if orig:
                    note('archive_clean', url)
                    node.url=orig
                elif node.title:
                    note('archive_clean', url)
                    code.replace(node, str(node.title))
                else:
                    note('archive_clean', url)
                    code.replace(node, '')
            continue
        if isinstance(node, mw.nodes.Template):
            for p in list(node.params):
                if isinstance(p.value, mw.wikicode.Wikicode):
                    clean_ext_in_code(p.value)
            continue
        if isinstance(node, mw.nodes.Tag):
            if isinstance(node.contents, mw.wikicode.Wikicode):
                clean_ext_in_code(node.contents)
            continue
        if isinstance(node, mw.nodes.Wikilink):
            if node.text is not None and isinstance(node.text, mw.wikicode.Wikicode):
                clean_ext_in_code(node.text)
            continue
        if hasattr(node,'contents') and isinstance(node.contents, mw.wikicode.Wikicode):
            clean_ext_in_code(node.contents)

def clean_citations(code):
    for node in list(code.nodes):
        if isinstance(node, mw.nodes.Template):
            # recurse first
            for p in list(node.params):
                if isinstance(p.value, mw.wikicode.Wikicode):
                    clean_citations(p.value)
            name=norm_name(node.name)
            if name in CITATION_NAMES:
                params=list(node.params)
                for p in params:
                    key=str(p.name).strip().replace('-','').replace('_','').lower()
                    val=str(p.value).strip()
                    if key in {'archiveurl','archivedate','urlaccess','urlstatus'}:
                        node.remove(p); note('archive_clean', key)
                    elif key in ('url','chapterurl','chapter-url'):
                        v=str(p.value).strip()
                        if 'ALLMUSICPLACEHOLDER' in v:
                            node.remove(p); note('allmusic_url_removed')
                        elif is_archive(v):
                            orig=original_from_archive(v)
                            if orig:
                                p.value=orig; note('archive_clean', v)
                            else:
                                node.remove(p); note("archive_clean", v)
                        elif v.startswith('http') and not is_archive(v):
                            pass
                    # clean archive external links inside any param value
                    if isinstance(p.value, mw.wikicode.Wikicode):
                        clean_ext_in_code(p.value)
                    s=str(p.value)
                    if 'ALLMUSICPLACEHOLDER' in s:
                        p.value=s.replace('ALLMUSICPLACEHOLDER','AllMusic')
                        note('allmusic_text')
                    if is_archive(s):
                        # bare archive URL in a parameter: if wrapper, replace; else strip URL text
                        orig=original_from_archive(s.strip())
                        if orig:
                            p.value=orig; note('archive_clean', s)
                        else:
                            # try remove bare archive url occurrences
                            p.value=re.sub(r'https?://[^\s|}\]]*(?:archive\.(?:org|today|is|fo|ph|li|md|vn)|ghostarchive\.org|webcitation\.org)[^\s|}\]]*', '', s)
                            note('archive_clean', s)
            continue
        if isinstance(node, mw.nodes.Tag):
            if isinstance(node.contents, mw.wikicode.Wikicode):
                clean_citations(node.contents)
            continue
        if isinstance(node, mw.nodes.Wikilink):
            if node.text is not None and isinstance(node.text, mw.wikicode.Wikicode):
                clean_citations(node.text)
            continue
        if hasattr(node,'contents') and isinstance(node.contents, mw.wikicode.Wikicode):
            clean_citations(node.contents)

text = SRC.read_text()
# pass 1: templates (webarchive removal, conversions)
for i in range(12):
    code=mw.parse(text)
    before=text
    walk_templates(code)
    text=str(code)
    if text==before:
        break
    # stop when no target templates remain? just repeat fixed 12 but break if unchanged
# pass 2: citation archive cleanup + external links
for i in range(6):
    code=mw.parse(text)
    before=text
    clean_citations(code)
    clean_ext_in_code(code)
    text=str(code)
    if text==before:
        break

# replace remaining AllMusic placeholder and reflist with native renderer
text=text.replace('ALLMUSICPLACEHOLDER','AllMusic')
text=re.sub(r'\{\{\s*[Rr]eflist(?:\s*\|[^{}]*)?\s*\}\}', '<references />', text)
# targeted textual cleanup for archive-specific labels/notes
targets = [
    " (ao amin' ny webcitation.org)",
    " (at webcitation.org)",
    " ([http://allmusic.com/explore/style/synth-pop-d18 arsiva] tamin' ny 10 Martsa 2011)",
    " ([https://allmusic.com/explore/style/synth-pop-d18 arsiva] tamin' ny 10 Martsa 2011)",
]
for t in targets:
    if t in text:
        text=text.replace(t,'')
        log['notes'].append('removed exact archive note: '+t)
# count remaining archive indicators
rem = {
 'archive_urls': sorted(set(re.findall(r'https?://[^\s\]}|]*(?:archive\.(?:org|today|is|fo|ph|li|md|vn)|ghostarchive\.org|webcitation\.org)[^\s\]}|]*', text, re.I))),
 'archive_fields': re.findall(r'(?i)\barchive(?:[ -]?url|[ -]?date)\s*=', text),
 'webarchive_templates': re.findall(r'\{\{\s*webarchive', text, re.I),
 'webcitation_mentions': re.findall(r'(?i)webcitation\.org', text),
 'arsiva_labels': re.findall(r'(?i)\barsiva\b', text),
}
log['remaining'] = {k:(len(v) if isinstance(v,list) else v) for k,v in rem.items()}
log['remaining_samples'] = {k:(v[:10] if isinstance(v,list) else v) for k,v in rem.items()}
(OUTDIR/'draft.wiki').write_text(text)
(OUTDIR/'cleanup-report.json').write_text(json.dumps(log, ensure_ascii=False, indent=2))
print(json.dumps(log, ensure_ascii=False, indent=2)[:6000])
