# -*- coding: utf-8 -*-
"""Write an SRT from Vosk word timings or corrected timed segments.

Examples:
  python3 write_srt.py words.json voiceover.srt
  python3 write_srt.py segments.json voiceover.srt --offset 0.4

The input can be a Vosk result object, a list of Vosk word objects, or a list of
segments with ``start``, ``end`` and ``text`` fields. Use corrected segment text
when the recognizer made a homophone or product-name mistake.
"""
import argparse
import json
import os
import re


def load_timed_items(path):
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    if isinstance(data, dict):
        items = data.get('segments') or data.get('result') or data.get('words')
    else:
        items = data
    if not isinstance(items, list) or not items:
        raise ValueError(f'No timed items found in {path}')
    return items


def format_time(seconds):
    seconds = max(0.0, float(seconds))
    total_ms = int(round(seconds * 1000))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f'{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}'


def has_cjk(text):
    return bool(re.search(r'[\u3400-\u9fff]', text))


def join_words(words):
    if any(has_cjk(word) for word in words):
        return ''.join(words)
    return ' '.join(words)


def word_segments(items, offset, max_words, max_duration, max_gap):
    words = []
    for item in items:
        if 'word' not in item or 'start' not in item:
            continue
        start = float(item['start']) + offset
        end = float(item.get('end', item['start'] + 0.25)) + offset
        words.append((max(0.0, start), max(start + 0.01, end), str(item['word'])))
    if not words:
        raise ValueError('The input contains no Vosk word timings')

    out = []
    current = []

    def flush():
        if current:
            out.append((current[0][0], current[-1][1], join_words([x[2] for x in current])))
            current.clear()

    for item in words:
        if current:
            gap = item[0] - current[-1][1]
            duration = item[1] - current[0][0]
            if gap > max_gap or len(current) >= max_words or duration >= max_duration:
                flush()
        current.append(item)
    flush()
    return out


def segment_items(items, offset):
    out = []
    for item in items:
        if not {'start', 'end', 'text'} <= item.keys():
            continue
        start = max(0.0, float(item['start']) + offset)
        end = max(start + 0.01, float(item['end']) + offset)
        text = str(item['text']).strip()
        if text:
            out.append((start, end, text))
    if not out:
        raise ValueError('The input contains no timed text segments')
    return out


def main():
    parser = argparse.ArgumentParser(description='Write an SRT from timed words or segments')
    parser.add_argument('timings_json')
    parser.add_argument('output_srt')
    parser.add_argument('--offset', type=float, default=0.0, help='Add seconds to every cue')
    parser.add_argument('--max-words', type=int, default=8)
    parser.add_argument('--max-duration', type=float, default=4.5)
    parser.add_argument('--max-gap', type=float, default=0.6)
    args = parser.parse_args()

    items = load_timed_items(args.timings_json)
    if any('text' in item for item in items):
        cues = segment_items(items, args.offset)
    else:
        cues = word_segments(items, args.offset, args.max_words, args.max_duration, args.max_gap)

    parent = os.path.dirname(os.path.abspath(args.output_srt))
    os.makedirs(parent, exist_ok=True)
    with open(args.output_srt, 'w', encoding='utf-8', newline='\n') as f:
        for index, (start, end, text) in enumerate(cues, 1):
            f.write(f'{index}\n{format_time(start)} --> {format_time(end)}\n{text}\n\n')
    print('wrote', args.output_srt, f'({len(cues)} cues)')


if __name__ == '__main__':
    main()
