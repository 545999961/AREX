"""Strict function-calling syntax fallback for text-based XML tool calls.

Never execute text inside reasoning blocks, invent missing parameters, or turn
malformed tool calls into final answers. Native OpenAI tool_calls remain authoritative.
"""
import json
import re
from types import SimpleNamespace

CALL = re.compile(r'<tool_call>\s*<function=([\w]+)>(.*?)</function>\s*</tool_call>', re.S)
PARAM = re.compile(r'<parameter=([\w]+)>(.*?)</parameter>', re.S)


def validate_arguments(name, arguments, tools):
    schemas = {t['function']['name']: t['function']['parameters'] for t in tools}
    if name not in schemas:
        raise ValueError('unknown tool: ' + name)
    if not isinstance(arguments, dict):
        raise ValueError('tool arguments must be a JSON object')
    schema = schemas[name]
    missing = set(schema.get('required', [])) - arguments.keys()
    unknown = arguments.keys() - schema.get('properties', {}).keys()
    if missing or unknown:
        raise ValueError(f'missing parameters: {sorted(missing)}; unknown parameters: {sorted(unknown)}')
    for key, value in arguments.items():
        field = schema['properties'][key]
        kind = field.get('type')
        valid = {'string': isinstance(value, str), 'integer': type(value) is int,
                 'number': type(value) in (int, float), 'boolean': type(value) is bool,
                 'array': isinstance(value, list), 'object': isinstance(value, dict)}
        if kind in valid and not valid[kind]:
            raise ValueError(f'{key} must be {kind}')
        if type(value) in (int, float):
            if value < field.get('minimum', float('-inf')) or value > field.get('maximum', float('inf')):
                raise ValueError(f'{key} is outside the allowed range')
        if 'enum' in field and value not in field['enum']:
            raise ValueError(f'{key} must be one of {field["enum"]}')


def decode_response(message, tools):
    content = str(message.content or '')
    # Some endpoints return raw <think>...</think> blocks instead of reasoning_content.
    content = re.sub(r'<think>.*?</think>', '', content, flags=re.S).strip()
    if '<think>' in content or '</think>' in content:
        return '', None, 'unbalanced reasoning block'
    if getattr(message, 'tool_calls', None):
        return content, None, None
    if not any(tag in content for tag in ('<tool_call', '<function=', '<parameter=')):
        return content, None, None
    matches = list(CALL.finditer(content))
    tail = content[matches[0].start():] if matches else content
    if not matches or CALL.sub('', tail).strip() or '<' in content[:matches[0].start()]:
        return content, [], 'incomplete tool call or text outside tool blocks'
    schemas = {t['function']['name']: t['function']['parameters'] for t in tools}
    calls = []
    try:
        for match in matches:
            name, body = match.groups()
            args = {}
            fields = list(PARAM.finditer(body))
            if PARAM.sub('', body).strip():
                raise ValueError('malformed parameter block')
            for field in fields:
                key, value = field.groups()
                if key in args:
                    raise ValueError('duplicate parameter: ' + key)
                # String payloads include Python code and are never JSON-unescaped.
                kind = schemas.get(name, {}).get('properties', {}).get(key, {}).get('type')
                args[key] = value.strip('\n') if kind == 'string' else json.loads(value)
            validate_arguments(name, args, tools)
            calls.append(SimpleNamespace(id='', function=SimpleNamespace(
                name=name, arguments=json.dumps(args, ensure_ascii=False))))
    except (ValueError, TypeError) as exc:
        return content, [], str(exc)
    return '', calls, None
