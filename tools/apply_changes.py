"""혜택체크: 시트에서 확인한 변경분을 data.json에 반영
사용: python3 tools/apply_changes.py data.json changes.json [YYYY-MM-DD]
changes.json 형식:
{
  "add":    [{"row": 118, "store": "starbucks", "k": "행사", "text": "...", "start": "2026-12-20", "end": "2026-12-31"}],
  "remove": [37, 52],                 # 시트 행 번호 (삭제 요청)
  "stores": [ ... ]                   # 선택: 매장 탭이 바뀐 경우에만, data.json stores와 같은 형식
}
- add의 row가 이미 있으면 그 혜택을 새 내용으로 바꿈 (승인된 줄을 고친 경우)
- 종료일이 14일 넘게 지난 행사는 자동으로 뺌
- 승인 혜택이 30% 넘게 줄면 반영하지 않음
"""
import json, sys, re, datetime
KINDS = {'행사', '적립', '카드', '통신사', '학생'}
D = re.compile(r'^\d{4}-\d{2}-\d{2}$')

def ok_date(v):
    if v in (None, ''): return None
    if not D.match(v): raise ValueError(f'날짜 형식 오류: {v}')
    datetime.date.fromisoformat(v); return v

def main(data_p, changes_p, today=None):
    today = today or datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).date().isoformat()
    cutoff = (datetime.date.fromisoformat(today) - datetime.timedelta(days=14)).isoformat()
    data = json.load(open(data_p, encoding='utf-8'))
    ch = json.load(open(changes_p, encoding='utf-8'))
    before = json.dumps(data, ensure_ascii=False, sort_keys=True)
    n0 = len(data['benefits'])
    rep = {'today': today, 'added': [], 'replaced': [], 'removed': [], 'pruned': [], 'errors': [], 'changed': False, 'stop_reason': None}
    if ch.get('stores'):
        ids = [s['id'] for s in ch['stores']]
        if len(ids) != len(set(ids)) or not all(re.fullmatch(r'[a-z0-9_]+', i) for i in ids):
            rep['stop_reason'] = '매장 탭 매장ID 오류(중복 또는 형식)'
        else:
            data['stores'] = ch['stores']
    ids = {s['id'] for s in data['stores']}
    by_row = {b['row']: b for b in data['benefits']}
    for r in ch.get('remove', []):
        if by_row.pop(int(r), None): rep['removed'].append(int(r))
    for a in ch.get('add', []):
        try:
            item = {'store': a['store'], 'k': a['k'], 'text': a['text'].strip(),
                    'start': ok_date(a.get('start')), 'end': ok_date(a.get('end')), 'row': int(a['row'])}
            if item['store'] not in ids: raise ValueError('매장 탭에 없는 매장ID')
            if item['k'] not in KINDS: raise ValueError('구분 값 오류')
            if not item['text']: raise ValueError('내용 없음')
        except (KeyError, ValueError) as e:
            rep['errors'].append({'row': a.get('row'), 'error': str(e)}); continue
        (rep['replaced'] if item['row'] in by_row else rep['added']).append(item['row'])
        by_row[item['row']] = item
    for r, b in list(by_row.items()):
        if b['k'] == '행사' and b.get('end') and b['end'] < cutoff:
            rep['pruned'].append(r); del by_row[r]
    for r, b in list(by_row.items()):
        if b['store'] not in ids:
            rep['errors'].append({'row': r, 'error': '매장이 없어져 혜택 제외'}); del by_row[r]
    data['benefits'] = [by_row[r] for r in sorted(by_row)]
    if n0 and len(data['benefits']) < n0 * 0.7:
        rep['stop_reason'] = rep['stop_reason'] or f'혜택이 {n0}개 → {len(data["benefits"])}개로 30% 넘게 줄어 반영 중단'
    after = json.dumps({**data, 'updated': json.loads(before)['updated']}, ensure_ascii=False, sort_keys=True)
    if not rep['stop_reason'] and after != before:
        data['updated'] = today
        json.dump(data, open(data_p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        rep['changed'] = True
    rep['count'] = len(data['benefits'])
    print(json.dumps(rep, ensure_ascii=False))

if __name__ == '__main__':
    a = sys.argv[1:]; main(a[0], a[1], a[2] if len(a) > 2 else None)
