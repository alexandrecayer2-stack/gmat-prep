#!/usr/bin/env python3
"""Cross-check labeled answers against the question's OWN explanation / rationales.

Read-only. Catches mislabeled `correctAnswer` keys without re-solving the math:
  A. explanation's final number != labeled correct choice's number
  B. the labeled correct key is also present in distractorRationale
     (i.e. the bank explains the "right" answer as if it were wrong)
  C. data_sufficiency: explanation's verdict letter != labeled letter
  D. the labeled correct choice text is duplicated among the choices
"""
import json, glob, os, re, collections

QDIR = os.path.join(os.path.dirname(__file__), '..', 'content', 'questions')

def load():
    out = []
    for f in sorted(glob.glob(os.path.join(QDIR, '*.json'))):
        d = json.load(open(f))
        for q in (d if isinstance(d, list) else []):
            q['_file'] = os.path.basename(f)
            out.append(q)
    return out

WORDNUM = {'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4', 'five': '5',
           'six': '6', 'seven': '7', 'eight': '8', 'nine': '9', 'ten': '10',
           'eleven': '11', 'twelve': '12'}

def strip_tex(s):
    # \frac{a}{b} / \dfrac{a}{b} -> a/b   (repeat for nested)
    for _ in range(3):
        s = re.sub(r'\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}', r'(\1)/(\2)', s)
    s = re.sub(r'\\text\s*\{[^{}]*\}', ' ', s)
    s = re.sub(r'\\[a-zA-Z]+', ' ', s)
    s = s.replace('$', ' ').replace('{', ' ').replace('}', ' ')
    s = s.replace('(', '').replace(')', '')
    s = s.replace('\\', ' ').replace(',', '')
    # spelled-out small numbers ("two solutions")
    s = re.sub(r'\b(' + '|'.join(WORDNUM) + r')\b',
               lambda m: WORDNUM[m.group(1).lower()], s, flags=re.I)
    # "a decrease of 10%" / "drop of 10%" -> also allow -10
    s = re.sub(r'\b(decrease|decline|drop|loss|reduction|less|lower)\b([^.]{0,30}?)(\d+(?:\.\d+)?)',
               r'\1\2 -\3 ', s, flags=re.I)
    return s

NUM = re.compile(r'-?\d+(?:\.\d+)?(?:/\d+)?')

def nums(s):
    return NUM.findall(strip_tex(s))

def as_float(tok):
    try:
        if '/' in tok:
            a, b = tok.split('/'); return float(a) / float(b)
        return float(tok)
    except Exception:
        return None

def choice_text(q, key):
    for c in (q.get('choices') or []):
        if c.get('key') == key:
            return c.get('text', '')
    return None

Q = load()
issues = collections.defaultdict(list)

for q in Q:
    qid, f, typ = q.get('id'), q['_file'], q.get('type')
    ca = q.get('correctAnswer') or {}
    key, fmt = ca.get('value'), ca.get('format')
    expl = q.get('explanation') or ''
    dr = q.get('distractorRationale') or {}

    # --- B: correct key explained as a distractor ---
    if fmt == 'single' and isinstance(dr, dict) and key in dr:
        issues['B_correct_key_in_distractors'].append(
            (qid, f, f'key {key} is labeled correct but also has a distractorRationale'))

    if fmt != 'single' or not q.get('choices'):
        continue
    ctext = choice_text(q, key)
    if ctext is None:
        issues['X_key_not_in_choices'].append((qid, f, f'key {key} absent from choices'))
        continue

    # --- D: duplicate choice texts ---
    texts = [c.get('text', '').strip() for c in q['choices']]
    dup = [t for t, n in collections.Counter(texts).items() if n > 1 and t]
    if dup:
        issues['D_duplicate_choices'].append((qid, f, f'duplicate choice text(s): {dup}'))

    # --- C: data sufficiency verdict letter ---
    if typ == 'data_sufficiency' and expl:
        m = re.search(r'\b(?:answer|so|thus|hence|therefore)\b[^.]{0,40}?\b([A-E])\b', expl, re.I)
        if m and m.group(1).upper() != key:
            issues['C_ds_verdict_mismatch'].append(
                (qid, f, f'explanation concludes {m.group(1).upper()}, labeled {key} :: {expl[:120]}'))

    # --- A: explanation number vs labeled choice number (problem_solving only) ---
    if typ == 'problem_solving' and expl:
        cn = nums(ctext)
        if len(cn) == 1:
            target = as_float(cn[0])
            en = [as_float(t) for t in nums(expl)]
            en = [x for x in en if x is not None]
            if target is not None and en:
                # the answer should appear somewhere in its own explanation
                if not any(abs(x - target) < 1e-6 for x in en):
                    issues['A_answer_absent_from_explanation'].append(
                        (qid, f, f'labeled "{ctext.strip()}" ; explanation: {expl[:150]}'))

order = ['X_key_not_in_choices', 'B_correct_key_in_distractors', 'D_duplicate_choices',
         'C_ds_verdict_mismatch', 'A_answer_absent_from_explanation']
for k in order:
    v = issues.get(k, [])
    print(f'\n===== {k} — {len(v)} =====')
    for qid, f, msg in v[:60]:
        print(f'  {qid:16s} {f:24s} {msg}')
    if len(v) > 60:
        print(f'  ... +{len(v)-60} more')
