"""
parse_questions.py
Extracts questions from the AI-103.txt JavaScript source file and converts
them to a clean JSON format for the exam application.

Fixes applied:
  - Escaped \\n in question text decoded to real newlines
  - Last option no longer dropped (lookahead bug fixed)
  - Escaped single-quotes in option text unescaped
  - Q83-style 3-option Code Fill-In handled correctly
"""

import re
import json
import os
from collections import Counter

STYLE_LABELS = {
    'A': 'Single Choice',
    'B': 'Multiple Response',
    'C': 'Code Fill-In',
    'D': 'Step Ordering',
    'E': 'Matching / Drop-down',
}

PILLAR_LABELS = {
    1: 'Plan & Manage Azure AI Solutions',
    2: 'Generative AI Solutions',
    3: 'Computer Vision Solutions',
    4: 'Natural Language Processing Solutions',
    5: 'Information Extraction Solutions',
}


def decode_js_string(s: str) -> str:
    """Decode JS escape sequences in a string."""
    return (s
            .replace('\\n', '\n')
            .replace('\\t', '\t')
            .replace("\\'", "'")
            .replace('\\"', '"')
            .replace('\\\\', '\\'))


def parse_opts_array(raw: str) -> list[str]:
    """
    Parse a JS array body like:
      'A. Foo','B. Bar with \\'quote\\'','C. Baz'
    or with backtick strings:
      `A. Foo`,`B. Bar`
    Returns a list of decoded strings.
    """
    items = []

    # Try backtick-quoted strings first
    backtick_items = re.findall(r'`(.*?)`', raw, re.DOTALL)
    if backtick_items:
        return [decode_js_string(i) for i in backtick_items]

    # Single-quoted strings — handle escaped quotes inside with a state machine
    i = 0
    while i < len(raw):
        if raw[i] == "'":
            # Start of a single-quoted string
            j = i + 1
            buf = []
            while j < len(raw):
                if raw[j] == '\\' and j + 1 < len(raw):
                    # Escape sequence
                    buf.append(raw[j])
                    buf.append(raw[j + 1])
                    j += 2
                elif raw[j] == "'":
                    # End of string
                    j += 1
                    break
                else:
                    buf.append(raw[j])
                    j += 1
            items.append(decode_js_string(''.join(buf)))
            i = j
        else:
            i += 1

    return items


def parse_questions(filepath: str) -> list[dict]:
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    start = content.find('const questions = [')
    if start == -1:
        raise ValueError("Could not find 'const questions = [' in file")
    content = content[start:]

    questions = []

    # Match each question object block
    pattern = re.compile(
        r'\{n:(\d+),pillar:(\d),style:\'([A-E])\',\s*'
        r'q:`(.*?)`\s*,\s*'
        r'opts:\[(.*?)\]\s*,\s*'
        r'ans:\'(.*?)\'\s*,\s*'
        r'exp:`(.*?)`\}',
        re.DOTALL
    )

    for m in pattern.finditer(content):
        n        = int(m.group(1))
        pillar   = int(m.group(2))
        style    = m.group(3)
        question = decode_js_string(m.group(4).strip())
        opts_raw = m.group(5)
        answer   = m.group(6).strip()
        exp      = decode_js_string(m.group(7).strip())

        opts = parse_opts_array(opts_raw)

        # Determine question type
        type_map = {
            'A': 'single',
            'B': 'multiple',
            'C': 'code_fill',
            'D': 'ordering',
            'E': 'matching',
        }
        q_type = type_map.get(style, 'single')

        # Parse answers
        # Style E answers are like "Layer 1: X | Layer 2: Y | Layer 3: Z"
        # Style C answers are like "[BOX 1]: X | [BOX 2]: Y | [BOX 3]: Z"
        # Style B answers are like "A, B" or "A, C, E"
        # Style D answers are like "1 → 2 → 3 → 4 → 5"
        if style in ('E', 'C'):
            correct = [answer.strip()]   # keep as single string for display
        elif style == 'D':
            correct = [answer.strip()]   # keep full ordering string
        else:
            correct = [a.strip() for a in answer.split(',')]

        questions.append({
            'id':           n,
            'pillar':       pillar,
            'pillar_label': PILLAR_LABELS.get(pillar, f'Pillar {pillar}'),
            'style':        style,
            'style_label':  STYLE_LABELS.get(style, style),
            'type':         q_type,
            'question':     question,
            'options':      opts,
            'answer':       correct,
            'answer_raw':   answer,
            'explanation':  exp,
        })

    return questions


def save_questions(questions: list[dict], output_path: str):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(questions, f, indent=2, ensure_ascii=False)
    print(f"Saved {len(questions)} questions → {output_path}")


if __name__ == '__main__':
    src = os.path.join(os.path.dirname(__file__), 'data', 'AI-103.txt')
    out = os.path.join(os.path.dirname(__file__), 'data', 'questions.json')

    qs = parse_questions(src)
    save_questions(qs, out)

    print(f"\nPillar breakdown:")
    for p, count in sorted(Counter(q['pillar'] for q in qs).items()):
        print(f"  Pillar {p} ({PILLAR_LABELS.get(p,'?')}): {count} questions")

    print(f"\nStyle breakdown:")
    for s, count in sorted(Counter(q['style'] for q in qs).items()):
        print(f"  Style {s} ({STYLE_LABELS.get(s,'?')}): {count} questions")

    print(f"\nOption count distribution:")
    from collections import defaultdict
    opt_counts = defaultdict(int)
    for q in qs:
        opt_counts[len(q['options'])] += 1
    for k in sorted(opt_counts):
        print(f"  {k} options: {opt_counts[k]} questions")

    # Warn about potential issues
    print(f"\nQuality checks:")
    warnings = 0
    for q in qs:
        if q['style'] == 'A' and len(q['options']) < 4:
            print(f"  ⚠ Q{q['id']} (Style A) has only {len(q['options'])} options")
            warnings += 1
        if q['style'] == 'B' and len(q['options']) < 4:
            print(f"  ⚠ Q{q['id']} (Style B) has only {len(q['options'])} options")
            warnings += 1
        if '\n' not in q['question'] and q['style'] in ('C',) and 'BOX' in q['question']:
            print(f"  ⚠ Q{q['id']} (Style C) question has no newlines — code block may not render")
            warnings += 1
    if warnings == 0:
        print("  ✓ No issues found")
    else:
        print(f"  {warnings} warnings")
