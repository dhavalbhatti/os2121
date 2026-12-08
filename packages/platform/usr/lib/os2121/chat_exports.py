"""Read a bounded local copy of user-exported ChatGPT or Claude conversations."""
import json

LIMIT = 16 * 1024 * 1024


def message_text(value):
    if isinstance(value, str):
        return value[:20000]
    if isinstance(value, list):
        segments = []
        total = 0
        for part in value:
            text = part if isinstance(part, str) else part.get('text') if isinstance(part, dict) else None
            if isinstance(text, str):
                segments.append(text[:20000-total])
                total += len(segments[-1])
                if total >= 20000:
                    break
        return '\n'.join(segments)
    return ''


def turns(record):
    mapping = record.get('mapping')
    if isinstance(mapping, dict):
        current = record.get('current_node')
        if current not in mapping:
            raise ValueError('This conversation has no exported active branch.')
        keys = []
        seen = set()
        while isinstance(current, str) and current not in seen and current in mapping:
            seen.add(current)
            node = mapping[current]
            if not isinstance(node, dict):
                break
            keys.append(current)
            current = node.get('parent')
        for key in reversed(keys):
            message = mapping[key].get('message')
            if not isinstance(message, dict):
                continue
            author = message.get('author')
            role = author.get('role') if isinstance(author, dict) else ''
            content = message.get('content')
            if role in ('assistant', 'user') and isinstance(content, dict):
                yield role, message_text(content.get('parts'))
    elif isinstance(record.get('chat_messages'), list):
        for message in record['chat_messages']:
            if not isinstance(message, dict):
                continue
            role = {'human': 'user', 'assistant': 'assistant'}.get(message.get('sender'))
            if role:
                yield role, message_text(message.get('text') or message.get('content'))


def transcript(path, index=None):
    if path.suffix.lower() != '.json' or not path.is_file():
        raise ValueError('Select a conversations JSON export.')
    with path.open('rb') as src:
        raw = src.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError('The conversation reader supports exports up to 16 MiB.')
    try:
        data = json.loads(raw)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError('The JSON export could not be read.') from exc
    records = data if isinstance(data, list) else [data]
    records = [r for r in records if isinstance(r, dict) and
               (isinstance(r.get('mapping'), dict) or isinstance(r.get('chat_messages'), list))]
    if not records:
        raise ValueError('Choose a ChatGPT or Claude conversations JSON export.')
    def title(r):
        return str(r.get('title') or r.get('name') or 'Untitled conversation')[:180]
    if index is None:
        return dict(titles=[title(r) for r in records[:2000]], total=len(records))
    if type(index) is not int or not 0 <= index < min(2000, len(records)):
        raise ValueError('Choose a conversation in the list.')
    messages = []
    remaining = 320000
    truncated = False
    for role, content in turns(records[index]):
        if not content.strip():
            continue
        if remaining <= 0 or len(messages) >= 500:
            truncated = True
            break
        if len(content)>remaining:
            truncated = True
        text = content[:remaining]
        messages.append(dict(role=role, text=text))
        remaining -= len(text)
    return dict(title=title(records[index]), messages=messages, truncated=truncated)
