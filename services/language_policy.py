"""Keep user output choices separate from fallible language observations."""
import re
from langdetect import DetectorFactory, detect_langs
from langdetect.lang_detect_exception import LangDetectException

DetectorFactory.seed = 0
SUPPORTED = {'en', 'hi', 'ja', 'zh', 'es', 'fr', 'de', 'ru', 'ar'}
AUTO = {None, '', 'auto', 'auto-detect', 'auto-detected', 'same_as_meeting'}


def canonical(value):
    value = value.lower().strip() if value else None
    return {'zh-cn': 'zh', 'zh-tw': 'zh'}.get(value, value)


def text_evidence(text):
    # Remove speaker/timestamp prefixes, which can dominate short transcripts.
    text = re.sub(r'(?m)^\s*(?:\[[^\]]+\]\s*)?(?:Speaker\s+\w+|SPEAKER_\d+)\s*:\s*', '', text)
    if sum(c.isalpha() for c in text) < 40:
        return None
    try:
        votes = detect_langs(text[:12000])
        best = votes[0]
        if best.prob >= .95:
            return canonical(best.lang)
    except LangDetectException:
        pass
    return None


def resolve_summary_language(transcript, requested=None, detected=None, legacy=None):
    """Explicit output choice wins; unresolved disagreement requires user selection."""
    requested, detected, legacy = map(canonical, (requested, detected, legacy))
    # Preserve old API clients that used language as an explicit output choice.
    if requested is None and detected is None and legacy not in AUTO:
        requested = legacy
    if requested not in AUTO:
        if requested not in SUPPORTED:
            raise ValueError('Unsupported summary language. Choose a supported summary language.')
        return requested
    audio = detected if detected not in AUTO else legacy
    evidence = text_evidence(transcript)
    if audio not in AUTO and evidence and audio != evidence:
        raise ValueError(f'Audio language ({audio}) and transcript language ({evidence}) disagree. Please select a Summary language.')
    candidate = audio if audio not in AUTO else evidence
    if candidate not in SUPPORTED:
        raise ValueError('Meeting language is uncertain. Please select a Summary language.')
    return candidate


def validate_summary_language(result, expected):
    summary = result.get('meeting_summary', {}) if isinstance(result, dict) else {}
    text = summary.get('summary', '') if isinstance(summary, dict) else str(summary)
    evidence = text_evidence(text)
    if evidence and evidence != expected:
        raise ValueError(f'Summary returned in {evidence}, but {expected} was requested. Please regenerate the summary.')
