"""혜택체크: 구글 시트(매장·혜택 탭) 값 → 검사 → data.json
사용: python3 sheet_to_json.py stores.json benefits.json current_data.json out_dir [YYYY-MM-DD]
 - stores.json / benefits.json : 시트 값을 2차원 배열(첫 줄=헤더)로 저장한 것
 - current_data.json            : 저장소에 지금 올라가 있는 data.json (없으면 '-')
결과: out_dir/data.json, out_dir/report.json
"""
import json, re, sys, datetime
KINDS = {'행사', '적립', '카드', '통신사', '학생'}
STATUS = {'검수 대기', '승인', '반려'}
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')

def table(path):
    rows = json.load(open(path, encoding='utf-8'))
    head = [str(h).strip() for h in rows[0]]
    out = []
    for n, r in enumerate(rows[1:], start=2):
        r = list(r) + [''] * (len(head) - len(r))
        rec = {h: ('' if v is None else str(v).strip()) for h, v in zip(head, r)}
        if any(rec.values()):
            rec['_row'] = n
            out.append(rec)
    return out

def norm_date(v):
    if not v: return None
    v = v.replace('.', '-').replace('/', '-').split(' ')[0]
    p = v.split('-')
    if len(p) == 3 and all(x.isdigit() for x in p):
        v = f'{int(p[0]):04d}-{int(p[1]):02d}-{int(p[2]):02d}'
    try:
        if not DATE_RE.match(v): raise ValueError
        datetime.date.fromisoformat(v)
    except ValueError:
        raise ValueError(f'날짜 형식 오류: {v} (YYYY-MM-DD로 입력)')
    return v

def main(stores_p, benefits_p, current_p, out_dir, today=None):
    today = today or datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).date().isoformat()
    report = {'today': today, 'store_errors': [], 'approved': 0, 'skipped_approved': [], 'pending': [], 'rejected': 0, 'published': False, 'stop_reason': None}
    stores, ids = [], set()
    for r in table(stores_p):
        sid, name = r.get('매장ID', ''), r.get('매장', '')
        err = []
        if not re.fullmatch(r'[a-z0-9_]+', sid): err.append('매장ID는 영문 소문자·숫자·밑줄만')
        if sid in ids: err.append('매장ID 중복')
        if not name: err.append('매장 이름 없음')
        if err:
            report['store_errors'].append({'row': r['_row'], 'id': sid, 'errors': err}); continue
        ids.add(sid)
        stores.append({'id': sid, 'name': name, 'cat': r.get('업종', ''), 'program': r.get('멤버십', ''),
                       'app': r.get('가입 앱', ''), 'how': r.get('적립 방법', ''),
                       'stores': [x.strip() for x in r.get('설치할 앱 (/ 로 구분)', '').split('/') if x.strip()]})
    benefits = []
    for r in table(benefits_p):
        st = r.get('상태', '')
        err = []
        sid, k, text = r.get('매장ID', ''), r.get('구분', ''), r.get('내용', '')
        if sid not in ids: err.append('매장 탭에 없는 매장ID')
        if k not in KINDS: err.append('구분 값 오류')
        if not text: err.append('내용 없음')
        if st not in STATUS: err.append('상태 값 오류')
        start = end = None
        try:
            start, end = norm_date(r.get('시작일', '')), norm_date(r.get('종료일', ''))
            if start and end and start > end: err.append('시작일이 종료일보다 늦음')
        except ValueError as e:
            err.append(str(e))
        item = {'row': r['_row'], 'store': sid, 'k': k, 'text': text, 'start': start, 'end': end,
                'source': r.get('출처 URL', ''), 'errors': err}
        if st == '검수 대기':
            if not item['source']: err.append('출처 URL 없음')
            if end and end < today: err.append('이미 끝난 행사')
            report['pending'].append(item)
        elif st == '승인':
            if err: report['skipped_approved'].append(item)
            else:
                benefits.append({'store': sid, 'k': k, 'text': text, 'start': start, 'end': end})
        else:
            report['rejected'] += 1
    report['approved'] = len(benefits)
    data = {'updated': today, 'stores': stores, 'benefits': benefits}
    # 안전장치: 데이터가 갑자기 많이 줄면 올리지 않음
    if current_p != '-':
        try:
            cur = json.load(open(current_p, encoding='utf-8'))
            n0 = len(cur.get('benefits', []))
            if n0 and len(benefits) < n0 * 0.7:
                report['stop_reason'] = f'승인 혜택이 {n0}개 → {len(benefits)}개로 30% 넘게 줄어 반영 중단'
            if (cur.get('stores') == stores and cur.get('benefits') == benefits):
                report['stop_reason'] = report['stop_reason'] or '바뀐 내용 없음'
        except FileNotFoundError:
            pass
    if not stores: report['stop_reason'] = '매장 데이터 없음'
    if not report['stop_reason']:
        json.dump(data, open(f'{out_dir}/data.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        report['published'] = True
    json.dump(report, open(f'{out_dir}/report.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in report.items()}, ensure_ascii=False))

if __name__ == '__main__':
    a = sys.argv[1:]
    main(a[0], a[1], a[2], a[3], a[4] if len(a) > 4 else None)
