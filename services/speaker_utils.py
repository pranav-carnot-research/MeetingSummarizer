"""Consistent speaker identifiers across transcripts and model responses."""
import re


def speaker_label(value):
    label = re.sub(r'^[✓~?]\s*', '', str(value).strip())
    match = re.fullmatch(r'(?:speaker[\s_-]*)+(\d+)', label, re.I)
    return f"Speaker {int(match[1])}" if match else label


def group_contributions(transcript, participants):
    aliases = {speaker_label(p).casefold(): speaker_label(p) for p in participants}
    grouped = {}
    current = None
    for line in transcript.splitlines():
        line = re.sub(r'^\s*\[[^]]+\]\s*', '', line).strip()
        match = re.match(r'^([^:()]+?)(?:\s*\([^)]*\))?\s*:\s*(.*)$', line)
        if match:
            label = speaker_label(match[1])
            current = aliases.get(label.casefold(), label)
            grouped.setdefault(current, []).append(match[2])
        elif current and line:
            grouped[current].append(line)
    if not grouped and transcript.strip():
        grouped[next(iter(aliases.values()), 'Speaker 0')] = [transcript.strip()]
    return {key: '\n'.join(lines) for key, lines in grouped.items() if any(lines)}


def normalize_speaker_summary(summary, speaker):
    fields = ('key_contributions', 'action_items', 'questions_raised', 'brief_summary')
    if not isinstance(summary, dict):
        raise ValueError('Speaker summary must be a JSON object')
    # Providers sometimes wrap the requested object in the speaker's name.
    if not any(field in summary for field in fields):
        nested = next((value for key, value in summary.items()
                       if speaker_label(key).casefold() == speaker_label(speaker).casefold()
                       and isinstance(value, dict)), None)
        if nested is None and len(summary) == 1:
            nested = next(iter(summary.values()))
        if isinstance(nested, dict):
            summary = nested
    if not any(field in summary for field in fields):
        raise ValueError('Speaker summary contains no recognized summary fields')
    result = {'brief_summary': str(summary.get('brief_summary') or '')}
    for field in fields[:-1]:
        value = summary.get(field) or []
        result[field] = value if isinstance(value, list) else [str(value)]
    return result
