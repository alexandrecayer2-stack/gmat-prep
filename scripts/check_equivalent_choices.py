#!/usr/bin/env python3
"""Flag questions where two answer choices are the SAME NUMBER written differently.

e.g. C "2sqrt(13)" and D "sqrt(52)" — a test-taker who picks D is marked wrong
for a mathematically identical answer. Plain string comparison misses these.
Read-only.
"""
import json, glob, os, re, math, itertools

QDIR = os.path.join(os.path.dirname(__file__), '..', 'content', 'questions')

def to_expr(t):
    """Normalise a LaTeX-ish choice label into a evaluable arithmetic expression."""
    s = t.strip().replace('$', ' ').replace(',', '')
    if not s:
        return None
    s = s.replace('\\%', '%').replace('\\$', ' ')   # escaped % would block the percent rule below
    # mixed numbers first: 1\tfrac{1}{2} -> (1+((1)/(2)))
    s = re.sub(r'(\d+)\s*\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}', r'((\1)+((\2)/(\3)))', s)
    # \frac{a}{b} / \dfrac{a}{b}  ->  ((a)/(b))
    for _ in range(4):
        s = re.sub(r'\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}', r'((\1)/(\2))', s)
    # \sqrt{x} and \sqrt[n]{x}
    s = re.sub(r'\\sqrt\s*\[\s*([^\]]*)\]\s*\{([^{}]*)\}', r'((\2)**(1.0/(\1)))', s)
    s = re.sub(r'\\sqrt\s*\{([^{}]*)\}', r'sqrt(\1)', s)
    s = s.replace('\\pi', 'pi').replace('\\cdot', '*').replace('\\times', '*')
    s = re.sub(r'\\left|\\right', '', s)
    s = re.sub(r'\\[a-zA-Z]+', ' ', s)          # drop remaining commands
    s = s.replace('{', '(').replace('}', ')')
    s = s.replace('^', '**')
    # 40% -> 0.40 ; must capture the WHOLE number, not just its last digit
    s = re.sub(r'(\d+(?:\.\d+)?)\s*%', r'((\1)/100)', s)
    s = s.replace('%', '')
    # implicit multiplication: 2sqrt(3), 2pi, 2(3), )( , )2
    s = re.sub(r'(\d)\s*(sqrt|pi)\b', r'\1*\2', s)
    s = re.sub(r'(\d)\s*\(', r'\1*(', s)
    s = re.sub(r'\)\s*(\d|\()', r')*\1', s)
    s = re.sub(r'\)\s*(sqrt|pi)\b', r')*\1', s)
    # Python 3 rejects decimal literals with a leading zero ("01"), so strip it.
    # The lookbehind is load-bearing: without it "0.01" -> "0.1", a silent wrong answer.
    s = re.sub(r'(?<![.\d])0+(\d)', r'\1', s)
    if not re.fullmatch(r'[\d\s.+\-*/()a-z]*', s):   # anything unexpected -> bail
        return None
    if not re.search(r'\d', s):
        return None
    return s

SAFE = {'sqrt': math.sqrt, 'pi': math.pi, '__builtins__': {}}

def value(t):
    e = to_expr(t)
    if e is None:
        return None
    try:
        v = eval(e, dict(SAFE))          # noqa: S307 - restricted namespace, local content only
        return float(v) if isinstance(v, (int, float)) else None
    except Exception:
        return None

# Tuple-shaped labels — ratios "9:10" and coordinate pairs "(2, 1)". A scalar
# comparison cannot see that 9:10 and 18:20 are the same ratio.
def tuple_value(t):
    s = re.sub(r'\\[a-zA-Z]+|[${}]', '', t).strip()
    m = re.fullmatch(r'\(?\s*(-?[\d.]+)\s*[:,]\s*(-?[\d.]+)\s*\)?', s)
    if not m:
        return None
    a, b = float(m.group(1)), float(m.group(2))
    if ':' in s:                                    # a ratio — normalise 18:20 -> 9:10
        if b == 0:
            return ('ratio', a, 0.0)
        return ('ratio', a / b)
    return ('pair', a, b)

def key_of(t):
    v = value(t)
    if v is not None:
        return ('num', v)
    return tuple_value(t)

def same(k1, k2):
    if k1[0] != k2[0]:
        return False
    if k1[0] == 'num':
        return math.isclose(k1[1], k2[1], rel_tol=1e-9, abs_tol=1e-12)
    return len(k1) == len(k2) and all(
        math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12) for a, b in zip(k1[1:], k2[1:])
    )

hits = []
unparsed = 0
for f in sorted(glob.glob(os.path.join(QDIR, '*.json'))):
    for q in json.load(open(f)):
        ca = q.get('correctAnswer') or {}
        if ca.get('format') != 'single':
            continue
        vals = {}
        for c in (q.get('choices') or []):
            k = key_of(c.get('text', ''))
            if k is None:
                unparsed += 1
            else:
                vals[c['key']] = (k, c['text'])
        for (k1, (v1, t1)), (k2, (v2, t2)) in itertools.combinations(sorted(vals.items()), 2):
            if same(v1, v2):
                hits.append((q['id'], os.path.basename(f), ca.get('value'), k1, t1, k2, t2, v1[1]))

print(f'questions scanned: choices unparsed = {unparsed} (non-numeric labels, expected)\n')
print(f'===== NUMERICALLY EQUIVALENT CHOICES — {len(hits)} =====')
for qid, f, key, k1, t1, k2, t2, v in hits:
    star = '  <-- one of them is the labeled answer' if key in (k1, k2) else ''
    print(f'  {qid:22s} {f:20s} labeled={key}  {k1}="{t1}"  ==  {k2}="{t2}"  (= {v:g}){star}')
