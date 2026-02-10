#!/usr/bin/env python3
"""
generate_prompt.py (updated)
- Adds a lightweight extractive summarizer to reduce token usage before composing prompts.
- Keeps original 4 modes logic but will first summarize long idea_text or reference context if provided.

Usage: same as before. If 'context' key provided (long text), script will extract top sentences and include them in prompt construction.
"""
import json
import sys
import re
from typing import Dict, Any, List

# Simple sanitizers
def sanitize_text(s: str) -> str:
    s = s.strip()
    # remove control chars
    s = re.sub(r'[\x00-\x1f\x7f]+', ' ', s)
    return s

# Lightweight extractive summarizer: score sentences by keyword overlap
def extractive_summary(text: str, max_sentences: int = 3) -> List[str]:
    # simple sentence split
    sentences = re.split(r'(?<=[.!?])\s+', text.strip())
    if len(sentences) <= max_sentences:
        return sentences
    # build simple term frequencies
    words = re.findall(r"\w+", text.lower())
    freq = {}
    for w in words:
        if len(w) <= 2:
            continue
        freq[w] = freq.get(w, 0) + 1
    # score each sentence
    sent_scores = []
    for s in sentences:
        sw = re.findall(r"\w+", s.lower())
        score = sum(freq.get(w, 0) for w in sw)
        sent_scores.append((score, s))
    # pick top sentences by score, preserve original order
    top = sorted(sent_scores, key=lambda x: x[0], reverse=True)[:max_sentences]
    top_set = set(s for _, s in top)
    result = [s for s in sentences if s in top_set]
    return result

# Helpers to compose prompts for different backends (Runway/Pika style)
def to_runway_prompt(text: str, style: str = None) -> str:
    # Runway/Pika prefer plain descriptive prompts with stylistic tags
    if style:
        return f"{text} --style {style} --format cinematic --duration 8s"
    return f"{text} --format cinematic --duration 8s"

# Mode implementations

def mode_direct(idea: str, opts: Dict[str,Any]) -> Dict[str,Any]:
    prompt = f"A short cinematic clip depicting: {idea}. Close framing, immersive soundscapes."
    prompt = to_runway_prompt(prompt, opts.get('style'))
    return {'prompt_text': prompt, 'metadata': {'mode': 1}}


def mode_stylized(idea: str, opts: Dict[str,Any]) -> Dict[str,Any]:
    style = opts.get('style') or 'cyberpunk'
    # add color/lighting cues for stylized outputs
    prompt = f"{idea} in a {style} aesthetic. Neon lighting, wet streets, high contrast, dramatic camera angles."
    prompt = to_runway_prompt(prompt, style)
    return {'prompt_text': prompt, 'metadata': {'mode': 2, 'style': style}}


def mode_storyboard(idea: str, opts: Dict[str,Any]) -> Dict[str,Any]:
    # produce 3-shot micro-storyboard (shot descriptions short)
    shots = []
    shots.append({'shot':1, 'desc': f"Establishing shot of {idea} skyline with wide lens; slow push in."})
    shots.append({'shot':2, 'desc': f"Close-up of protagonist interacting with a distinctive prop related to {idea}."})
    shots.append({'shot':3, 'desc': f"Reveal or twist: a neon sign / reveal of context that reframes the scene."})
    # produce a composite prompt for model-based T2V
    comp = ' | '.join([s['desc'] for s in shots])
    prompt = to_runway_prompt(comp, opts.get('style'))
    return {'prompt_text': prompt, 'metadata': {'mode': 3, 'shots': shots}}


def mode_hook_first(idea: str, opts: Dict[str,Any]) -> Dict[str,Any]:
    # produce 5 short caption hooks
    hooks = []
    base = idea
    hooks.append(f"You won't believe this {base}... #shorts")
    hooks.append(f"3秒带你看懂{base}！")
    hooks.append(f"从未见过的{base}，快来！")
    hooks.append(f"如何在10秒内表现{base}的魅力")
    hooks.append(f"这就是让人停下来的{base}")
    # produce one example full prompt too
    prompt = to_runway_prompt(f"Quick montage about {idea} focused on impact and hook-first cuts", opts.get('style'))
    return {'prompt_text': prompt, 'metadata': {'mode': 4, 'hooks': hooks}}


MODE_MAP = {
    1: mode_direct,
    2: mode_stylized,
    3: mode_storyboard,
    4: mode_hook_first
}


def select_mode_auto(idea: str, target_platform: str = None) -> int:
    """Naive mode selector heuristics."""
    lp = idea.lower()
    if target_platform and 'tiktok' in target_platform.lower():
        # prefer hook-first or stylized for TikTok
        if len(idea) < 30:
            return 4
        return 2
    # fallback heuristics
    if any(k in lp for k in ['story', 'scene', 'protagonist', 'narrative']):
        return 3
    if any(k in lp for k in ['style', 'cyber', 'vintage', 'retro', 'cinematic']):
        return 2
    return 1


def build_prompt(payload: Dict[str,Any]) -> Dict[str,Any]:
    idea = sanitize_text(payload.get('idea_text',''))
    if not idea:
        raise ValueError('idea_text required')

    # If long context provided, summarize it first to save tokens
    context = payload.get('context')
    if context and isinstance(context, str) and len(context) > 200:
        summary_sentences = extractive_summary(context, max_sentences=3)
        # prepend summary to idea context for richer prompt without huge token cost
        idea = (" ".join(summary_sentences)) + " -- Context: " + idea

    mode = payload.get('mode')
    style = payload.get('style')
    target_platform = payload.get('target_platform')
    opts = {'style': style, 'target_platform': target_platform}
    if not mode:
        mode = select_mode_auto(idea, target_platform)
    if isinstance(mode, str):
        try:
            mode = int(mode)
        except Exception:
            mode = 1
    mode_fn = MODE_MAP.get(mode)
    if not mode_fn:
        raise ValueError('invalid mode')
    return mode_fn(idea, opts)


def main():
    if len(sys.argv) > 1:
        # read JSON file path
        with open(sys.argv[1], 'r', encoding='utf-8') as f:
            payload = json.load(f)
    else:
        payload = json.load(sys.stdin)
    try:
        out = build_prompt(payload)
    except Exception as e:
        sys.stderr.write(str(e))
        sys.exit(2)
    sys.stdout.write(json.dumps(out, ensure_ascii=False))


if __name__ == '__main__':
    main()
